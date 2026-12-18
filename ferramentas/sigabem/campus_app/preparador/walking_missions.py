"""Walking producer adapter. No tactile/network precondition, no map mutations."""
import copy,json,math,sys
from pathlib import Path
from core import BASE,require,digest,uid
from field_missions import source_geojson

def store(project,root):
    module_root=BASE.parent.parent/'video_tatil'
    if str(module_root) not in sys.path:sys.path.insert(0,str(module_root))
    from tatil.walking import WalkingStore
    pid=project['id'];require(isinstance(pid,str) and len(pid)==16 and all(c in '0123456789abcdef' for c in pid),'Projeto local inválido.')
    return WalkingStore(root/'walking-missions'/pid)

def planned(project,request):
    source=project.get('source');require(source,'Importe a fonte cartográfica primeiro.')
    snapshot=source['snapshot'];pois={p['id']:p for p in snapshot['pois']}
    manual=request.get('manual_points',[])
    require(isinstance(manual,list) and len(manual)<=100,'Use até 100 pontos manuais.')
    manual_ids=set()
    for item in manual:
        require(isinstance(item,dict) and isinstance(item.get('id'),str) and item['id'].startswith('manual-') and item['id'] not in pois,'Identidade de ponto manual inválida ou repetida.')
        require(isinstance(item.get('name'),str) and 0<len(item['name'].strip())<=200,'Nome do ponto manual ausente ou excessivo.')
        manual_ids.add(item['id']);pois[item['id']]=item
    def point(identifier):
        require(isinstance(identifier,str) and identifier in pois,'Selecione um ponto reconhecível cadastrado na fonte.')
        p=pois[identifier];c=p.get('coordinates')
        require(isinstance(c,list) and len(c)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in c) and -180<=c[0]<=180 and -90<=c[1]<=90,'Ponto sem coordenada WGS84 válida.')
        return {'id':identifier,'label':p['name'],'coordinates':copy.deepcopy(c),**({} if identifier in manual_ids else {'feature_id':p.get('source_id') or identifier})}
    ids=request.get('waypoints',[])
    require(isinstance(ids,list) and len(ids)<=100 and all(isinstance(x,str) for x in ids) and len(set(ids))==len(ids),'Selecione até 100 passagens distintas e ordenadas.')
    return {'start':point(request.get('start')),'end':point(request.get('end')),'waypoints':[point(x) for x in ids],'suggested_path':copy.deepcopy(request.get('suggested_path')),'direction':request.get('direction','unspecified')}

def geojson(project,root):
    obj=source_geojson(project,root);base=obj.get('gragoata',{}).get('project',{});s=project['source']['snapshot']
    require(base.get('id')==s['project_id'] and base.get('revision')==s['revision'],'Revisão da fonte arquivada diverge do projeto.')
    return obj

def create(project,root,request):
    plan=planned(project,request);geo=geojson(project,root)
    # Check point identities against the archived map, not merely an edited snapshot.
    features={f['id']:f for f in geo.get('features',[])}
    for point in [plan['start'],*plan['waypoints'],plan['end']]:
        if 'feature_id' not in point:continue
        f=features.get(point['feature_id'])
        require(f and f.get('geometry')=={'type':'Point','coordinates':point['coordinates']},'Ponto não corresponde à fonte arquivada. Reimporte o mapa.')
    s=project['source']['snapshot']
    operator=copy.deepcopy(request.get('operator'));require(isinstance(operator,dict),'Informe o destinatário da missão.')
    if not operator.get('id'):operator['id']=uid()
    req={'title':request.get('title'),'instructions':request.get('instructions',''),'operator':operator,'submode':request.get('submode'),'planned':plan,'return_contact':request.get('return_contact',{})}
    return {'mission':store(project,root).save_mission(req,s['project_id'],s['revision'])}

def list_missions(project,root):return {'missions':store(project,root).list_missions()}

def export(project,root,ids):
    require(isinstance(ids,list) and ids and all(isinstance(x,str) for x in ids) and len(set(ids))==len(ids),'Selecione missões distintas de Caminhada.')
    raw=store(project,root).export_bundle(ids,geojson(project,root),'Caminhada — '+project['name'][:130])
    from tatil.walking import validate_bundle
    result=validate_bundle(raw);sha=digest(raw)
    folder=root/'mission-exports';folder.mkdir(exist_ok=True)
    name='walking-'+sha+'.zip';target=folder/name
    if target.exists():require(target.read_bytes()==raw,'Arquivo de Caminhada divergente.')
    else:
        with target.open('xb') as f:f.write(raw)
    return {'filename':name,'sha256':sha,'bytes':len(raw),'mission_count':len(result['missions'])}
