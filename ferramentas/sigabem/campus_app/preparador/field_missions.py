"""Local field-mission preparation; never changes navigation routes or source maps."""
import copy,io,json,sys,zipfile
from pathlib import Path
from core import require,digest,encoded,BASE

def source_geojson(project,root):
    source=project.get('source');require(source,'Importe a fonte cartográfica primeiro.')
    path=root/'sources'/(source['sha256']+'.source')
    raw=path.read_bytes();require(digest(raw)==source['sha256'],'Fonte arquivada com hash divergente.')
    if raw[:2]!=b'PK':
        obj=json.loads(raw.decode('utf-8-sig'))
        require(obj.get('type')=='FeatureCollection','Missões exigem GeoJSON do editor ou ZIP portátil com revisões originais. O snapshot sanitizado não basta.')
        return obj
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist();require(len(names)==len(set(names)),'Entradas duplicadas na fonte.')
        for name in ['manifest.json','records.json']:
            require(name in names and z.getinfo(name).file_size<=32*1024*1024,'Metadados da fonte ausentes ou excessivos.')
        meta=json.loads(z.read('manifest.json'));records=json.loads(z.read('records.json'))
    require(meta.get('format')=='gragoata-portable','Fonte portátil incompatível.')
    features=[];nodes=[]
    for r in records:
        if r.get('deleted'):continue
        data=copy.deepcopy(r.get('data',{}))
        if r.get('kind')=='node':nodes.append(copy.deepcopy(r))
        if data.get('geometry'):
            gm={k:copy.deepcopy(r[k]) for k in ['id','rev','kind','layer_id'] if k in r}
            geometry=data.pop('geometry');data['_gragoata']=gm
            if r.get('layer_id')=='rotas':data['type']='route'
            features.append({'type':'Feature','id':r['id'],'geometry':geometry,'properties':data})
    return {'type':'FeatureCollection','features':features,'gragoata':{'coordinate_system':'EPSG:4326','project':meta['project'],'records':nodes}}

def validate_walk(snapshot,walk,mode):
    require(mode in ['single','sequence'],'Escolha segmento individual ou sequência.')
    require(isinstance(walk,list) and 1<=len(walk)<=100,'Selecione de 1 a 100 segmentos.')
    require(mode!='single' or len(walk)==1,'Uma missão individual contém um segmento.')
    require(mode!='sequence' or len(walk)>=2,'Uma sequência contém ao menos dois segmentos.')
    segments={s['id']:s for s in snapshot['segments']};seen=set();steps=[]
    nodes=snapshot.get('nodes',{})
    for i,item in enumerate(walk):
        require(isinstance(item,dict) and isinstance(item.get('segment_id'),str),'Etapa inválida.')
        sid=item['segment_id'];direction=item.get('direction')
        require(sid in segments and sid not in seen,'Segmento ausente ou repetido na sequência.')
        require(direction in ['A-B','B-A'],'Informe o sentido A→B ou B→A de cada etapa.')
        s=segments[sid];coords=s.get('geometry',{}).get('coordinates',[])
        require(s.get('piso_tatil') is True,f"Segmento {s.get('number',sid)}: a missão tátil exige piso tátil confirmado na fonte.")
        require(s.get('geometry',{}).get('type')=='LineString' and len(coords)>=2,'Segmento sem geometria válida.')
        forward=direction=='A-B';start,end=(coords[0],coords[-1]) if forward else (coords[-1],coords[0])
        na,nb=(s.get('nodeA'),s.get('nodeB')) if forward else (s.get('nodeB'),s.get('nodeA'))
        require(na in nodes and nb in nodes and nodes[na]==start and nodes[nb]==end,f"Etapa {i+1} · segmento {s.get('number',sid)}: nós explícitos ausentes ou incoerentes. Corrija a fonte; proximidade não cria conexão.")
        if steps:require(steps[-1]['end_node_id']==na,f"Entre etapas {i} e {i+1}: segmentos não conectados no sentido escolhido.")
        steps.append({'segment_id':sid,'number':s.get('number',sid),'direction':direction,'start':copy.deepcopy(start),'end':copy.deepcopy(end),'start_node_id':na,'end_node_id':nb})
        seen.add(sid)
    return steps

def domain_store(root,namespace=None):
    module_root=BASE.parent.parent/'video_tatil'
    if str(module_root) not in sys.path:sys.path.insert(0,str(module_root))
    from tatil.missions import MissionStore
    folder=root/'field-missions'
    if namespace is not None:
        require(isinstance(namespace,str) and len(namespace)==16 and all(c in '0123456789abcdef' for c in namespace),'Projeto local inválido.')
        folder=folder/namespace
    return MissionStore(folder)

def prepare_base(project,root,store):
    obj=source_geojson(project,root)
    for f in obj.get('features',[]):
        props=f.get('properties',{})
        if props.get('type')=='route':
            rev=props.get('_gragoata',{}).get('rev')
            require(type(rev) is int and rev>0,'Segmento sem revisão original. Reimporte a fonte do editor; não será inventada uma revisão.')
    base=store.import_map(encoded(obj));snapshot=project['source']['snapshot']
    require(base['project_id']==snapshot['project_id'] and base['map_revision']==snapshot['revision'],'A revisão da fonte arquivada diverge do projeto local.')
    return base

def list_missions(project,root):
    store=domain_store(root,project['id'])
    return {'missions':store.summary()['missions']}

def create(project,root,request):
    require(project.get('source'),'Importe a fonte cartográfica primeiro.')
    steps=validate_walk(project['source']['snapshot'],request.get('walk'),request.get('mode'))
    capture=request.get('capture_mode');require(capture in ['full','express'],'Modo de coleta inválido.')
    store=domain_store(root,project['id']);base=prepare_base(project,root,store)
    archived={s['id']:s for s in base['segments']};current={s['id']:s for s in project['source']['snapshot']['segments']}
    for step in steps:
        sid=step['segment_id'];require(sid in archived and archived[sid]['geometry']==current[sid]['geometry'],'Geometria do segmento diverge da fonte arquivada.')
        if request['mode']=='sequence':require(all(archived[sid]['attributes'].get(k)==current[sid].get(k) for k in ['nodeA','nodeB']),'Conexões divergem da fonte arquivada.')
    from tatil.mission_rules import CHECKS
    req={'base_id':base['id'],'segment_ids':[s['segment_id'] for s in steps],
         'module_version':3,'capture_mode':capture,'traversal_mode':request['mode'],
         'title':request.get('title'),'operator':request.get('operator'),'instructions':request.get('instructions',''),
         'collection':request.get('collection'),'return_contact':request.get('return_contact',{'email':''}),
         'checks':[c['id'] for c in CHECKS],'contexts':{s['segment_id']:{'direction':s['direction']} for s in steps}}
    mission=store.save_mission(req)
    require(mission.get('module_version')==3,'Atualize o emissor compartilhado para o contrato 3 antes de criar missões.')
    return {'mission':mission}

def export(project,root,ids):
    store=domain_store(root,project['id']);raw=store.export_bundle(ids,'Missões de campo — '+project['name'][:130])
    from mission_exchange import unpack
    manifest,_=unpack(raw)
    folder=root/'mission-exports';folder.mkdir(exist_ok=True)
    filename='missions-'+manifest['package_id']+'.zip';target=folder/filename
    if target.exists():require(target.read_bytes()==raw,'Identidade de pacote já existe com outro conteúdo.')
    else:
        with target.open('xb') as stream:stream.write(raw)
    return {'filename':filename,'sha256':digest(raw),'bytes':len(raw),'module_version':manifest['module_version'],'mission_count':len(ids)}
