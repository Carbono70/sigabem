"""Explicit connectivity, including documented discontinuities for fallback routes."""
from compile_map import build_graph as original_graph

def build_graph(snapshot):
    originals={s['id']:s for s in snapshot['segments']}
    graph,coords,edges,issues=original_graph({**snapshot,'segments':[{**s,'escada':False} for s in snapshot['segments']]})
    for sid,e in edges.items():e['escada']=originals[sid].get('escada')
    return graph,coords,edges,issues

def tactile(s):return s.get('piso_tatil') is True and s.get('tatil_interrupcoes') is not True

def continuous(s):return tactile(s) and not barrier(s)

def barrier(s):
    return s.get('escada') is True or s.get('acessivel') is False

F_E_STEP_ID='2367af40-df64-496d-87a1-ff22b93f3ddf'

def preferred_step_ids(project):
    if not project.get('guidance_configuration',{}).get('prefer_f_e_single_step'):return ()
    # An explicit project choice, never a length/name heuristic or a mobility rule.
    return (F_E_STEP_ID,)

def route_options(graph,edges,start,end,limit,*,allow_metric=True,preferred_steps=()):
    """Use the least restrictive necessary tier, never fabricate a link."""
    from compile_map import alternatives
    qualified=set(preferred_steps)&{F_E_STEP_ID}
    tiers=[('continuous',continuous)]
    if qualified:
        # Preserve the physical barrier classification and warnings. Only this
        # explicitly selected step may bridge otherwise continuous tactile paths.
        tiers.append(('preferred_single_step',lambda s:continuous(s) or s.get('id') in qualified))
    tiers.extend([('discontinuous',lambda s:not barrier(s)),('barriers',lambda s:True)])
    for tier,predicate in tiers:
        filtered={n:[x for x in adjacent if predicate(edges[x[1]]) and (allow_metric or tactile(edges[x[1]]))] for n,adjacent in graph.items()}
        paths=alternatives(filtered,start,end,limit)
        if paths:return tier,paths
    return 'disconnected',[]

def feature_alternative(graph,edges,start,end,feature,*,allow_metric=True):
    """A real, loopless route through an explicit ramp/stair edge. No synthetic links."""
    from compile_map import shortest,alternatives
    eligible=lambda s:(allow_metric or tactile(s)) and (feature!='rampa' or s.get('escada') is not True)
    filtered={n:[x for x in adjacent if eligible(edges[x[1]])] for n,adjacent in graph.items()}
    found={}
    for u,adjacent in filtered.items():
        for v,sid,weight in adjacent:
            if edges[sid].get(feature) is not True or v==start:continue
            prefix_graph={n:[x for x in links if x[1]!=sid and x[0]!=v] for n,links in filtered.items() if n!=v}
            for prefix in alternatives(prefix_graph,start,u,3):
                suffix=shortest(filtered,v,end,{sid},set(prefix['nodes']))
                if not suffix:continue
                ids=prefix['edges']+[sid]+suffix['edges'];nodes=prefix['nodes']+suffix['nodes']
                if len(set(ids))!=len(ids) or len(set(nodes))!=len(nodes):continue
                found[tuple(ids)]={'edges':ids,'nodes':nodes,'cost':prefix['cost']+weight+suffix['cost'],'access_variant':'ramp' if feature=='rampa' else 'stairs'}
    return min(found.values(),key=lambda p:(p['cost'],p['edges'])) if found else None

def segment_warning(s):
    parts=[]
    if s.get('escada') is True:parts.append('Atenção: há um degrau.' if s.get('step_count')==1 else 'Atenção: este segmento contém escada.')
    if s.get('acessivel') is False:parts.append('Este segmento está cadastrado como não acessível.')
    if s.get('piso_tatil') is False:
        length=s.get('length_m')
        extent=(' por aproximadamente '+str(max(1,round(length)))+' metros, estimados pela geometria do mapa') if length is not None and length>0 else ''
        parts.append('Você vai passar por um caminho sem piso tátil'+extent+'.')
    elif s.get('piso_tatil') is not True:parts.append('A presença de piso tátil neste segmento não foi informada.')
    elif s.get('tatil_interrupcoes') is True:parts.append('Há uma interrupção do piso tátil neste segmento; sua extensão não foi informada.')
    return ' '.join(parts)

def conditions(segments):
    out=[]
    if any(s.get('escada') is True for s in segments):out.append({'code':'stairs','status':'present'})
    if any(s.get('rampa') is True for s in segments):out.append({'code':'ramp','status':'present'})
    if any(s.get('acessivel') is False for s in segments):out.append({'code':'physical_accessibility','status':'registered_not_accessible'})
    if any(s.get('piso_tatil') is not True or s.get('tatil_interrupcoes') is True for s in segments):out.append({'code':'tactile_paving','status':'partial'})
    return out

def warning(segments):
    parts=[]
    if any(s.get('escada') is True for s in segments):parts.append('Trajeto com um degrau.' if all(s.get('step_count')==1 for s in segments if s.get('escada') is True) else 'Trajeto com escada.')
    if any(s.get('acessivel') is False for s in segments):parts.append('Trajeto com segmento cadastrado como não acessível.')
    if any(s.get('piso_tatil') is not True or s.get('tatil_interrupcoes') is True for s in segments):parts.append('Trajeto com interrupção ou continuidade de piso tátil não confirmada.')
    return ' '.join(parts)
