"""Editor authoring of navigation-texts-v1. No inferred prose or physical approval."""
import copy,json,uuid
from datetime import datetime,timezone
from campus_app.preparador.navigation_texts import CONTRACT,draft,hash_text,validate_record

PURPOSES={'exit_guidance':'Partida / saída','arrival_guidance':'Chegada / aproximação','entry_guidance':'Entrada / orientação interna'}

def status(record,entities,map_revision=None):
    issues=[];target=entities.get(record['target_id'])
    if not target or target.get('deleted'):issues.append('Alvo removido ou inexistente.')
    elif record.get('target_revision') is not None and record['target_revision']!=target['rev']:issues.append('O cadastro do alvo mudou; reconferir a orientação.')
    for condition in record.get('conditions',[]):
        source=entities.get(condition['entity_id'])
        if not source or source.get('deleted') or source['rev']!=condition['entity_revision']:
            issues.append('Condição depende de cadastro alterado ou removido.');continue
        value=source['data'];known=True
        for field in condition['field'].split('.'):
            if not isinstance(value,dict) or field not in value:known=False;break
            value=value[field]
        if not known:issues.append('Condição não informada no cadastro.');continue
        if type(value) is not type(condition['expected']) or value!=condition['expected']:issues.append('Condição de aplicação não atendida no cadastro atual.')
    if record.get('orientation_basis') in (None,'','not_specified'):issues.append('Ponto de observação ou sentido ainda não informado.')
    for ref in record.get('source_refs',[]):
        if not isinstance(ref,dict):continue
        if ref.get('map_revision') is not None and ref['map_revision']!=map_revision:issues.append('Texto vinculado a outra revisão do mapa.')
        if ref.get('target_revision') is not None:
            item=entities.get(ref.get('target_id'))
            if not item or item.get('deleted') or item['rev']!=ref['target_revision']:issues.append('Fonte do texto alterada ou indisponível.')
    return {'issues':issues,'editorially_approved':record['review_status']=='approved' and not issues,'physical_guidance_released':False}

def catalog(state):
    entities={e['id']:e for e in state['entities'] if not e.get('deleted')};targets=[]
    relations=[e['data'] for e in entities.values() if e['kind']=='relation' and e['data'].get('type')=='access_service' and e['data'].get('review_status')!='rejected']
    entries=[{**copy.deepcopy(e),'runtime_status':status(e['data']['record'],entities,state['project']['revision'])} for e in entities.values() if e['data'].get('type')=='navigation_text']
    access_ids={e['id'] for e in entities.values() if e['kind']=='feature' and e['data'].get('geometry',{}).get('type')=='Point' and (e['data'].get('poi_destination') is True or e['data'].get('poi_origin') is True)}|{r['from'] for r in relations}|{e['data']['record']['target_id'] for e in entries if e['data']['record']['target_type']=='access'}
    selected={e['id'] for e in entities.values() if e['data'].get('type')=='locality_record' and e['data'].get('destination_selection')=='included'}
    groups={id for id in selected if entities[id]['data'].get('unit_selection_required') is True}
    selected.update(e['id'] for e in entities.values() if e['data'].get('type')=='locality_record' and e['data'].get('locality_type')=='unit_establishment' and e['data'].get('building_locality_id') in groups)
    for e in entities.values():
        d=e['data'];is_place=d.get('type')=='locality_record'
        if not is_place and e['id'] not in access_ids:continue
        if not is_place and (e['kind']!='feature' or d.get('geometry',{}).get('type')!='Point'):continue
        kind=('unit' if d.get('locality_type')=='unit_establishment' else 'locality') if is_place else 'access'
        served=[r['to'] for r in relations if r['from']==e['id']]
        own=[x for x in entries if x['data']['record']['target_id']==e['id']]
        legacy=d.get('arrival_description') if not is_place else None
        missing=[]
        for purpose in ('exit_guidance','arrival_guidance'):
            matches=[x for x in own if x['data']['record']['purpose']==purpose]
            if not matches and not (purpose=='arrival_guidance' and legacy):missing.append(PURPOSES[purpose]+': texto ausente.')
            elif not any(x['runtime_status']['editorially_approved'] for x in matches):missing.append(PURPOSES[purpose]+': revisão pendente.')
        targets.append({'id':e['id'],'rev':e['rev'],'type':kind,'name':d.get('name') or e['id'],'selected':e['id'] in selected or bool(selected.intersection(served)),
                        'served_locality_ids':served,'access_ids':[r['from'] for r in relations if r['to']==e['id']],
                        'issues':missing,'legacy_arrival_description':legacy or None})
    return {'contract_version':CONTRACT,'project_revision':state['project']['revision'],'targets':targets,'entries':entries,'purposes':PURPOSES}

def prepare(req,state,Problem):
    if req.get('expected_project_revision')!=state['project']['revision']:raise Problem('O mapa mudou. Atualize antes de salvar o texto.',409)
    entities={e['id']:e for e in state['entities']};old=entities.get(req.get('id'));incoming=req.get('record',{});actor=req.get('actor','').strip()
    if not actor:raise Problem('Informe o responsável pela edição.')
    if old:
        if old.get('deleted') or old['data'].get('type')!='navigation_text':raise Problem('Texto não disponível.')
        if req.get('expected_rev')!=old['rev'] or req.get('expected_record_revision')!=old['data']['record']['revision']:raise Problem('Texto alterado em outra sessão. Recarregue.',409)
        record=copy.deepcopy(old['data']['record'])
        for key in ('target_id','target_type','purpose'):
            if incoming.get(key,record[key])!=record[key]:raise Problem('Preserve alvo e finalidade do texto; crie uma variante para outro escopo.')
    else:
        if req.get('expected_rev',0)!=0:raise Problem('Texto removido ou revisão incorreta.',409)
        if incoming.get('purpose') not in PURPOSES:raise Problem('Finalidade não disponível para edição nesta ficha.')
        identifier=req.get('id') or 'navigation-text/editor/'+str(uuid.uuid4())
        if not identifier.startswith('navigation-text/'):raise Problem('Identidade do novo texto inválida.')
        record=draft(identifier,incoming.get('target_type'),incoming.get('target_id'),incoming['purpose'],'')
    if record['purpose'] not in PURPOSES:raise Problem('Esta ficha edita somente partida, chegada e entrada.')
    target=entities.get(record['target_id'])
    if not target or target.get('deleted'):raise Problem('Alvo não disponível no mapa.')
    if record['target_type']=='access':
        if target['kind']!='feature' or target['data'].get('geometry',{}).get('type')!='Point':raise Problem('Orientação de acesso exige ponto existente.')
    elif target['data'].get('type')!='locality_record' or record['target_type']!=('unit' if target['data'].get('locality_type')=='unit_establishment' else 'locality'):
        raise Problem('Escopo incompatível com a localidade ou unidade.')
    allowed=('text','orientation_basis','support_profile','conditions','source_refs','review_notes','applicable_access_id')
    previous=copy.deepcopy(record)
    for key in allowed:
        if key in incoming:record[key]=copy.deepcopy(incoming[key])
    if 'approach_text' in incoming:
        if record['purpose']!='arrival_guidance':raise Problem('Aviso de aproximação pertence somente à chegada.')
        value=incoming['approach_text']
        if not isinstance(value,str) or len(value)>12000:raise Problem('Aviso de aproximação inválido.')
        value=value.strip();previous_approach=record.get('approach_guidance',{})
        if value!=previous_approach.get('text',''):
            if value:
                revised=copy.deepcopy(previous_approach)
                revised.update(text=value,text_hash=hash_text(value),review_status='draft',fact_check_status='unverified',
                    delivery_stage='before_final_checkpoint_confirmation',integration_status='supported_narrative_5')
                revised.pop('reviewed_by',None);revised.pop('reviewed_at',None)
                record['approach_guidance']=revised
            else:record.pop('approach_guidance',None)
    scope=record.get('applicable_access_id')
    if scope:
        linked=scope==record['target_id'] if record['target_type']=='access' else any(not e.get('deleted') and e['kind']=='relation' and e['data'].get('type')=='access_service' and e['data'].get('from')==scope and e['data'].get('to')==record['target_id'] and e['data'].get('review_status')!='rejected' for e in entities.values())
        if not linked:raise Problem('O acesso de aplicação não atende explicitamente ao alvo deste texto.')
    else:record.pop('applicable_access_id',None)
    if not old or req.get('recheck_target') is True:record['target_revision']=target['rev']
    evidence=req.get('new_evidence','').strip()
    if evidence:record.setdefault('evidence_refs',[]).append({'kind':'editor_statement','note':evidence,'actor':actor,'at':datetime.now(timezone.utc).isoformat()})
    if not isinstance(record.get('text'),str):raise Problem('Texto de orientação inválido.')
    record['text_hash']=hash_text(record['text'])
    if old and record==previous:return {'changes':[],'project_revision':state['project']['revision']}
    if old:record['revision']+=1
    record['review_status']='draft'
    if not old or record['text']!=previous['text'] or record['orientation_basis']!=previous['orientation_basis'] or record.get('conditions')!=previous.get('conditions') or record.get('applicable_access_id')!=previous.get('applicable_access_id') or record.get('approach_guidance')!=previous.get('approach_guidance'):
        record['fact_check_status']='unverified'
    record.pop('reviewed_by',None);record.pop('reviewed_at',None)
    record['edited_by']=actor;record['edited_at']=datetime.now(timezone.utc).isoformat();record['audio_id']=None
    try:validate_record(record)
    except (ValueError,TypeError,KeyError) as error:raise Problem(str(error))
    for condition in record['conditions']:
        if condition['entity_id'] not in entities or entities[condition['entity_id']].get('deleted'):raise Problem('Condição aponta para cadastro inexistente.')
    data={**copy.deepcopy(old['data'] if old else {}),'type':'navigation_text','contract_version':CONTRACT,'record':record}
    return {'changes':[{'id':record['id'],'kind':'source','layer_id':None,'expected_rev':old['rev'] if old else 0,'data':data}],'project_revision':state['project']['revision']}
