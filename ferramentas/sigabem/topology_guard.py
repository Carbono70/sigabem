"""Atomic propagation of explicit references, never a proximity join."""
import copy, math

def metres(a,b):
    return math.hypot((a[0]-b[0])*111320*math.cos(math.radians((a[1]+b[1])/2)),(a[1]-b[1])*111320)

def expand(changes,current,fail):
    plan={c['id']:copy.deepcopy(c) for c in changes};moves={}
    def propose(n,p):
        if n in moves and metres(moves[n],p)>1e-6:raise fail('Extremos propõem posições diferentes para o mesmo nó.')
        moves.setdefault(n,copy.deepcopy(p))
    for c in changes:
        if c.get('deleted'):continue
        old=current.get(c['id']);d=c.get('data',(old or {}).get('data',{}));kind=c.get('kind',(old or {}).get('kind'))
        if kind=='node' and (not old or d.get('coordinate')!=old['data'].get('coordinate')):propose(c['id'],d['coordinate'])
        if d.get('type')=='route':
            for key,ix in [('nodeA',0),('nodeB',-1)]:
                n=d.get(key)
                if not n:continue
                p=d['geometry']['coordinates'][ix]
                if old and old['data'].get(key)==n and p!=old['data']['geometry']['coordinates'][ix]:propose(n,p)
    def update(id):
        if id not in plan:
            e=current[id];plan[id]={'id':id,'kind':e['kind'],'layer_id':e['layer_id'],'expected_rev':e['rev'],'data':copy.deepcopy(e['data']),'deleted':False}
        return plan[id]
    merged={**current,**plan}
    for n,p in moves.items():
        node=merged.get(n)
        if not node or node.get('deleted') or node.get('kind')!='node':raise fail('Nó compartilhado inexistente.')
        update(n)['data']['coordinate']=p
        for id,e in merged.items():
            if e.get('deleted'):continue
            d=e['data']
            if d.get('type')=='route':
                for key,ix in [('nodeA',0),('nodeB',-1)]:
                    if d.get(key)==n:
                        if d.get('curve') and id not in plan and metres(d['geometry']['coordinates'][ix],p)>1e-6:
                            raise fail('Movimento de nó com curva exige a geometria recalculada pelo editor.')
                        update(id)['data']['geometry']['coordinates'][ix]=copy.deepcopy(p)
            if d.get('junction_node_id')==n:update(id)['data']['geometry']['coordinates']=copy.deepcopy(p)
    # Canonicalize tiny floating-point discrepancies only on already explicit nodes.
    merged={**current,**plan}
    for c in list(plan.values()):
        if c.get('deleted') or c['data'].get('type')!='route':continue
        for key,ix in [('nodeA',0),('nodeB',-1)]:
            n=c['data'].get(key);node=merged.get(n)
            if node and not node.get('deleted'):
                p=c['data']['geometry']['coordinates'][ix];q=node['data']['coordinate']
                if metres(p,q)<=1e-6:c['data']['geometry']['coordinates'][ix]=copy.deepcopy(q)
    return list(plan.values())
