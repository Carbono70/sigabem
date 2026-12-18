"""Module 3 modes and timeline contract. Pure validation; no real-data writes."""
import copy
import uuid
from mission_exchange import require,identifier,timestamp,encode,decode,digest,now
from .collection import collection,validate_telemetry,telemetry_summary


def traversal(segments,contexts,mode):
    require(mode in ('single','sequence'),'Modo de percurso inválido.')
    require((mode=='single' and len(segments)==1) or (mode=='sequence' and 2<=len(segments)<=100),'Single usa 1 segmento; sequence usa de 2 a 100.')
    require(len({s['id'] for s in segments})==len(segments),'Sequência não permite repetir segmentos.')
    result=[]
    for i,s in enumerate(segments):
        attrs=s['attributes'];require(attrs.get('piso_tatil') is True,'A missão 3 aceita somente segmentos com piso tátil confirmado.')
        a,b=attrs.get('nodeA'),attrs.get('nodeB')
        require(all(isinstance(v,str) and 0<len(v)<=512 for v in (a,b)) and a!=b,'Segmento sem nós A/B explícitos distintos.')
        direction=contexts[s['id']]['direction'];require(direction in ('A-B','B-A'),'Sentido inválido.')
        start,end=(a,b) if direction=='A-B' else (b,a)
        if result:require(result[-1]['end_node_id']==start,'Sequência desconectada: os nós explícitos das etapas não coincidem.')
        result.append(dict(step_index=i,segment_id=s['id'],segment_rev=s['rev'],direction=direction,start_node_id=start,end_node_id=end))
    return result


def mode_collection(value,capture_mode):
    require(capture_mode in ('full','express'),'Modo de captura inválido.')
    c=collection(value)
    if capture_mode=='express':
        c['media']={k:k=='video' for k in c['media']};c['answers']['wetness']=False
    # A version 3 execution always contains an accepted recording.
    c['media']['video']=True
    return c


def configure(m,req):
    m['capture_mode']=req.get('capture_mode','full');m['traversal_mode']=req.get('traversal_mode','single')
    m['traversal']=traversal(m['segments'],m['contexts'],m['traversal_mode'])
    m['collection']=mode_collection(m['collection'],m['capture_mode'])
    m['profile']['required_media']=[k for k in ('start_photo','end_photo','video') if m['collection']['media'][k]]
    m['profile']['steps']=(['Localizar o início','Gravar vídeo e marcar passagens','Revisar e exportar'] if m['capture_mode']=='express' else ['Localizar o início','Gravar vídeo e marcar passagens','Fotografar e registrar condições de cada segmento','Revisar e exportar'])
    return m


def validate_mission(m):
    require(m.get('capture_mode') in ('full','express'),'Modo de captura inválido.')
    expected=traversal(m['segments'],m['contexts'],m.get('traversal_mode'))
    require(isinstance(m.get('traversal'),list) and all(isinstance(s,dict) and type(s.get('step_index')) is int and type(s.get('segment_rev')) is int for s in m['traversal']),'Índices e revisões do percurso devem ser inteiros.')
    require(m.get('traversal')==expected,'Percurso diverge dos segmentos, revisões, sentidos ou nós.')
    require(m['collection']==mode_collection(m['collection'],m['capture_mode']),'Pedidos de coleta incompatíveis com o modo.')
    require(m['profile'].get('required_media')==[k for k in ('start_photo','end_photo','video') if m['collection']['media'][k]],'Perfil de mídia incompatível com o modo.')


def guide_name(m,i,mode):return f'guides/{m["id"]}-step-{i:03d}-{mode}.png'


def milliseconds(value):return type(value) is int and 0<=value<=86_400_000


def projection_id(capture_id,step_index):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,f'gragoata-tactile-v3:{capture_id}:step:{step_index}'))


def validate_timeline(e,m,files):
    """Return immutable per-step evidence views, all linked to the same video bytes."""
    validate_mission(m)
    for key in ('capture_mode','traversal_mode'):require(e.get(key)==m[key],'Modo da execução diverge da missão.')
    for key,default in [('answers',{}),('measurements',{}),('counts',None),('occurrences',[])]:
        require(e.get(key,default)==default,'Respostas, contagens e ocorrências devem pertencer à etapa, não à raiz.')
    first=m['traversal'][0]
    require(type(e.get('segment_rev')) is int,'Revisão da âncora deve ser inteira.')
    require(all(e.get(k)==first[k] for k in ('segment_id','segment_rev','direction')),'Âncora da execução deve ser a primeira etapa.')
    media={f['id']:f for f in e.get('media',[])};videos={k for k,v in media.items() if v['kind']=='video'}
    photos={k for k,v in media.items() if v['kind']!='video'}
    takes=e.get('recordings');require(isinstance(takes,list) and 1<=len(takes)<=20,'Informe de 1 a 20 tomadas.')
    ids=set();vids=set();eventids=set();accepted=[];durations={}
    for take in takes:
        require(isinstance(take,dict),'Tomada inválida.');identifier(take.get('take_id'));identifier(take.get('media_id'))
        tid,vid=take['take_id'],take['media_id'];require(tid not in ids and vid not in vids and vid in videos,'Tomada/vídeo repetido ou inexistente.');ids.add(tid);vids.add(vid)
        require(type(take.get('accepted')) is bool and take.get('clock')=='media_elapsed_ms','Estado ou relógio de tomada inválido.')
        timestamp(take.get('time_origin'));duration=take.get('duration_ms');require(milliseconds(duration) and duration>0,'Duração inválida.');durations[vid]=duration
        require(take.get('termination') in ('stop','interrupted'),'Término de tomada inválido.')
        events=take.get('events');require(isinstance(events,list) and 2<=len(events)<=len(m['segments'])+1,'Eventos de tomada inválidos.')
        current=0;last=-1;bounds=[0]
        for j,event in enumerate(events):
            require(isinstance(event,dict),'Evento inválido.');identifier(event.get('id'));require(event['id'] not in eventids,'Evento duplicado.');eventids.add(event['id'])
            t=event.get('elapsed_ms');idx=event.get('step_index');kind=event.get('type')
            require(milliseconds(t) and last<t<=duration and type(idx) is int,'Tempo de evento deve ser inteiro e estritamente crescente.')
            if j==0:require(kind=='start' and t==0 and idx==0,'Tomada deve começar em zero na etapa 0.')
            elif j==len(events)-1:
                require(kind==('stop' if take['termination']=='stop' else 'interrupt') and idx==current and t==duration,'Evento final diverge da duração, etapa ou término.');bounds.append(t)
            else:
                current+=1;require(kind=='transition' and idx==current and current<len(m['segments']),'Passagem deve avançar exatamente uma etapa.');bounds.append(t)
            last=t
        if take['accepted']:accepted.append((take,bounds))
    require(vids==videos,'Vídeo sem tomada vinculada.');require(len(accepted)==1,'É necessária exatamente uma tomada aceita.')
    take,bounds=accepted[0];rows=e.get('segment_results')
    require(isinstance(rows,list) and len(rows)==len(m['segments']),'Informe um resultado por etapa da missão, inclusive as não gravadas.')
    children=[];linkedphotos=set();allfull=True
    for i,(step,row) in enumerate(zip(m['traversal'],rows)):
        require(isinstance(row,dict) and 'operator_profile' not in row,'Perfil do operador pertence à captura, não à etapa.')
        require(isinstance(row,dict) and all(row.get(k)==step[k] for k in ('step_index','segment_id','segment_rev','direction')),'Etapa, segmento, revisão ou sentido divergente.')
        require(type(row.get('step_index')) is int and type(row.get('segment_rev')) is int,'Etapa e revisão devem ser inteiras.')
        require(isinstance(row.get('note',''),str) and len(row.get('note',''))<=6000,'Observações da etapa inválidas.')
        require(isinstance(row.get('answers',{}),dict) and isinstance(row.get('measurements',{}),dict),'Respostas e medições da etapa devem ser objetos.')
        ints=row.get('video_intervals');expected=[]
        require(isinstance(ints,list) and all(isinstance(v,dict) and milliseconds(v.get('start_ms')) and milliseconds(v.get('end_ms')) for v in ints),'Intervalos exigem milissegundos inteiros.')
        if i<len(bounds)-1:expected=[dict(take_id=take['take_id'],media_id=take['media_id'],start_ms=bounds[i],end_ms=bounds[i+1])]
        require(ints==expected,'Intervalo deve corresponder exatamente às transições da tomada aceita, sem lacunas ou sobreposições.')
        require(row.get('coverage') in ('full','partial','unknown'),'Cobertura de etapa inválida.')
        if not ints:require(row['coverage']=='unknown','Etapa não gravada não pode alegar cobertura.')
        if ints and i==len(bounds)-2 and take['termination']=='interrupted':require(row['coverage']!='full','Etapa interrompida não pode ter cobertura completa.')
        allfull &= bool(ints) and row['coverage']=='full'
        pids=row.get('photo_ids');require(isinstance(pids,list) and len(pids)<=300 and all(isinstance(k,str) for k in pids) and len(set(pids))==len(pids) and set(pids)<=photos,'Fotos da etapa inválidas.');linkedphotos.update(pids)
        require(isinstance(row.get('occurrences',[]),list) and all(isinstance(o,dict) for o in row.get('occurrences',[])),'Ocorrências de etapa inválidas.')
        if not ints:require(not pids and not row.get('answers') and not row.get('measurements') and row.get('counts') is None and not row.get('occurrences'),'Etapa não gravada não pode inventar evidências.')
        if m['capture_mode']=='express':
            require(not pids and row.get('answers',{})=={} and row.get('measurements',{})=={} and row.get('counts') is None,'Expresso não deve inventar fotos, condições, medidas ou contagens.')
        for o in row.get('occurrences',[]):
            if o.get('seconds') is not None:
                require(ints and o.get('media_id')==take['media_id'] and isinstance(o['seconds'],(int,float)) and not isinstance(o['seconds'],bool) and bounds[i]<=o['seconds']*1000<bounds[i+1],'Ocorrência fora do intervalo do segmento.')
        # Project only recorded steps; retain every original row in the capture record.
        if ints:
            child={k:copy.deepcopy(v) for k,v in row.items() if k not in ('photo_ids',)}
            child.update(id=projection_id(e['id'],i),mission_id=e['mission_id'],mission_revision=e['mission_revision'],operator_id=e['operator_id'],captured_at=e['captured_at'],capture_execution_id=e['id'],capture_mode=m['capture_mode'],traversal_mode=m['traversal_mode'],recording=copy.deepcopy(take))
            if 'operator_profile' in e:child['operator_profile']=copy.deepcopy(e['operator_profile'])
            else:child.pop('operator_profile',None)
            child['media']=[copy.deepcopy(f) for f in e['media'] if f['id'] in set(pids)|{take['media_id']}]
            if e.get('sensors_file'):child['sensors_file']=e['sensors_file']
            if e.get('supersedes_id'):child['supersedes_id']=projection_id(e['supersedes_id'],i)
            children.append(child)
    require(linkedphotos==photos,'Foto sem vínculo com etapa.')
    expected_coverage='full' if allfull and take['termination']=='stop' else 'partial'
    require(e.get('coverage')==expected_coverage,'Cobertura raiz deve refletir as etapas e a interrupção da tomada.')
    if e.get('sensors_file'):
        sensors=decode(files[e['sensors_file']]);validate_telemetry(sensors)
        require(sensors.get('execution_id')==e['id'],'Sensores devem referir a captura original.')
        require(sensors.get('media_id') is None or sensors['media_id'] in videos,'Sensores vinculados a vídeo inexistente.')
        for sample in sensors.get('samples',[]):
            mid,t=sample.get('media_id'),sample.get('media_t_ms')
            require((mid is None)==(t is None),'Sincronização requer media_id e media_t_ms juntos.')
            if mid is not None:require(mid in durations and isinstance(t,(int,float)) and not isinstance(t,bool) and 0<=t<=durations[mid],'Amostra fora da tomada ou com vídeo desconhecido.')
    return children


def receive_plan(store,db,manifest,files):
    require(manifest['kind']=='results' and manifest['module_id']=='tactile','Pacote não é um resultado tátil.')
    require('results.json' in files and len(files['results.json'])<=16*1024**2,'Resultados ausentes ou grandes demais.')
    obj=decode(files['results.json']);require(isinstance(obj,dict) and isinstance(obj.get('executions'),list) and len(obj['executions'])==1,'Retorno 3 deve conter exatamente uma captura.')
    e=obj['executions'][0];require(isinstance(e,dict),'Captura inválida.');identifier(e.get('id'))
    m=store.get(db,e.get('mission_id'),'mission');require(m.get('module_version')==3 and m['project_id']==manifest['project_id'],'Perfil ou projeto da captura incompatível.')
    used=store._validate_execution(e,m,files)|{'results.json'};require(used==set(files),'Arquivos sem vínculo com a captura.')
    children=validate_timeline(e,m,files)
    # Check original capture lineage, independent of its per-segment projections.
    known={x['id']:x for x in store.items(db,'capture')};identity=digest(encode(e)+encode({k:digest(v) for k,v in files.items() if k!='results.json'}))
    row=db.execute('SELECT kind,body FROM objects WHERE id=?',(e['id'],)).fetchone()
    require(not row or row[0]=='capture' and decode(row[1])['evidence_hash']==identity,'ID original de captura reutilizado com outro conteúdo.')
    known[e['id']]=dict(id=e['id'],project_id=m['project_id'],evidence=e)
    successors={}
    for cid,c in known.items():
        parent=c['evidence'].get('supersedes_id')
        if not parent:continue
        identifier(parent);require(parent!=cid and (parent not in successors or successors[parent]==cid),'Correção de captura cíclica ou com bifurcação.');successors[parent]=cid
        if parent in known:
            prev=known[parent];require(prev['project_id']==c['project_id'] and all(prev['evidence'].get(k)==c['evidence'].get(k) for k in ('mission_id','mission_revision')),'Correção pertence a outra missão/revisão.')
        else:
            occupied=db.execute('SELECT kind FROM objects WHERE id=?',(parent,)).fetchone();require(not occupied,'Correção referencia registro que não é captura versão 3.')
        seen={cid};cursor=parent
        while cursor in known:
            require(cursor not in seen,'Ciclo de correções de captura.');seen.add(cursor);cursor=known[cursor]['evidence'].get('supersedes_id')
    projected={'results.json':encode({'executions':children})}
    for child in children:
        for f in child['media']:projected[f['file']]=files[f['file']]
        if child.get('sensors_file'):projected[child['sensors_file']]=files[child['sensors_file']]
    items,package_hash=store._receive_plan(db,manifest,projected,_projected=True)
    capture=dict(id=e['id'],project_id=m['project_id'],evidence=copy.deepcopy(e),evidence_hash=identity,execution_ids=[c['id'] for c in children],received_at=now(),module_version=3,
        media=[{**f,'sha256':digest(files[f['file']]),'size':len(files[f['file']])} for f in e['media']],sensor_hash=digest(files[e['sensors_file']]) if e.get('sensors_file') else None)
    for item,old in items:
        item['capture_execution_id']=e['id'];item['step_index']=item['evidence']['step_index'];item['module_version']=3
        if e.get('sensors_file'):
            original=decode(files[e['sensors_file']]);window=item['evidence']['video_intervals'][0]
            samples=[{**s,'segment_t_ms':s['media_t_ms']-window['start_ms']} for s in original.get('samples',[]) if s.get('media_id')==window['media_id'] and s.get('media_t_ms') is not None and window['start_ms']<=s['media_t_ms']<window['end_ms']]
            sliced={**original,'samples':samples,'steps':None};item['telemetry']=telemetry_summary(sliced)
            item['sensor_window']={**window,'synchronized_samples':len(samples),'original_samples':len(original.get('samples',[])),'steps_distributed':False}
        if m['capture_mode']=='express':item['warnings'].append('Modo expresso: condições e fotos não coletadas; não inferir conservação ou conformidade.')
    items[0][0]['_capture_record']=capture
    return items,package_hash


def reconcile_captures(store,db):
    """A correction replaces the entire capture, including unvisited old steps."""
    captures={c['id']:c for c in store.items(db,'capture')}
    for current in captures.values():
        previous=captures.get(current['evidence'].get('supersedes_id'))
        if not previous:continue
        for key in previous['execution_ids']:
            old=store.get(db,key,'execution');replacement=projection_id(current['id'],old['step_index'])
            is_step=replacement in current['execution_ids']
            changes=dict(superseded_by=replacement if is_step else current['id'],superseded_by_kind='execution' if is_step else 'capture',superseded_by_capture=current['id'])
            if any(old.get(k)!=v for k,v in changes.items()):
                old.update(changes);old['revision']+=1;store.put(db,'execution',old)
