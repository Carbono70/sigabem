"""GPS adds explicit capture-location context, never an invented speech timestamp."""
import json
import uuid
from collections import Counter
from functools import lru_cache

@lru_cache(maxsize=2)
def geographic_map(serialized):
    from shapely.geometry import shape
    from shapely.ops import transform,unary_union
    from shapely import make_valid
    from shapely.errors import GEOSException
    from pyproj import Transformer
    from gallery_classifier import catalogue
    state=json.loads(serialized);live={e['id']:e for e in state['entities'] if not e['deleted']}
    project=Transformer.from_crs('EPSG:4326','EPSG:31983',always_xy=True).transform;result={}
    for t in catalogue(state):
        e=live[t['id']];d=e['data'];geoms=[]
        if t['kind']=='locality' and d.get('locality_type')=='unit_establishment':continue
        for record in [e]+[live[id] for id in d.get('representation_ids',[]) if id in live]:
            if record['data'].get('geometry'):
                try:
                    geometry=transform(project,shape(record['data']['geometry']))
                    geoms.append(geometry if geometry.is_valid else make_valid(geometry))
                except (ValueError,TypeError,GEOSException):pass
        if geoms:
            try:result[t['id']]=(t,unary_union(geoms))
            except GEOSException:
                from shapely.geometry import GeometryCollection
                result[t['id']]=(t,GeometryCollection(geoms))
    return project,result

def enrich(item,state,audio):
    from gallery_classifier import catalogue
    from media_classification import norm
    # Generic names repeated in the map (e.g. many objects called "Rampa")
    # cannot identify a particular object from speech alone. GPS still offers
    # nearby candidates explicitly labelled as capture-location context.
    counts=Counter((t['kind'],alias) for t in catalogue(state) for alias in {norm(a) for a in t['aliases']})
    audio=[r for r in audio if r.get('origin')=='learned' or counts[(r['target_kind'],norm(r.get('matched_phrase','')))]<=1]
    geometry=item['data'].get('geometry')
    if not geometry or geometry.get('type')!='Point':return audio
    try:
        from shapely.geometry import shape
        from shapely.ops import transform
        from gallery_classifier import model
        filtered={'entities':[e for e in state['entities'] if e['kind'] in ('feature','layer') or e['data'].get('type')=='locality_record']}
        project,targets=geographic_map(json.dumps(filtered,sort_keys=True))
        point=transform(project,shape(geometry));results=list(audio);disabled=set(model(state)[1].get('disabled_targets',[]));spoken={r['target_id'] for r in audio}
        for r in results:
            if r['target_id'] in targets:
                distance=point.distance(targets[r['target_id']][1]);r['distance_m']=round(distance,1)
                r['gps_context']='GPS de captura; o vídeo pode percorrer outros lugares' if item['data']['kind']=='video' else 'Posição GPS da foto'
                if distance<=30:r['confidence']=min(.99,round(r['confidence']+.12,3))
        candidates=[]
        for id,(target,g) in targets.items():
            if id in disabled or id in spoken:continue
            distance=point.distance(g)
            if distance>(12 if target['kind'] in ('segment','road') else 25):continue
            candidates.append((0 if g.covers(point) else 1,distance,id,target))
        counts={};limits={'segment':3,'road':2,'locality':3,'building':3,'area':3,'partition':3,'point':3}
        for contained,distance,id,t in sorted(candidates,key=lambda row:(row[0],row[1],row[2])):
            counts[t['kind']]=counts.get(t['kind'],0)+1
            if counts[t['kind']]>limits.get(t['kind'],3):continue
            rid=str(uuid.uuid5(uuid.NAMESPACE_URL,item['id']+'|gps|'+id))
            results.append({'id':rid,'target_id':id,'target_name':t['name'],'target_kind':t['kind'],'start_s':None,'end_s':None,'quote':'Coordenadas de captura: '+str(geometry['coordinates']),'origin':'georeference','status':'suggested','confidence':.8 if not contained else .55,'distance_m':round(distance,1),'time_precision':'capture_location','gps_context':'GPS de captura, não uma menção no áudio.'})
        return results
    except ImportError:return audio
