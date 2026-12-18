"""navigation-texts-v1: versioned drafts, explicit bindings and selective audio invalidation."""
import copy,hashlib,json,re
from datetime import datetime,timezone

CONTRACT='navigation-texts-v1'
MIN_APP_VERSION='0.15.0'
PURPOSES={'place_description','entry_guidance','exit_guidance','alternative_summary','journey_overview','departure_preparation','initial_section','intermediate_section','arrival_guidance','destination_entry','farewell'}
PHASES={'alternative_summary','journey_overview','departure_preparation','arrival_guidance','destination_entry','farewell'}
PROFILES={'general','visual','mobility','circulation'}
def require(ok,message):
    if not ok:raise ValueError(message)
def hash_text(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def empty():return {'contract_version':CONTRACT,'schema_version':1,'entries':[],'bindings':[]}
def audio_id(entry):return 'narration:'+entry['id']
def validate_record(record):
    require(isinstance(record,dict),'Texto de navegação inválido.')
    for key in ('id','target_id','text','orientation_basis'):
        require(isinstance(record.get(key),str) and bool(record[key].strip()),'Campo de texto obrigatório: '+key)
    require(len(record['text'])<=12000,'Texto acima de 12 mil caracteres.')
    require(record.get('purpose') in PURPOSES,'Finalidade de texto inválida.')
    require(record.get('target_type') in {'locality','unit','access','route','section','template'},'Alvo do texto inválido.')
    require(type(record.get('revision')) is int and record['revision']>0,'Revisão de texto inválida.')
    require(record.get('support_profile') in PROFILES and record.get('language')=='pt-BR','Perfil/idioma inválido.')
    require(record.get('review_status') in {'draft','in_review','approved'},'Estado editorial inválido.')
    require(record.get('fact_check_status') in {'unverified','confirmed','not_applicable','conflicting'},'Conferência factual inválida.')
    require(record.get('text_hash')==hash_text(record['text']),'Hash do texto divergente.')
    for key in ('conditions','evidence_refs','review_notes','source_refs'):
        require(isinstance(record.get(key),list),'Lista obrigatória: '+key)
    for c in record['conditions']:
        require(isinstance(c,dict) and isinstance(c.get('entity_id'),str) and isinstance(c.get('field'),str) and type(c.get('entity_revision')) is int and 'expected' in c,'Condição exige entidade, campo, revisão e valor esperado explícitos.')
    if record['review_status']=='approved':
        require(record['fact_check_status'] in {'confirmed','not_applicable'},'Resolva a conferência factual antes de aprovar.')
        require(not re.search(r'\bXX\b|\bBloco X\b|\bN metros\b|\bmais de N\b',record['text']),'Texto contém marcador não resolvido.')
        require(bool(record.get('reviewed_by')) and bool(record.get('reviewed_at')),'Aprovação exige revisor e data.')
    return record
def check_dependencies(project,record):
    snapshot=(project.get('source') or {}).get('snapshot',{})
    records={r['id']:r for r in snapshot.get('locality_context',{}).get('records',[])}
    for ref in record['source_refs']:
        if ref.get('map_revision') is not None:require(ref['map_revision']==snapshot.get('revision'),'Texto depende de outra revisão do mapa; reimporte/reconcilie a fonte explicitamente.')
        if ref.get('target_revision') is not None:require(records.get(ref.get('target_id'),{}).get('rev')==ref['target_revision'],'Objeto-base mudou ou não está na fonte; revise a orientação.')
    if record.get('target_revision') is not None:require(records.get(record['target_id'],{}).get('rev')==record['target_revision'],'Objeto-base mudou ou não está na fonte; revise o texto-base.')
    for c in record['conditions']:
        source=records.get(c['entity_id']);require(source is not None and source.get('rev')==c['entity_revision'],'Condição sem fonte/revisão correspondente no snapshot.')
        value=source['data']
        for field in c['field'].split('.'):
            require(isinstance(value,dict) and field in value,'Condição não informada; não presumir estado.')
            value=value[field]
        require(type(value) is type(c['expected']) and value==c['expected'],'Condição do texto não satisfeita na fonte importada.')
def draft(identifier,target_type,target_id,purpose,text,*,evidence=None,notes=None,source_refs=None,orientation='not_specified'):
    return {'id':identifier,'revision':1,'target_type':target_type,'target_id':target_id,'purpose':purpose,'support_profile':'visual','language':'pt-BR','text':text,'text_hash':hash_text(text),'orientation_basis':orientation,'conditions':[],'evidence_refs':evidence or [],'review_status':'draft','fact_check_status':'unverified','review_notes':notes or [],'source_refs':source_refs or [],'audio_id':None,'created_at':stamp()}
def validate(value,project=None):
    require(isinstance(value,dict) and value.get('contract_version')==CONTRACT and value.get('schema_version')==1,'Contrato de textos inválido.')
    entries=value.get('entries');bindings=value.get('bindings')
    require(isinstance(entries,list) and isinstance(bindings,list),'Coleções de textos inválidas.')
    for e in entries:validate_record(e)
    require(len({e['id'] for e in entries})==len(entries),'IDs de textos duplicados.')
    known={e['id']:e for e in entries};pairs=set();routes={r['id'] for r in project['routes']} if project else None
    for b in bindings:
        require(isinstance(b,dict) and b.get('purpose') in PHASES and isinstance(b.get('route_id'),str) and b.get('text_id') in known,'Associação de texto inválida.')
        key=(b['route_id'],b['purpose']);require(key not in pairs,'Mais de um texto na mesma fase do trajeto.');pairs.add(key)
        if routes is not None:require(b['route_id'] in routes,'Trajeto do texto inexistente.')
        e=known[b['text_id']]
        require(e['purpose']==b['purpose'] or (b['purpose']=='destination_entry' and e['purpose']=='entry_guidance') or (b['purpose']=='departure_preparation' and e['purpose']=='exit_guidance'),'Finalidade do texto não corresponde à fase.')
        if e['target_type']=='route':require(e['target_id']==b['route_id'],'Texto pertence a outro trajeto.')
        if project and e['target_type']=='access':
            r=next(r for r in project['routes'] if r['id']==b['route_id']);end=r['origin'] if b['purpose']=='departure_preparation' else r['destination']
            poi=next(p for p in project['source']['snapshot']['pois'] if p['id']==end)
            require(e['target_id'] in {poi['id'],poi.get('source_id')},'Texto não corresponde ao acesso escolhido.')
        require(e['target_type']!='template','Copie e adapte o exemplo ao trajeto antes de associar.')
    return value
def update(project,incoming):
    incoming=copy.deepcopy(incoming);old=project.get('navigation_texts',empty());before={e['id']:e for e in old['entries']};changed=[];history=[]
    for e in incoming['entries']:
        previous=before.get(e.get('id'))
        if previous:
            require(e.get('revision')==previous['revision'],'Revisão do texto mudou; recarregue.')
            if e!=previous:
                history.append(copy.deepcopy(previous))
                e['revision']+=1;e['review_status']='draft';e.pop('reviewed_by',None);e.pop('reviewed_at',None)
                if e['text']!=previous['text']:changed.append(e['id'])
        e['text_hash']=hash_text(e['text'])
    validate(incoming,project)
    require(set(before)<= {e['id'] for e in incoming['entries']},'Preserve textos existentes; remova só a associação ao trajeto.')
    if history:project.setdefault('navigation_text_history',[]).extend(history)
    for identifier in changed:
        a=project.get('audio',{}).get('narration:'+identifier)
        if a:a['reviewed']=False;a['needs_regeneration']=True
    project['navigation_texts']=incoming
    return changed
def approve(project,identifier,actor):
    value=copy.deepcopy(project['navigation_texts']);e=next(e for e in value['entries'] if e['id']==identifier)
    require(isinstance(actor,str) and bool(actor.strip()),'Informe quem revisou o texto.')
    check_dependencies(project,e)
    e.update(review_status='approved',reviewed_by=actor,reviewed_at=stamp());validate(value,project)
    project['navigation_texts']=value

def approve_many(project,identifiers,actor):
    """Same checks as individual approval, one atomic copy and validation."""
    require(isinstance(actor,str) and bool(actor.strip()),'Informe quem revisou o texto.')
    value=copy.deepcopy(project['navigation_texts']);known={e['id']:e for e in value['entries']}
    require(isinstance(identifiers,list) and len(set(identifiers))==len(identifiers) and set(identifiers)<=set(known),'Lista de textos inválida.')
    for identifier in identifiers:
        e=known[identifier];check_dependencies(project,e)
        e.update(review_status='approved',reviewed_by=actor,reviewed_at=stamp())
    validate(value,project);project['navigation_texts']=value
def bound_entries(project):
    value=project.get('navigation_texts')
    if not value:return []
    validate(value,project);ids={b['text_id'] for b in value['bindings']}
    return [e for e in value['entries'] if e['id'] in ids]
def effective_text(project,entry):
    from route_presentation_rules import with_section_count
    if entry.get('include_section_count') is not True:return entry['text']
    route=next((r for r in project['routes'] if r['id']==entry['target_id']),{})
    return with_section_count(entry['text'],{**route,'include_section_count':True})

def export_entry(project,entry):
    out=copy.deepcopy(entry);out['text']=effective_text(project,entry);out['text_hash']=hash_text(out['text']);out['audio_id']=audio_id(entry)
    return out

def texts(project):return [{'id':audio_id(e),'text':effective_text(project,e),'label':'Texto de navegação · '+e['purpose']} for e in bound_entries(project)]
def export_extension(project):
    value=project.get('navigation_texts')
    if not value or not value['bindings']:return None
    entries=bound_entries(project)
    for e in entries:
        require(e['review_status']=='approved','Texto de navegação ainda é rascunho: '+e['id']);check_dependencies(project,e)
    return {**empty(),'entries':[export_entry(project,e) for e in entries],'bindings':copy.deepcopy(value['bindings'])}
def from_map_records(records,map_revision=None):
    value=empty()
    for r in records:
        if r.get('kind')=='feature' and map_revision is not None:
            d=r.get('data',{});text=d.get('arrival_description')
            if d.get('geometry',{}).get('type')=='Point' and isinstance(text,str) and text.strip():
                e=draft('native-arrival:'+r['id'],'access',r['id'],'arrival_guidance',text,evidence=[{'field':'arrival_description','evidence':copy.deepcopy(d.get('arrival_description_evidence',d.get('evidence',{})))}],notes=['Chegada cadastrada no acesso. Conferir posição, sentido e aplicabilidade ao trajeto antes de aprovar; não transfere instrução interna de outra localidade.'],source_refs=[{'target_id':r['id'],'target_revision':r.get('rev'),'map_revision':map_revision}])
                e['revision']=r.get('rev',1);e['generator']='native-access-arrival-v1';value['entries'].append(e)
        if r.get('kind')=='source' and r.get('data',{}).get('type')=='navigation_text':
            require(r['data'].get('contract_version')==CONTRACT,'Versão do texto-base do mapa não suportada.')
            e=copy.deepcopy(r['data']['record']);validate_record(e);value['entries'].append(e)
            require(e['id']==r['id'],'Identidade do registro de texto divergente da entidade do mapa.')
        if r.get('kind')=='source' and r.get('data',{}).get('type')=='locality_record' and map_revision is not None:
            d=r['data'];text=d.get('description')
            if isinstance(text,str) and text.strip():
                e=draft('native-description:'+r['id'],'unit' if d.get('locality_type')=='unit_establishment' else 'locality',r['id'],'place_description',text,evidence=[copy.deepcopy(d.get('evidence',{}))],notes=['Descrição do cadastro nativo; adaptação a roteiro exige revisão, não certifica orientação interna.'],source_refs=[{'id':r['id'],'revision':r.get('rev'),'target_id':r['id'],'target_revision':r.get('rev'),'map_revision':map_revision}])
                e['revision']=r.get('rev',1);e['generator']='native-locality-description-v1';value['entries'].append(e)
    validate(value)
    return value
def import_entries(project,entries):
    value=copy.deepcopy(project.get('navigation_texts',empty()));ids={e['id'] for e in value['entries']}
    for e in entries:
        validate_record(e)
        if e['id'] not in ids:value['entries'].append(copy.deepcopy(e));ids.add(e['id'])
        else:
            existing=next(x for x in value['entries'] if x['id']==e['id'])
            if existing['revision']!=e['revision'] or existing['text_hash']!=e['text_hash'] or existing['source_refs']!=e['source_refs']:
                notice={'id':e['id'],'retained_revision':existing['revision'],'incoming_revision':e['revision'],'incoming_text_hash':e['text_hash']}
                if notice not in project.setdefault('navigation_text_source_updates',[]):project['navigation_text_source_updates'].append(notice)
    validate(value,project);project['navigation_texts']=value
def compose(project,route_id,purpose,source_id,text=None):
    value=project.get('navigation_texts',empty());source=next(e for e in value['entries'] if e['id']==source_id)
    require(any(r['id']==route_id for r in project['routes']),'Trajeto inexistente.')
    e=draft('route-text:'+hashlib.sha256((route_id+purpose+source_id).encode()).hexdigest()[:24],'route',route_id,purpose,text if text is not None else source['text'],evidence=copy.deepcopy(source['evidence_refs']),notes=['Adaptar ao percurso e conferir fatos antes de aprovar.'],source_refs=copy.deepcopy(source['source_refs'])+[{'id':source['id'],'revision':source['revision'],'text_hash':source['text_hash'],'map_revision':project.get('source',{}).get('snapshot',{}).get('revision')}],orientation=source['orientation_basis'])
    e['source_refs'][-1].update(target_id=source['target_id'],target_revision=source.get('target_revision'))
    e['conditions']=copy.deepcopy(source['conditions'])
    require(not any(x['id']==e['id'] for x in value['entries']),'Composição já existe; edite sem sobrescrever.')
    result=copy.deepcopy(value);result['entries'].append(e);result['bindings']=[b for b in result['bindings'] if (b['route_id'],b['purpose'])!=(route_id,purpose)]+[{'route_id':route_id,'purpose':purpose,'text_id':e['id']}]
    validate(result,project);project['navigation_texts']=result;return e
