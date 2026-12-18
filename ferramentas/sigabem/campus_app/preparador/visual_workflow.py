"""Reviewable visual preparation pipeline. Editorial approvals never certify field facts."""
import copy,hashlib,json,math
from datetime import datetime,timezone
import project_model

STEPS=('map','selection','connections','routes','descriptions','partition','scripts','audio','release')
LABELS=dict(zip(STEPS,('Mapa e informações','Localidades','Interconexão','Trajetos e alternativas','Descrições dos trajetos','Partição e exceções','Roteiros','Áudios e pronúncia','Revisão e exportação')))
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def data(p):
    require(project_model.structured(p),'Crie uma cópia no novo fluxo de projeto.')
    w=p.setdefault('visual_workflow',{'contract_version':project_model.WORKFLOW,'approvals':{},'history':[],'connections':None,'area_content':[]})
    require(w.get('contract_version')==project_model.WORKFLOW,'Versão de revisão do fluxo incompatível.')
    return w
def general_entries(p):
    value=p.get('navigation_texts',{});ids={b['text_id'] for b in value.get('bindings',[]) if b['purpose'] in ('alternative_summary','journey_overview')}
    return [e for e in value.get('entries',[]) if e['id'] in ids]
def payload(p,step):
    w=data(p)
    if step=='map':return [(p.get('source') or {}).get('sha256'),p.get('name'),p.get('location'),p.get('description'),p.get('map_media_selection')]
    if step=='selection':return [p.get('selected_locality_ids'),p.get('locality_configuration'),p.get('guidance_configuration')]
    if step=='connections':
        c=w.get('connections')
        return [c.get('selection_hash'),{k:v for k,v in c['report'].items() if k!='project_revision'}] if c else None
    if step=='routes':return ([{'preferences':p.get('alternatives_per_pair'),'rules':p.get('preparation_rules',[])}] if p.get('route_preferences_revision') or p.get('preparation_rules') else [])+[{k:r.get(k) for k in ('id','origin','destination','origin_locality_id','destination_locality_id','origin_parent_locality_id','destination_parent_locality_id','segment_ids','path','title')} for r in p['routes']]
    if step=='descriptions':return [[((r['id'],r['overview'],True) if r.get('include_section_count') is True else (r['id'],r['overview'])) for r in p['routes']],[{**{k:e.get(k) for k in ('id','text','support_profile','source_refs','conditions')},**({'include_section_count':True} if e.get('include_section_count') is True else {})} for e in general_entries(p)]]
    if step=='partition':return p.get('section_partition')
    if step=='scripts':return ([{'profile':p.get('editorial_profile'),'rules':p.get('preparation_rules',[])}] if p.get('editorial_profile_revision') or p.get('preparation_rules') else [])+[{k:r.get(k) for k in ('id','sections','instructions','farewell','editorial')} for r in p['routes']]+[{k:e.get(k) for k in ('id','text','source_refs','conditions','review_status','fact_check_status')} for e in p.get('navigation_texts',{}).get('entries',[]) if e['id'] in {b['text_id'] for b in p.get('navigation_texts',{}).get('bindings',[]) if b['purpose'] not in ('alternative_summary','journey_overview')}]+[w.get('area_content',[])]
    if step=='audio':return ([{'audio_reuse':p['audio_reuse']}] if 'audio_reuse' in p else [])+[p.get('voice'),{id:{k:a.get(k) for k in ('key','sha256','spec','reviewed')} for id,a in p.get('audio',{}).items()}]
    return [p.get('distribution_format','mp3')]+([{'audio_quality':p['distribution_audio_quality']}] if 'distribution_audio_quality' in p else [])+[p.get('review_options'),[(r['id'],r.get('ready')) for r in p['routes']]]
def fingerprints(p):
    result={};previous=None
    for step in STEPS:result[step]=digest([previous,payload(p,step)]);previous=result[step]
    return result
def status(p):
    w=data(p);hashes=fingerprints(p);rows=[];upstream=True
    for step in STEPS:
        a=w.get('approvals',{}).get(step);current=bool(a and a.get('fingerprint')==hashes[step]);approved=upstream and current
        rows.append({'id':step,'label':LABELS[step],'status':'approved' if approved else 'stale' if a else 'pending','available':upstream,'fingerprint':hashes[step],'approval':copy.deepcopy(a)})
        upstream=approved
    return {'contract_version':project_model.WORKFLOW,'project_revision':p['revision'],'steps':rows,'next_step':next((r['id'] for r in rows if r['status']!='approved'),None),'reuse':reuse(p),'modules':{k:{'status':v['status'],'kind':v['kind']} for k,v in p['preparation']['modules'].items()}}
def require_previous(p,step):
    require(step in STEPS,'Etapa inválida.')
    rows=status(p)['steps'];bad=[r['label'] for r in rows[:STEPS.index(step)] if r['status']!='approved']
    require(not bad,'Conclua ou revise antes: '+', '.join(bad)+'.')
def require_approved(p,step):
    require(next(x for x in status(p)['steps'] if x['id']==step)['status']=='approved','A etapa '+LABELS[step]+' precisa de aprovação atual.')
def reuse(p):
    import core
    texts=[t['text'] for t in core.texts(p) if t['text'].strip()];keys=[a['key'] for a in p.get('audio',{}).values() if a.get('key')]
    if p.get('audio_reuse')=='sentences-v1':keys=[part['key'] for a in p.get('audio',{}).values() for part in a.get('parts',[])]
    geom=(p.get('section_partition') or {}).get('metrics',{}).get('geometry_reuse_ratio')
    return {'geometry_ratio':geom,'text_count':len(texts),'unique_texts':len(set(texts)),'text_ratio':1-len(set(texts))/len(texts) if texts else 0,
            'audio_count':len(keys),'unique_recordings':len(set(keys)),'audio_ratio':1-len(set(keys))/len(keys) if keys else 0}
def selected_hash(p):return digest([p['source']['sha256'],payload(p,'selection')])
def refresh_connections(p):
    import interconnection
    require_previous(p,'connections');report=interconnection.check(p)
    import internal_locality_texts
    internal_locality_texts.prepare(p,report)
    data(p)['connections']={'selection_hash':selected_hash(p),'report':report,'created_at':now()}
    return report
def source_subgraph(p):
    ids={sid for r in p['routes'] for sid in r['segment_ids']};segments=[s for s in p['source']['snapshot']['segments'] if s['id'] in ids]
    nodes={s[k] for s in segments for k in ('nodeA','nodeB') if s.get(k)}
    return {'module_id':'visual','source_sha256':p['source']['sha256'],'source_revision':p['source']['snapshot']['revision'],'method':'explicit_selected_route_paths',
            'segment_ids':sorted(ids),'node_ids':sorted(nodes),'graph_sha256':digest(segments),'field_approval':False}
def describe_new_route(p,r):
    import route_presentations
    distance=sum(x['length_m'] for x in r['path']);pois={x['id']:x for x in p['source']['snapshot']['pois']}
    from route_presentation_rules import estimated_distance
    r['overview']='De '+pois[r['origin']]['name']+' até '+pois[r['destination']]['name']+', '+estimated_distance(distance)+', estimados pelo mapa.'
    r['include_section_count']=True
    r['sections']=[];r['instructions']={sid:{'text':'','reviewed':False} for sid in r['segment_ids']}
    route_presentations.propose(p,r['id'],purposes={'alternative_summary','journey_overview'})
def save_descriptions(p,rows):
    import navigation_texts as nt
    require_previous(p,'descriptions');value=copy.deepcopy(p.get('navigation_texts',nt.empty()))
    for row in rows:
        r=next((r for r in p['routes'] if r['id']==row['id']),None);require(r is not None,'Trajeto da descrição ausente.')
        require(isinstance(row.get('overview'),str) and bool(row['overview'].strip()),'Preencha a descrição do trajeto.');r['overview']=row['overview'].strip()
        for purpose,key in [('alternative_summary','alternative_summary'),('journey_overview','overview')]:
            binding=next((b for b in value['bindings'] if b['route_id']==r['id'] and b['purpose']==purpose),None)
            if binding:next(e for e in value['entries'] if e['id']==binding['text_id'])['text']=row.get(key,row['overview'])
    nt.update(p,value)
def analyze(p,r):
    import editorial
    probe=copy.deepcopy(r);probe.update(overview='',sections=[],instructions={sid:{'text':'','reviewed':False} for sid in r['segment_ids']});probe.pop('editorial',None)
    context={**p,'editorial_archive':[]};context.pop('section_partition',None)
    editorial.suggest(context,probe,replace=True)
    return {'mandatory_ends':[s['segment_ids'][-1] for s in probe['sections']], 'references':probe['editorial']['endpoint_references']}
def partition_preview(p,settings=None):
    import section_partition
    require_previous(p,'partition');working={**p,'routes':[]};structures={}
    for r in p['routes']:
        a=analyze(p,r);structures[r['id']]=a;copy_r=copy.deepcopy(r)
        copy_r['editorial']={'endpoint_references':a['references'],'close_decisions':[]};working['routes'].append(copy_r)
    plan=section_partition.preview(working,settings or p.get('preferred_partition_settings'))
    for row,r in zip(plan['routes'],p['routes']):
        a=structures[r['id']];ends={s['segment_ids'][-1] for s in row['sections']}|set(a['mandatory_ends']);sections=[];start=0
        for i,item in enumerate(r['path']):
            if item['id'] not in ends:continue
            sections.append({'segment_ids':r['segment_ids'][start:i+1],'directions':[x['forward'] for x in r['path'][start:i+1]],
                             'length_m':round(sum(x['length_m'] for x in r['path'][start:i+1]),2),'end_reference':a['references'].get(item['id']),'reason':''});start=i+1
        row['sections']=sections;row['mandatory_ends']=a['mandatory_ends']
    plan['workflow_candidate_id']=digest([p['source']['sha256'],payload(p,'routes'),plan['settings'],plan['routes']]);plan['id']=plan['workflow_candidate_id'][:24]
    data(p)['partition_preview']=copy.deepcopy(plan)
    return plan
def review_partition(p,candidate_id,rows,actor):
    import section_partition
    require_previous(p,'partition');base=data(p).get('partition_preview');require(base and base['workflow_candidate_id']==candidate_id,'Prévia de partição ausente ou alterada.')
    current=partition_preview(p,base['settings']);require(current['workflow_candidate_id']==candidate_id,'Fonte ou trajetos mudaram após a prévia.')
    require(isinstance(rows,list) and {x['route_id'] for x in rows}=={r['id'] for r in p['routes']} and len(rows)==len(p['routes']),'Revise a partição de todos os trajetos.')
    plan=copy.deepcopy(base);all_tokens=[]
    for row in rows:
        target=next(x for x in plan['routes'] if x['route_id']==row['route_id']);r=next(x for x in p['routes'] if x['id']==row['route_id']);sections=row['sections']
        require(bool(sections) and [sid for s in sections for sid in s['segment_ids']]==r['segment_ids'] and all(s['segment_ids'] for s in sections),'Trechos devem cobrir o trajeto na ordem, sem lacunas ou repetições.')
        require(set(target['mandatory_ends'])<={s['segment_ids'][-1] for s in sections},'Não una através de manobra, mudança de orientação/condição ou alerta.')
        changed=[x['segment_ids'] for x in target['sections']]!=[x['segment_ids'] for x in sections]
        require(not changed or bool(row.get('exception_reason','').strip()),'Registre o motivo da divisão/fusão excepcional.')
        start=0;refs={}
        for i,s in enumerate(sections):
            require(isinstance(s.get('end_reference'),str) and bool(s['end_reference'].strip()),'Informe uma referência identificável no fim de cada trecho.')
            n=len(s['segment_ids']);s['directions']=[x['forward'] for x in r['path'][start:start+n]];s['length_m']=round(sum(x['length_m'] for x in r['path'][start:start+n]),2)
            s['length_warning']='short' if s['length_m']<plan['settings']['min_section_m'] else 'long' if s['length_m']>plan['settings']['max_section_m'] else None
            refs[s['segment_ids'][-1]]=s['end_reference'].strip();all_tokens.append(tuple(zip(s['segment_ids'],s['directions'])));start+=n
        target.update(sections=copy.deepcopy(sections),exception_reason=row.get('exception_reason',''),reviewed_by=actor,reviewed_at=now())
        r['workflow_partition_refs']={'source_sha256':p['source']['sha256'],'route_fingerprint':section_partition.fingerprint(r),'references':refs}
    plan.update(status='approved',workflow_reviewed=True,reviewed_by=actor,reviewed_at=now())
    plan['metrics']={'total_sections':len(all_tokens),'unique_oriented_sections':len(set(all_tokens)),'geometry_reuse_ratio':1-len(set(all_tokens))/len(all_tokens) if all_tokens else 0}
    if p.get('section_partition'):p.setdefault('section_partition_history',[]).append(p['section_partition'])
    p['section_partition']=plan
def generate_scripts(p,replace_confirmed=False):
    import editorial,route_presentations
    require_previous(p,'scripts');has_text=any(any(s.get('text') for s in r['sections']) for r in p['routes'])
    require(not has_text or replace_confirmed,'Confirme o arquivamento dos roteiros existentes antes de gerar novamente.')
    for r in p['routes']:
        overview=r['overview'];editorial.suggest(p,r,replace=True);r['overview']=overview
        r['section_roles']=[{'section_id':s['id'],'role':'single' if len(r['sections'])==1 else 'initial' if i==0 else 'final' if i==len(r['sections'])-1 else 'intermediate'} for i,s in enumerate(r['sections'])]
        route_presentations.propose(p,r['id'],purposes={'departure_preparation','arrival_guidance'})
    data(p)['scripts_generated_at']=now()
def save_scripts(p,rows,entries):
    import core,navigation_texts as nt
    require_previous(p,'scripts');before={t['id']:t['text'] for t in core.texts(p)}
    for row in rows:
        r=next((r for r in p['routes'] if r['id']==row['id']),None);require(r is not None,'Trajeto ausente.')
        for s in r['sections']:
            text=row.get('sections',{}).get(s['id'],s['text']);require(isinstance(text,str) and len(text)<=12000,'Texto de trecho inválido.');s['text']=text
        for sid,item in r['instructions'].items():
            text=row.get('instructions',{}).get(sid,item['text']);require(isinstance(text,str) and len(text)<=12000,'Texto de instrução inválido.');item['text']=text
        if 'farewell' in row:r['farewell']=row['farewell']
    value=copy.deepcopy(p.get('navigation_texts',nt.empty()))
    for id,text in entries.items():
        entry=next((e for e in value['entries'] if e['id']==id),None);require(entry is not None,'Texto auxiliar ausente.');entry['text']=text
    nt.update(p,value)
    for t in core.texts(p):
        if before.get(t['id'])!=t['text'] and t['id'] in p['audio']:p['audio'][t['id']]['reviewed']=False
def area_content(p,rows):
    require(isinstance(rows,list),'Lista de textos de área inválida.')
    for r in rows:
        require(r.get('purpose') in ('area_departure','localization') and isinstance(r.get('text'),str) and len(r['text'])<=12000,'Texto de área/localização inválido.')
        require(r.get('scope')=='editorial_only','Conteúdo de área ainda não possui vínculo executável no App.')
    data(p)['area_content']=copy.deepcopy(rows)
def approve(p,step,actor,*,facts_confirmed=False,enable_interface_rehearsal=False,root=None,model=None,without_review=False):
    import core,editorial,navigation_texts as nt,locality_selection
    actor=actor.strip() if isinstance(actor,str) else ''
    require_previous(p,step);w=data(p)
    if without_review and step in ('descriptions','partition','scripts','audio'):
        if step=='descriptions':require(bool(p['routes']) and all(r['overview'].strip() for r in p['routes']),'Prepare as descrições antes de aprovar.')
        elif step=='partition':require(bool(p.get('section_partition')),'Prepare a partição antes de aprovar.')
        elif step=='scripts':require(bool(w.get('scripts_generated_at')),'Gere os roteiros antes de aprovar.')
        elif step=='audio':
            require(root is not None and model is not None,'Verificação do acervo indisponível.')
            verified={}
            for t in core.texts(p):
                a=p['audio'].get(t['id']);require(a and a.get('spec')==core.audio_spec(p,t['text'],model),'Gere os áudios atuais antes de aprovar.')
                if a.get('reuse_contract'):
                    import audio_reuse
                    audio_reuse.validate_record(p,a,t['text'],root/'audio',model,verified)
                    continue
                file=root/'audio'/(a['key']+'.wav')
                if a['key'] not in verified:
                    require(file.is_file(),'Integridade da gravação inválida.');verified[a['key']]=core.digest(file.read_bytes())
                require(verified[a['key']]==a['sha256'],'Integridade da gravação inválida.')
        previous=w['approvals'].get(step)
        if previous:w['history'].append({'step':step,'previous':copy.deepcopy(previous),'replaced_at':now()})
        w['approvals'][step]={'fingerprint':fingerprints(p)[step],'reviewed_by':actor,'reviewed_at':now(),'scope':'preparation_editorial','review_mode':'without_review'}
        return
    if step=='map':require(p.get('source') and p.get('name','').strip() and p.get('location','').strip() and p.get('description','').strip(),'Importe o mapa e confira nome, local e descrição.')
    elif step=='selection':
        locality_selection.validate(p,p.get('selected_locality_ids'));require(len(locality_selection.effective(p))>=2,'Selecione pelo menos duas localidades/unidades finais.')
    elif step=='connections':
        c=w.get('connections');require(c and c['selection_hash']==selected_hash(p),'Refaça o teste para a seleção atual.');require(c['report']['all_pairs_have_route'],'Há pares sem trajeto calculável. Revise a seleção ou os vínculos no mapa.')
    elif step=='routes':
        require(bool(p['routes']),'Prepare a lista de trajetos.');coverage={(r.get('origin_locality_id'),r.get('destination_locality_id')) for r in p['routes']}
        required={(x['origin'],x['destination']) for x in w['connections']['report']['pairs'] if x['status']=='connected'}
        require(required<=coverage,'A lista ainda não cobre todos os pares de localidades selecionadas.')
        for r in p['routes']:core.route_path(p,r['origin'],r['destination'],r['segment_ids'])
        w['visual_subgraph']=source_subgraph(p)
    elif step=='descriptions':
        require(facts_confirmed,'Confirme explicitamente a revisão factual das descrições.')
        require(all(r['overview'].strip() for r in p['routes']),'Há descrição geral vazia.')
        ids=[e['id'] for e in general_entries(p)]
        for e in general_entries(p):nt.check_dependencies(p,e);e['fact_check_status']='confirmed'
        nt.approve_many(p,ids,actor or 'Responsável não informado')
    elif step=='partition':require(p.get('section_partition',{}).get('workflow_reviewed') and p['section_partition'].get('status')=='approved','Revise e aprove a partição proposta.')
    elif step=='scripts':
        require(facts_confirmed and enable_interface_rehearsal,'Confirme a revisão dos roteiros e o uso somente para ensaio de interface.')
        require(w.get('scripts_generated_at'),'Gere os roteiros após aprovar a partição.')
        for r in p['routes']:
            plan=next(x for x in p['section_partition']['routes'] if x['route_id']==r['id'])
            require([s['segment_ids'] for s in r['sections']]==[s['segment_ids'] for s in plan['sections']],'A divisão do roteiro diverge da partição aprovada. Revise a partição/exceção antes de aprovar.')
            require(r['sections'] and all(s['text'].strip() and s.get('end_reference') for s in r['sections']) and all(i['text'].strip() for i in r['instructions'].values()),'Complete textos e referências antes de aprovar.')
            w['history'].append({'action':'script_review_assertions','route_id':r['id'],'notes':[copy.deepcopy(x.get('suggestion_notes',[])) for x in r['sections']+list(r['instructions'].values())],'reviewed_by':actor,'at':now(),'scope':'editorial_only'})
            for x in r['sections']+list(r['instructions'].values()):x['suggestion_notes']=[];x.pop('semantic_review',None)
            editorial.approve(p,r);r['ready']=True
        ids={b['text_id'] for b in p.get('navigation_texts',{}).get('bindings',[]) if b['purpose'] not in ('alternative_summary','journey_overview')}
        for e in p.get('navigation_texts',{}).get('entries',[]):
            if e['id'] in ids:e['fact_check_status']='confirmed'
        nt.approve_many(p,list(ids),actor or 'Responsável não informado')
    elif step=='audio':
        require(root is not None and model is not None,'Verificação do acervo de áudio indisponível.')
        for t in core.texts(p):
            require(bool(t['text'].strip()),'Texto de áudio vazio.');a=p['audio'].get(t['id']);require(a and a.get('reviewed'),'Ouça e aprove cada gravação antes de concluir esta etapa.')
            require(a['spec']==core.audio_spec(p,t['text'],model),'Gravação desatualizada.')
            if a.get('reuse_contract'):
                import audio_reuse
                audio_reuse.validate_record(p,a,t['text'],root/'audio',model)
                continue
            file=root/'audio'/(a['key']+'.wav')
            require(file.is_file() and core.digest(file.read_bytes())==a['sha256'],'Integridade da gravação inválida.')
    elif step=='release':
        require(root is not None and model is not None,'Validação de exportação indisponível.')
        result=core.validate(p,root/'audio',model,_skip_workflow=True);require(not result['errors'],'\n'.join(result['errors']))
    previous=w['approvals'].get(step)
    if previous:w['history'].append({'step':step,'previous':copy.deepcopy(previous),'replaced_at':now()})
    w['approvals'][step]={'fingerprint':fingerprints(p)[step],'reviewed_by':actor.strip(),'reviewed_at':now(),'scope':'preparation_editorial','review_mode':'without_review' if without_review else 'reviewed'}
def export_metadata(p):
    require_approved(p,'release');hashes=fingerprints(p)
    return {'schema_version':1,'project_id':p['id'],'project_revision':p['revision'],'module_id':'visual','workflow_version':project_model.WORKFLOW,
            'source_sha256':p['source']['sha256'],'selection_hash':selected_hash(p),'workflow_hash':hashes['release']}

def approve_interface_release(p,actor,root,model,authorization):
    """Explicit trial gate; never changes normal release or physical eligibility."""
    import core
    require(authorization.get('scope')=='interface_test_without_listening' and authorization.get('interface_test_only') is True
            and bool(authorization.get('authorized_at')) and bool(authorization.get('user_statement')),'Autorização explícita de ensaio ausente.')
    require_previous(p,'release')
    report=core.validate(p,root/'audio',model,_skip_workflow=True,interface_test_without_listening=True,interface_test_only=True)
    require(not report['errors'],'\n'.join(report['errors']))
    w=data(p);previous=w['approvals'].get('release')
    if previous:w['history'].append({'step':'release','previous':copy.deepcopy(previous),'replaced_at':now()})
    w['approvals']['release']={'fingerprint':fingerprints(p)['release'],'reviewed_by':actor,'reviewed_at':now(),
        'scope':'interface_test_without_listening','review_mode':'without_review','release_authorization':copy.deepcopy(authorization)}
    return report
