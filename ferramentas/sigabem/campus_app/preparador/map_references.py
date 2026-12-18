"""References from explicit map features, never proximity or field certification."""
from functools import lru_cache
import json

@lru_cache(maxsize=8)
def _index(serialized):
    result={}
    for record in json.loads(serialized):
        data=record.get('data',{})
        node=data.get('junction_node_id')
        if node and data.get('symbol')=='tactile_alert':
            result.setdefault(str(node),[]).append(record)
    return result

def catalog(snapshot):
    records=[r for r in snapshot.get('locality_context',{}).get('records',[]) if r.get('data',{}).get('symbol')=='tactile_alert']
    return _index(json.dumps(records,sort_keys=True,ensure_ascii=False))

def reference(snapshot,index,node,before,after):
    node=node.removeprefix('node:')
    meta=snapshot.get('node_metadata',{}).get(node,{})
    sem=meta.get('connection_semantics',{})
    if sem.get('physical_reference')=='none_declared' or sem.get('instruction_policy') in ('silent','do_not_announce'):
        return None
    for record in index.get(node,[]):
        data=record['data'];sources={r['id'] for r in data.get('inference',{}).get('sources',[])}
        if not {before,after}<=sources:continue
        if meta.get('tactile_alert_review',{}).get('status')=='not_applicable':continue
        kind=data.get('alert_kind');branches=data.get('inference',{}).get('branches')
        text='bifurcação' if kind in ('t','y') or kind=='angulo' and branches==3 else 'cruzamento' if kind in ('cruzamento','cruz','cross') or branches==4 else 'curva do caminho' if kind in ('l','angulo') and branches==2 else None
        if text:return {'text':text,'source_id':record['id'],'source_revision':record.get('rev'),'basis':'map_feature_classification','physical_installation':data.get('inference_method',{}).get('physical_installation','unknown')}
    return None
