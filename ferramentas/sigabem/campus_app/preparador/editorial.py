"""Deterministic, map-derived editorial suggestions. Never a field approval."""
import copy, hashlib, json, math, uuid
from datetime import datetime, timezone
from pathlib import Path

VERSION='editorial-local-v11'
DEFAULT={'close_decisions_m':1.0,'merge_forward':True,'close_warning':'Atenção: as próximas orientações são bem próximas, em sequência.','next_connector':'Logo em seguida,','max_segments':5,'confirmations':['Me avise quando chegar lá.','Quando chegar a esse ponto, me avise.','Confirme sua chegada para prosseguirmos.'],
         'arrival':'Chegou ao seu destino?','farewell':'Até a próxima. Siga Bem!'}
TERMS=['bifurcação','cruzamento','ao encontrar']

def stamp():return datetime.now(timezone.utc).isoformat()
def hash_value(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def profile(p):
    result={**DEFAULT,**p.get('editorial_profile',{})}
    value=result['close_decisions_m']
    if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=10:raise ValueError('Informe uma proximidade entre 0 e 10 metros; 0 desativa o agrupamento por distância.')
    if type(result['merge_forward']) is not bool:raise ValueError('A opção de unir comandos repetidos deve ser sim ou não.')
    if type(result['max_segments']) is not int or not 2<=result['max_segments']<=10:raise ValueError('Use de 2 a 10 segmentos por trecho.')
    if not isinstance(result['confirmations'],list) or not 1<=len(result['confirmations'])<=10 or any(not isinstance(x,str) or not x.strip() or len(x)>250 for x in result['confirmations']):raise ValueError('Informe de 1 a 10 frases de confirmação, até 250 caracteres cada.')
    for k in ['arrival','farewell','close_warning','next_connector']:
        if not isinstance(result[k],str) or not result[k].strip() or len(result[k])>500:raise ValueError('Preencha a frase de '+k+'.')
    return result

def signature(p,r,ids):
    paths={x['id']:x for x in r['path']}
    return hash_value({'source':p['source']['sha256'],'project':p['source']['snapshot']['project_id'],
                       'segments':[(sid,paths[sid]['forward']) for sid in ids],
                       'origin':r['origin'],'destination':r['destination']})

def section_key(p,r,ids):
    # Include local geometry, adjacent branches and POI names via immutable source hash.
    paths={x['id']:x for x in r['path']}
    return hash_value({'profile':profile(p),'source':p['source']['sha256'],'segments':[(sid,paths[sid]['forward']) for sid in ids]})

def review_hash(r):
    return hash_value({k:r.get(k) for k in ['origin','destination','segment_ids','overview','farewell','sections','instructions']})

def archive(p,r,status):
    entry={'id':uuid.uuid4().hex[:16],'created_at':stamp(),'status':status,'generator':VERSION,
           'key':signature(p,r,r['segment_ids']),'source_sha256':p['source']['sha256'],'route':copy.deepcopy(r)}
    p.setdefault('editorial_archive',[]).append(entry);return entry

def angle(a,b):
    return math.degrees(math.atan2(b[1]-a[1],(b[0]-a[0])*math.cos(math.radians(a[1]))))
def diff(a,b):return (b-a+180)%360-180
def turn(a,b):
    d=diff(a,b)
    return 'em frente' if abs(d)<25 else 'à esquerda' if 25<=d<155 else 'à direita' if -155<d<=-25 else None
def tangent(points,start=True):
    seq=points if start else list(reversed(points))
    for pt in seq[1:]:
        if pt!=seq[0]:return angle(seq[0],pt) if start else angle(pt,seq[0])
    return None

def with_article(ref):
    return ('o ' if ref.startswith(('final','início','cruzamento','encontro')) else 'a ')+ref

def fluent_parts(parts):
    """Fuse only adjacent plain forward commands inside one section.

    Junctions, curves, ramps and references remain explicit barriers. Detailed
    segment instructions are kept independent for playback out of sequence.
    """
    result=[]
    for text in parts:
        if result and result[-1]=='Continue em frente.' and text.startswith('Continue em frente.'):
            result[-1]=text
        else:
            result.append(text)
    return result

def suggest(p,r,shared=None,replace=False):
    from route_network import build_graph,warning,segment_warning
    settings=profile(p)
    populated=any(s.get('text','').strip() for s in r['sections']) or any(i.get('text','').strip() for i in r['instructions'].values()) or bool(r['overview'].strip())
    if populated and not replace:return False
    if populated:archive(p,r,'before_regeneration')
    graph,_,edges,_=build_graph(p['source']['snapshot']);pois=p['source']['snapshot']['pois'];names={x['id']:x['name'] for x in pois}
    import map_references
    reference_catalog=map_references.catalog(p['source']['snapshot']);reference_sources={}
    path=r['path'];oriented=[]
    for item in path:
        s=edges[item['id']];coords=s['geometry']['coordinates'];oriented.append(coords if item['forward'] else list(reversed(coords)))
    def junction(node):
        branches=graph.get(node,[])
        if len(branches)==4:return 'cruzamento'
        if len(branches)!=3:return 'encontro de caminhos' if len(branches)>4 else None
        return 'bifurcação'
    def semantics(node):return p['source']['snapshot'].get('node_metadata',{}).get(node.removeprefix('node:'),{}).get('connection_semantics',{})
    def physical_reference(node):
        metadata=p['source']['snapshot'].get('node_metadata',{}).get(node.removeprefix('node:'),{})
        sem=metadata.get('connection_semantics',{})
        if sem.get('physical_reference')=='confirmed':return metadata.get('reference_description') or sem.get('reference_description')
        return None
    def condition(e):return tuple(e.get(k) for k in ('piso_tatil','piso','acessivel','rampa','escada','rua','vehicle_risk','faixa_pedestre'))
    def known_mode_change(before,after):
        a,b=before.get('piso_tatil'),after.get('piso_tatil')
        if type(a) is bool and type(b) is bool and a!=b:return True
        # Absence of interruption metadata is uncertainty, not a physical return.
        x,y=before.get('tatil_interrupcoes'),after.get('tatil_interrupcoes')
        return a is True and b is True and type(x) is bool and type(y) is bool and x!=y
    def boundary(i):
        if not i:return {'maneuver':False,'mode_change':False,'condition_change':False,'alert':False,'physical_reference':None,'topology':None}
        before=edges[path[i-1]['id']];after=edges[path[i]['id']];node=path[i-1]['end_node']
        a=tangent(oriented[i-1],False);b=tangent(oriented[i]);direction=turn(a,b) if a is not None and b is not None else None
        return {'maneuver':direction!='em frente','direction':direction,'mode_change':known_mode_change(before,after),
                'condition_change':condition(before)!=condition(after),'alert':(after.get('rua') is True or after.get('vehicle_risk')=='present') and not (before.get('rua') is True or before.get('vehicle_risk')=='present'),
                'physical_reference':physical_reference(node),'topology':{'node_id':node,'degree':len(graph.get(node,[])),'connection_semantics':copy.deepcopy(semantics(node))}}
    def end_reference(i):
        if i==len(path)-1:return names[r['destination']]
        reviewed=r.get('workflow_partition_refs')
        if reviewed:
            import section_partition
            if reviewed['source_sha256']==p['source']['sha256'] and reviewed['route_fingerprint']==section_partition.fingerprint(r):
                ref=reviewed['references'].get(path[i]['id'])
                if ref:return ref
        node=path[i]['end_node'];j=junction(node)
        ref=physical_reference(node)
        if ref:return ref
        current=edges[path[i]['id']];nxt=edges[path[i+1]['id']]
        if current.get('rampa') and not nxt.get('rampa'):return 'final da rampa'
        if not current.get('rampa') and nxt.get('rampa'):return 'início da rampa'
        named=[x['name'] for x in pois if 'node:'+str(x.get('source_node_id'))==node and x.get('name')]
        if named:return named[0]
        a=tangent(oriented[i],False);b=tangent(oriented[i+1]);direction=turn(a,b) if a is not None and b is not None else None
        mapped=map_references.reference(p['source']['snapshot'],reference_catalog,node,path[i]['id'],path[i+1]['id'])
        if mapped:
            reference_sources[path[i]['id']]=mapped
            return mapped['text']
        # A technical node alone does not create a checkpoint.
        return None
    def command(i,grouped=False):
        e=edges[path[i]['id']];pending=[]
        if i==0:
            text='Parta de '+with_article(names[r['origin']])+'.'
            text=text.replace('Parta de a ','Parta da ').replace('Parta de o ','Parta do ')
            pending.append('Confirmar a orientação inicial de saída do ponto de origem.')
        else:
            a=tangent(oriented[i-1],False);b=tangent(oriented[i]);d=turn(a,b) if a is not None and b is not None else None
            j=physical_reference(path[i-1]['end_node'])
            if d is None:text='Siga pelo caminho indicado no mapa.';pending.append('Mudança de direção ambígua; conferir orientação.')
            elif d=='em frente':text='Continue em frente.'
            elif j:text='Ao encontrar '+with_article(j)+', siga '+d+'.'
            else:text='Vire '+d+'.';pending.append('Confirmar marco físico e sentido da mudança de direção.')
        if i in close_to_previous:
            text=settings['next_connector'].strip()+' '+text[0].lower()+text[1:]
        if i>0 and edges[path[i-1]['id']].get('rampa') and not e.get('rampa'):
            text=('Logo ao final da rampa, '+text[0].lower()+text[1:]) if i not in close_to_previous else ('Ao final da rampa, '+text[0].lower()+text[1:])
        elif i>0 and not edges[path[i-1]['id']].get('rampa') and e.get('rampa'):
            text='Na entrada da rampa, '+text[0].lower()+text[1:]
        if i in close_to_next:text=settings['close_warning'].strip()+' '+text
        if e.get('rua') is True or e.get('vehicle_risk')=='present':
            text='Atenção: o próximo trecho está cadastrado como zona de circulação de veículos. '+text
            pending.append('Conferir limites da zona de veículos, referências de travessia e retomada; não presumir faixa ou prioridade.')
        if i and boundary(i)['mode_change']:
            text+=' '+('Deixe a referência tátil e passe a se orientar por metros e marcos.' if e.get('piso_tatil') is False else 'Confirme o reencontro com o piso tátil antes de voltar a segui-lo.' if e.get('piso_tatil') is True and e.get('tatil_interrupcoes') is not True else 'A mudança da referência tátil precisa ser conferida.')
            pending.append('Revisar marcos, distâncias e incerteza na transição de orientação.')
        caution=segment_warning({**e,'length_m':None} if grouped else e)
        if caution:text+=' '+caution
        if e.get('rampa'):
            slope=e.get('slope_direction')
            if slope in ['forward','reverse']:
                uphill=(slope=='forward')==path[i]['forward'];text+=' '+('Suba' if uphill else 'Desça')+' a rampa.'
            else:text+=' Siga pela rampa.';pending.append('O mapa não informa o sentido de subida da rampa.')
        elif e.get('escada') and e.get('step_count')==1:
            pending.append('Conferir o sentido de passagem pelo degrau e suas referências de alerta.')
        elif e.get('escada'):
            slope=e.get('slope_direction')
            if slope in ['forward','reverse']:text+=' '+('Suba' if (slope=='forward')==path[i]['forward'] else 'Desça')+' a escada.'
            else:text+=' Siga pela escada.';pending.append('O mapa não informa o sentido de subida da escada.')
        ref=end_reference(i)
        if ref:text+=' Siga até '+with_article(('próxima ' if ref.startswith(('bifurcação','curva')) else '')+ref)+'.'
        # A geometric endpoint is not a physical checkpoint.
        return text,pending
    # Decision positions are measured along the oriented route, not by straight-line proximity.
    positions=[0.0]
    for item in path:positions.append(positions[-1]+edges[item['id']]['length_m'])
    decisions=[]
    for i in range(1,len(path)):
        a=tangent(oriented[i-1],False);b=tangent(oriented[i]);direction=turn(a,b) if a is not None and b is not None else None
        types=[]
        if direction in ['à esquerda','à direita']:types.append('turn')
        if boundary(i)['mode_change']:types.append('guidance_mode')
        if boundary(i)['alert']:types.append('prior_alert')
        before=bool(edges[path[i-1]['id']].get('rampa'));after=bool(edges[path[i]['id']].get('rampa'))
        if before!=after:types.append('ramp_exit' if before else 'ramp_entry')
        if types:decisions.append({'index':i,'types':types,'distance_from_start_m':positions[i]})
    close_pairs=[{'first':a['index'],'second':b['index'],'distance_m':positions[b['index']]-positions[a['index']],'basis':'map_route_geometry'} for a,b in zip(decisions,decisions[1:]) if positions[b['index']]-positions[a['index']]<settings['close_decisions_m']]
    close_to_previous={x['second'] for x in close_pairs}
    close_to_next={x['first'] for x in close_pairs}-close_to_previous
    clustered={x[k] for x in close_pairs for k in ['first','second']}
    commands=[command(i) for i in range(len(path))]
    events=[]
    for i in range(len(path)):
        text,notes=command(i,grouped=True)
        movement=text.split(' Siga até ')[0]
        events.append({'segment_id':path[i]['id'],'movement':movement,
                       'kind':'continuity' if i and not any(boundary(i)[k] for k in ('maneuver','mode_change','condition_change','alert')) else 'decision',
                       'reference':end_reference(i),'notes':notes})
    cuts=[];start=0
    for i,item in enumerate(path):
        last=i==len(path)-1;e=edges[item['id']];nxt=edges[path[i+1]['id']] if not last else {}
        change=boundary(i+1) if not last else {}
        if last or any(change.get(k) for k in ('maneuver','mode_change','condition_change','alert')):
            cuts.append((start,i));start=i+1
    import section_partition
    planned=section_partition.cuts(p,r,end_reference,clustered)
    if planned is not None:
        required={end for _,end in cuts};proposed={end for _,end in planned}
        if not required<=proposed:raise ValueError('Partição aprovada atravessa manobra, mudança de orientação/condição ou alerta. Gere nova prévia.')
        cuts=planned
    sections=[];instructions={};all_pending=[];reused_instructions={}
    library=[x for x in (shared or []) if x.get('generator')==VERSION]
    # Approved exact-direction sections can be reused across routes with compatible contexts.
    for n,(start,end) in enumerate(cuts):
        ids=[x['id'] for x in path[start:end+1]];ref=end_reference(end);pending=[]
        parts=[]
        for event in events[start:end+1]:
            pending.extend(event['notes'])
            if settings['merge_forward'] and event['kind']=='continuity' and parts:
                continue
            parts.append(event['movement'])
        length=sum(path[i]['length_m'] for i in range(start,end+1))
        metric=all(edges[x['id']].get('piso_tatil') is False for x in path[start:end+1])
        if metric:
            surface=edges[path[start]['id']].get('piso')
            if isinstance(surface,str) and surface.strip() and surface.strip().casefold() not in ('não informado','nao informado','unknown'):parts.append('O piso está cadastrado como '+surface.lower()+'.')
            else:pending.append('Superfície do trecho métrico ainda não informada.')
            parts.append('Siga por aproximadamente '+str(max(1,round(length)))+' metros, estimados pelo mapa.');pending.append('Conferir a medida acumulada, sua incerteza e os marcos deste trecho sem piso tátil.')
        if ref:
            target=with_article(('próxima ' if ref.startswith(('bifurcação','curva')) else '')+ref)
            if parts and parts[-1]=='Continue em frente.':parts[-1]='Continue em frente até '+target+'.'
            else:parts.append('Siga até '+target+'.')
        title='Até '+with_article(ref) if ref else 'Trecho '+str(n+1)+' · referência pendente'
        sec={'id':uuid.uuid4().hex[:16],'title':title,'segment_ids':ids,'text':' '.join(fluent_parts(parts) if settings['merge_forward'] else parts),'reviewed':False,
             'events':copy.deepcopy(events[start:end+1]),'end_reference':ref,'distance_m':round(length,2),'guidance_method':'metric_guidance' if metric else 'tactile_follow' if all(edges[x['id']].get('piso_tatil') is True for x in path[start:end+1]) else 'unknown','suggestion_notes':list(dict.fromkeys(pending)),'generator':VERSION}
        # Only unresolved end reference and starting orientation affect this grouped section.
        sec['suggestion_notes']=[x for x in sec['suggestion_notes'] if x!='Falta referência reconhecível no fim do segmento.']
        if not ref:sec['suggestion_notes'].append('Falta referência reconhecível no fim do trecho.')
        reusable=next((x for x in reversed(library) if x.get('key')==section_key(p,r,ids) and x.get('status')=='approved' and x.get('context')=={'start':start==0,'end':end==len(path)-1,'origin':r['origin'] if start==0 else None,'destination':r['destination'] if end==len(path)-1 else None}),None)
        if reusable:
            sec.update(text=reusable['text'],title=reusable['title'],suggestion_notes=[],reused_from=reusable['id'])
            reused_instructions.update(reusable.get('instruction_texts',{}))
        sections.append(sec);all_pending+=sec['suggestion_notes']
    checkpoints={end:n for n,(_,end) in enumerate(cuts)}
    for i,item in enumerate(path):
        text,notes=commands[i];checkpoint=i in checkpoints and bool(end_reference(i))
        instructions[item['id']]={'text':text,'confirmable':checkpoint,'checkpoint_reference':end_reference(i) if checkpoint else None,'reviewed':False,'suggestion_notes':notes,'generator':VERSION}
        if item['id'] in reused_instructions:instructions[item['id']].update(text=reused_instructions[item['id']],suggestion_notes=[],reused=True)
    import preparation_rules
    for section in sections:section['text']=preparation_rules.append(p,r,'sections',section['text'],section['segment_ids'])
    for sid,instruction in instructions.items():instruction['text']=preparation_rules.append(p,r,'instructions',instruction['text'],[sid])
    r.update(sections=sections,instructions=instructions,overview='De '+names[r['origin']]+' até '+names[r['destination']]+', em '+str(len(sections))+' trechos. '+('O trajeto inclui rampa. ' if any(edges[x['id']].get('rampa') for x in path) else '')+'A chegada ao destino e o encerramento são confirmações separadas.',farewell=settings['farewell'],ready=False)
    route_warning=warning([edges[x['id']] for x in path])
    if route_warning:r['overview']=route_warning+' '+r['overview']
    r['editorial']={'generator':VERSION,'generated_at':stamp(),'status':'suggested','profile':copy.deepcopy(settings),'geometry_inferences':True,'close_decisions_threshold_m':settings['close_decisions_m'],'close_decisions':close_pairs,'decision_events':decisions,'mandatory_ends':[path[end]['id'] for _,end in cuts],'endpoint_references':{item['id']:end_reference(i) for i,item in enumerate(path)},'endpoint_reference_sources':copy.deepcopy(reference_sources),
                    'notes':['Topologia, referência física e ação dependente do trajeto são avaliadas separadamente; grau do nó não cria referência narrável.','Giros e distâncias são estimados pela geometria e exigem revisão.','Aprovação editorial não é validação em campo.'], 'pending':list(dict.fromkeys(all_pending))}
    r['editorial']['route_actions']=[{'before_segment_id':path[i]['id'],**boundary(i)} for i in range(1,len(path))]
    if planned is not None:r['editorial']['section_partition_id']=p['section_partition']['id']
    archive(p,r,'suggested');return True

def approve(p,r):
    pending=issues(r)
    if pending:raise ValueError('; '.join(x['location']+': '+x['message'] for x in pending))
    if [sid for s in r['sections'] for sid in s['segment_ids']]!=r['segment_ids']:raise ValueError('Confira a divisão dos trechos: a sequência não corresponde ao trajeto.')
    for s in r['sections']:s['reviewed']=True
    for i in r['instructions'].values():i['reviewed']=True
    r.setdefault('editorial',{}).update(status='approved',approved_at=stamp())
    r['editorial']['approved_hash']=review_hash(r)
    archive(p,r,'approved');entries=[]
    for index,s in enumerate(r['sections']):
        entries.append({'generator':VERSION,'id':uuid.uuid4().hex[:16],'key':section_key(p,r,s['segment_ids']),'status':'approved','created_at':stamp(),'source_sha256':p['source']['sha256'],
                        'title':s['title'],'text':s['text'],'segment_ids':s['segment_ids'],
                        'instruction_texts':{sid:r['instructions'][sid]['text'] for sid in s['segment_ids']},
                        'context':{'start':index==0,'end':index==len(r['sections'])-1,'origin':r['origin'] if index==0 else None,'destination':r['destination'] if index==len(r['sections'])-1 else None}})
    return entries


def approve_batch(p,route_ids=None):
    from core import route_path
    available={r['id'] for r in p['routes']}
    if route_ids is None:route_ids=list(available)
    if not isinstance(route_ids,list) or not route_ids or any(not isinstance(x,str) or x not in available for x in route_ids):
        raise ValueError('Selecione ao menos um roteiro existente neste projeto.')
    selected=set(route_ids);entries=[];results=[]
    for index,original in enumerate(p['routes']):
        if original['id'] not in selected:continue
        result={'id':original['id'],'title':original['title']}
        if original.get('editorial',{}).get('approved_hash')==review_hash(original):
            results.append({**result,'status':'already_approved'});continue
        candidate=copy.deepcopy(original)
        try:
            route_path(p,candidate['origin'],candidate['destination'],candidate['segment_ids'])
            added=approve(p,candidate)
        except ValueError as e:
            results.append({**result,'status':'pending','reason':str(e)});continue
        p['routes'][index]=candidate;entries.extend(added)
        results.append({**result,'status':'approved'})
    report={'created_at':stamp(),'results':results,**{status:sum(x['status']==status for x in results) for status in ['approved','already_approved','pending']}}
    p['last_editorial_batch']=report
    return entries,report


def issues(r):
    result=[];ends={s['segment_ids'][-1] for s in r['sections'] if s['segment_ids']}
    modern=r.get('editorial',{}).get('generator')in ['editorial-local-v2','editorial-local-v3','editorial-local-v4','editorial-local-v5','editorial-local-v6','editorial-local-v7','editorial-local-v9','editorial-local-v10',VERSION]
    for n,s in enumerate(r['sections']):
        location='Trecho '+str(n+1)+' — '+s['title']
        if not s.get('text','').strip() or '[' in s.get('text',''):
            result.append({'kind':'checkpoint','location':location,'message':'Texto do trecho incompleto.'})
        if modern and not s.get('end_reference'):
            result.append({'kind':'checkpoint','location':location,'message':'Informe uma referência identificável no final ou una ao próximo trecho.'})
    for item in r['path']:
        sid=item['id'];ins=r['instructions'].get(sid,{})
        location='Instrução do segmento '+str(item['number'])
        if not ins.get('text','').strip() or '[' in ins.get('text',''):
            result.append({'kind':'checkpoint' if sid in ends else 'movement','location':location,'message':'Texto de checkpoint incompleto.' if sid in ends else 'Texto de deslocamento incompleto; esta divisão não exige confirmação física.'})
        if ins.get('semantic_review'):result.append({'kind':'movement','location':location,'message':ins['semantic_review']})
        if modern and (ins.get('confirmable')!=(sid in ends) or (sid in ends and not ins.get('checkpoint_reference'))):
            result.append({'kind':'checkpoint','location':location,'message':'Checkpoint divergente dos trechos; gere novamente ou revise a divisão e sua referência.'})
    return result


def upgrade_project(p):
    """Three-way update against archived generation. Never overwrite customized text."""
    from core import texts
    if p.get('checkpoint_update') and all(r.get('editorial',{}).get('generator') in ['editorial-local-v2','editorial-local-v9','editorial-local-v10',VERSION] for r in p['routes']):return p['checkpoint_update']
    before={t['id']:t['text'] for t in texts(p)};reports=[]
    for r in p['routes']:
        if r.get('editorial',{}).get('generator') in ['editorial-local-v2','editorial-local-v9','editorial-local-v10',VERSION]:continue
        baseline=next((a['route'] for a in reversed(p.get('editorial_archive',[])) if a['route']['id']==r['id'] and a['status']=='suggested'),None)
        if not baseline:
            reports.append({'id':r['id'],'title':r['title'],'pending':[{'location':'Roteiro','message':'Sem versão gerada arquivada para comparar; conteúdo preservado.'}],'customized':['Roteiro inteiro preservado'],'merged':[],'checkpoints':[]});continue
        original=copy.deepcopy(r);archive(p,r,'before_checkpoint_v2')
        sandbox=copy.deepcopy(p);proposal=copy.deepcopy(r)
        suggest(sandbox,proposal,replace=True)
        old_sections={tuple(s['segment_ids']):s for s in r['sections']}
        base_sections={tuple(s['segment_ids']):s for s in baseline['sections']}
        customized=[]
        custom_partition=[s['segment_ids'] for s in r['sections']]!=[s['segment_ids'] for s in baseline['sections']]
        custom_sections=custom_partition or any(any(s.get(k)!=base_sections.get(ids,{}).get(k) for k in ['text','title']) for ids,s in old_sections.items())
        if custom_sections:
            proposal['sections']=copy.deepcopy(r['sections']);customized.append('Divisão/textos de trechos preservados')
            for s in proposal['sections']:
                s['end_reference']=s.get('end_reference') or proposal['editorial']['endpoint_references'].get(s['segment_ids'][-1])
        else:
            for s in proposal['sections']:
                old=old_sections.get(tuple(s['segment_ids']))
                if old:
                    s['id']=old['id'];s['reviewed']=old.get('reviewed',False) if s['text']==old['text'] else False
        ends={s['segment_ids'][-1]:s for s in proposal['sections']}
        for sid,ins in proposal['instructions'].items():
            old=r['instructions'].get(sid,{})
            if old.get('text')!=baseline['instructions'].get(sid,{}).get('text'):
                ins['text']=old.get('text','');ins['semantic_review']='Confira o texto personalizado à luz do checkpoint do trecho.';customized.append('Instrução do segmento '+str(next(x['number'] for x in r['path'] if x['id']==sid)))
            if custom_sections:
                # Keep the coordinator's segmentation and text; expose any semantic mismatch for review.
                if ins['confirmable']!=(sid in ends):
                    ins['text']=old.get('text','');customized.append('Conferir confirmação na instrução '+str(next(x['number'] for x in r['path'] if x['id']==sid)))
                ins['confirmable']=sid in ends;ins['checkpoint_reference']=ends[sid].get('end_reference') if sid in ends else None
            ins['reviewed']=old.get('reviewed',False) if old.get('text')==ins['text'] and old.get('confirmable',True)==ins['confirmable'] else False
        for key in ['overview','farewell']:
            if r[key]!=baseline.get(key):proposal[key]=r[key];customized.append(key)
        r.update(sections=proposal['sections'],instructions=proposal['instructions'],overview=proposal['overview'],farewell=proposal['farewell'],editorial=proposal['editorial'])
        r['editorial']['status']='changed'
        merged=[{'segments':[x['number'] for x in r['path'] if x['id'] in s['segment_ids']],'old_sections':sum(bool(set(old['segment_ids'])&set(s['segment_ids'])) for old in original['sections'])} for s in r['sections'] if tuple(s['segment_ids']) not in old_sections]
        reports.append({'id':r['id'],'title':r['title'],'customized':customized,'merged':merged,'checkpoints':[{'section':i+1,'reference':s.get('end_reference'),'basis':'Nome oficial do destino cadastrado' if i==len(r['sections'])-1 else 'Referência derivada da geometria/conexões ou cadastro do mapa; não verificada em campo','segments':[x['number'] for x in r['path'] if x['id'] in s['segment_ids']]} for i,s in enumerate(r['sections'])],'pending':issues(r)})
    after={t['id']:t['text'] for t in texts(p)}
    affected=[tid for tid,text in after.items() if before.get(tid)!=text]
    for tid in affected:
        if tid in p['audio']:p['audio'][tid].update(reviewed=False,needs_regeneration=True)
    report={'generator':VERSION,'created_at':stamp(),'routes':reports,'affected_audio_ids':affected,'unchanged_texts':sum(before.get(tid)==text for tid,text in after.items()),'removed_audio_ids':[tid for tid in before if tid not in after]}
    p['checkpoint_update']=report
    return report
