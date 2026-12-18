"""Read-only three-way conflict review and optimistic, selective save plans.

Never resolves conflicts or writes entities. The normal operation/resolve APIs
remain the only mutations and retain their existing validation/history.
"""
import copy,hashlib,json

GEOMETRY={'geometry','curve','shape','nodeA','nodeB','navigation_node_id','junction_node_id','canonical_node_id','crosswalk_id','crosswalk_endpoint','connection_semantics','connectivity_review','connectivity_approvals'}
CHARACTERISTICS={'caminho','piso_tatil','acessivel','rampa','escada','rua','rua_terra','rua_pavimentada','faixa_pedestre','slope_grade','slope_direction','tatil_alerta','tatil_direcional','tatil_interrupcoes'}
NUMBERING={'number','number_namespace','numbering_history'}
LABELS={'geometry':'Traçado / posição','curve':'Curvatura','shape':'Forma','nodeA':'Conexão no extremo A','nodeB':'Conexão no extremo B','navigation_node_id':'Nó de acesso','junction_node_id':'Nó de junção','layer_id':'Camada','deleted':'Situação do objeto','name':'Nome','short_name':'Nome curto','full_name':'Nome extenso','observacoes':'Observações','description':'Descrição','piso':'Piso','estado':'Estado de conservação','status':'Validação','visible':'Visibilidade','locked':'Bloqueio de edição','color':'Cor','width':'Espessura','dashed':'Tracejado','showNumber':'Exibir número','piso_tatil':'Piso tátil','acessivel':'Acessível','rampa':'Rampa','escada':'Escada','rua':'Rua','caminho':'Caminho','faixa_pedestre':'Faixa de pedestre','slope_grade':'Intensidade do aclive','slope_direction':'Sentido da subida','number':'Número','number_namespace':'Espaço de numeração','vehicle_crossing':'Passagem de veículos','vehicle_crossing_type':'Tipo de passagem','vehicle_conditions_review':'Fonte e responsável','vehicle_crossing_type_review':'Fonte do tipo','vehicle_conditions_contract':'Contrato de cadastro','parking_access':'Estacionamento (legado)','vehicle_risk':'Risco (legado)','text':'Texto','purpose':'Finalidade','type':'Categoria','coordinate':'Posição','style':'Aparência','fill':'Preenchimento','flood_prone':'Sujeito a alagamento','warning_tactile_paving_a':'Alerta tátil em A','warning_tactile_paving_b':'Alerta tátil em B','warning_tactile_paving':'Alerta tátil (agregado)'}

def fingerprint(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def title(e):
    if not e:return 'Objeto ainda não criado'
    d=e['data']
    if d.get('type')=='route':return ('Rua R' if d.get('number_namespace')=='road' else 'Segmento ')+str(d.get('number','?'))
    return d.get('display_name') or d.get('name') or d.get('text') or e['id']
def packet(d,key):return {'informed':key in d,'value':copy.deepcopy(d.get(key))}
def group_key(key):
    if key in GEOMETRY:return 'geometry'
    if key in CHARACTERISTICS:return 'characteristics'
    if key in NUMBERING:return 'numbering'
    if key.startswith('vehicle_') or key in {'parking_access'}:return 'vehicles'
    if key.startswith('warning_tactile_paving'):return 'warning_paving'
    return 'field:'+key

def groups(base,proposal,current):
    bs=(base or {}).get('data',{});ps=(proposal or {}).get('data',{});cs=(current or {}).get('data',{});buckets={}
    for key in sorted(set(bs)|set(ps)|set(cs)):
        if key=='style' and all(isinstance(d.get(key,{}),dict) for d in [bs,ps,cs]):
            for child in sorted(set(bs.get(key,{}))|set(ps.get(key,{}))|set(cs.get(key,{}))):
                buckets['style:'+child]=[(['data','style',child],packet(bs.get('style',{}),child),packet(ps.get('style',{}),child),packet(cs.get('style',{}),child),child)]
        else:buckets.setdefault(group_key(key),[]).append((['data',key],packet(bs,key),packet(ps,key),packet(cs,key),key))
    for key in ['layer_id','deleted']:
        buckets['meta:'+key]=[([key],packet(base or {},key),packet(proposal or {},key),packet(current or {},key),key)]
    out=[]
    names={'geometry':'Desenho e conexões (avaliar juntos)','characteristics':'Características do percurso (avaliar juntas)','numbering':'Numeração','vehicles':'Passagem de veículos e fontes','warning_paving':'Alerta tátil e evidências'}
    for key,fields in sorted(buckets.items()):
        changed=[f for f in fields if not (f[1]==f[2]==f[3])]
        if not changed:continue
        bv=[f[1] for f in fields];pv=[f[2] for f in fields];cv=[f[3] for f in fields]
        status='equivalent' if pv==cv else 'saved_only' if pv==bv else 'proposal_only' if cv==bv else 'conflict'
        # Same physical assertions, independently authored evidence. No promotion of approval.
        if status=='conflict' and key=='vehicles':
            facts=['vehicle_crossing','vehicle_crossing_type','vehicle_conditions_contract','parking_access','vehicle_risk']
            if all(packet(ps,k)==packet(cs,k) for k in facts):status='evidence_only'
        out.append({'key':key,'label':names.get(key,LABELS.get(changed[0][4],changed[0][4].replace('_',' '))), 'status':status,
            'signature':fingerprint([key,bv,pv,cv]),'fields':[{'path':p,'label':LABELS.get(label,label.replace('_',' ')),'base':b,'proposal':v,'current':c} for p,b,v,c,label in changed]})
    return out

def source(row):return {k:row[k] for k in ['actor','session','description','at','revision']}
def analyse(store,id,Problem):
    with store.connect() as db:
        db.execute('BEGIN')
        row=db.execute('SELECT * FROM conflicts WHERE id=?',(id,)).fetchone()
        if not row:raise Problem('Conflito não encontrado.',404)
        conflict=dict(row);op=json.loads(conflict['operation']);revision=db.execute('SELECT revision FROM project').fetchone()[0]
        # Only requested objects are needed. Loading every media/catalogue entry
        # makes a one-segment review unnecessarily expensive on real projects.
        entities={target:store.entity(db.execute('SELECT * FROM entities WHERE id=?',(target,)).fetchone()) for target in {c['id'] for c in op['changes']}};items=[]
        for change in op['changes']:
            target=change['id'];current=entities.get(target);expected=change.get('expected_rev',0);base=None;latest_source=None;base_source=None
            if current and current['rev']==expected:base=copy.deepcopy(current)
            # Include both before and after images; the original can predate hundreds of revisions.
            for commit in db.execute('SELECT actor,session,description,at,revision,changes FROM operations WHERE changes LIKE ? ORDER BY seq DESC',('%'+target+'%',)):
                for delta in json.loads(commit['changes']):
                    after=delta.get('after');before=delta.get('before')
                    if after and after['id']==target:
                        if current and after['rev']==current['rev'] and latest_source is None:latest_source=source(commit)
                        if after['rev']==expected and base_source is None:base_source=source(commit)
                    if base is None:
                        for candidate in [after,before]:
                            if candidate and candidate['id']==target and candidate['rev']==expected:base=copy.deepcopy(candidate)
                # A before-image is sufficient proof of the baseline. Do not scan
                # the entire historic database merely to find its original author.
                if (base or expected==0) and (not current or latest_source):break
            proposal={'id':target,'kind':change.get('kind',(base or current or {}).get('kind')),'layer_id':change.get('layer_id',(base or current or {}).get('layer_id')),'deleted':bool(change.get('deleted',False)),'data':copy.deepcopy(change.get('data',(base or {}).get('data',{})))}
            blocked=None
            if current and current.get('deleted') and not proposal['deleted'] and not (base and base.get('deleted')):blocked='O objeto foi removido após o início da edição. Restaure-o conscientemente pela lixeira antes de reaplicar conteúdo antigo.'
            elif base is None and current:blocked='Não foi possível recuperar a versão inicial, ou este ID pertence a outra criação. Não é seguro reaplicar o registro inteiro.'
            elif base and current is None:blocked='O registro atual não foi encontrado. É necessário conferir a restauração antes de reaplicar.'
            gs=groups(base,proposal,current)
            if not current and not base:gs=[{'key':'create','label':'Criar novo objeto','status':'proposal_only','signature':fingerprint(proposal),'fields':[]}]
            items.append({'id':target,'name':title(current or base or proposal),'expected_revision':expected,'current_revision':(current or {}).get('rev'),
                'base':base,'current':current,'proposal':proposal,'base_source':base_source,'current_source':latest_source,
                'same_session':bool(latest_source and latest_source['session']==op.get('session')),'blocked_reason':blocked,'groups':gs,
                'geometry':{k:(v or {}).get('data',{}).get('geometry') for k,v in [('base',base),('current',current),('proposal',proposal)]}})
        return {'id':id,'resolved':bool(conflict['resolved']),'at':conflict['at'],'operation':{k:op.get(k) for k in ['id','actor','session','description','expected_project_revision']},
            'project_revision':revision,'items':items,'blocking_count':sum(bool(e['blocked_reason']) for e in items),
            'conflicting_groups':sum(g['status'] in {'conflict','evidence_only'} for e in items for g in e['groups']),
            'already_saved':all(e['current'] and all(g['status'] in {'saved_only','equivalent'} for g in e['groups']) for e in items),
            'captured_conflict':json.loads(conflict['current'])}

def assign(entity,path,entry):
    d=entity
    for key in path[:-1]:d=d.setdefault(key,{})
    if entry['informed']:d[path[-1]]=copy.deepcopy(entry['value'])
    else:d.pop(path[-1],None)

def prepare(store,req,Problem):
    report=analyse(store,req.get('id'),Problem)
    if report['resolved']:raise Problem('Este aviso já foi resolvido. Atualize a consulta.',409)
    if req.get('expected_project_revision')!=report['project_revision']:raise Problem('O mapa mudou durante a comparação. Atualize as diferenças antes de aplicar.',409)
    choices=req.get('choices',{});signatures=req.get('signatures',{});changes=[]
    if report['blocking_count'] and any(v!='current' for fields in choices.values() for v in fields.values()):raise Problem('Há objeto removido ou sem versão inicial recuperável. Mantenha o mapa salvo ou confira a restauração antes de reaplicar este conjunto.')
    for item in report['items']:
        if item['blocked_reason']:
            if any(v!='current' for v in choices.get(item['id'],{}).values()):raise Problem(item['blocked_reason'])
            continue
        current=item['current'];merged=copy.deepcopy(current or item['proposal']);skip_creation=False
        for group in item['groups']:
            key=group['key'];status=group['status'];choice=choices.get(item['id'],{}).get(key)
            if signatures.get(item['id'],{}).get(key)!=group['signature']:raise Problem('A comparação deste campo mudou. Atualize antes de escolher.',409)
            if choice is None:choice='proposal' if status=='proposal_only' else 'current' if status in {'saved_only','equivalent'} else None
            if choice not in {'current','proposal','both'}:raise Problem('Escolha o que preservar em '+item['name']+': '+group['label'])
            if status in {'saved_only','equivalent'} and choice!='current':raise Problem('Conteúdo já salvo ou alterado somente no mapa deve ser preservado.')
            if choice=='both':
                if status!='evidence_only':raise Problem('Combinar fontes só é permitido quando os fatos cadastrados coincidem.')
                values={k:copy.deepcopy(v) for k,v in item['proposal']['data'].items() if k.startswith('vehicle_') or k=='parking_access'}
                snapshot={'source_id':item['id'],'source_revision':item['expected_revision'],'proposal_operation_id':report['operation']['id'],'proposal_not_previously_saved':True,'captured_at':report['at'],'values':values,'reason':'Fontes alternativas preservadas por decisão explícita na comparação; fatos atuais mantidos, sem elevar aprovação.'}
                history=merged['data'].setdefault('vehicle_conditions_history',[])
                if snapshot not in history:history.append(snapshot)
            elif choice=='proposal':
                if key=='create':continue
                for field in group['fields']:assign(merged,field['path'],field['proposal'])
            elif key=='create':skip_creation=True
        if skip_creation:continue
        if current is None:changes.append({**merged,'expected_rev':0})
        elif any(merged.get(k)!=current.get(k) for k in ['data','deleted','layer_id','kind']):changes.append({**merged,'expected_rev':current['rev']})
    return {'conflict_id':report['id'],'project_revision':report['project_revision'],'changes':changes,'resolve_without_map_change':not changes}
