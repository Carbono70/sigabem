"""Package-local selection, separate from map curation and concrete access points."""
import copy
from route_presentation_rules import route_title

def require(ok,message):
    if not ok:raise ValueError(message)
def offered(l):return l.get('destination_selection')=='included' and l.get('operational_status')!='inactive'
def roots(p):
    c=p.get('locality_configuration') or {};children={id for g in c.get('unit_groups',[]) for id in g['unit_ids']}
    return [l for l in c.get('localities',[]) if l['id'] not in children]
def selected(p):
    if 'selected_locality_ids' in p:return list(p['selected_locality_ids'])
    c=p.get('locality_configuration') or {};included={l['id'] for l in c.get('localities',[]) if offered(l)};covered={id for g in c.get('unit_groups',[]) if g['locality_id'] in included for id in g['unit_ids']}
    return [l['id'] for l in c.get('localities',[]) if l['id'] in included and l['id'] not in covered]

def effective(p,ids=None):
    import localities
    c=p.get('locality_configuration') or {};chosen=set(selected(p) if ids is None else ids);result=[]
    for l in c.get('localities',[]):
        if l['id'] not in chosen:continue
        children=localities.unit_children(c,l['id']);result.extend(x['id'] for x in (children or [l]))
    return result
def access_pois(p,ids=None):
    import localities
    c=p.get('locality_configuration') or {};context={**p,'selected_locality_ids':ids} if ids is not None else p
    return list(dict.fromkeys(a['poi_id'] for id in effective(p,ids) for a in localities.eligible(context,c,id,require_node=False)))
def validate(p,ids):
    require(p.get('locality_configuration') is not None,'Prepare o cadastro de localidades antes de selecionar.')
    allowed={l['id'] for l in p['locality_configuration']['localities']}
    require(isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(ids)==len(set(ids)) and set(ids)<=allowed,'Selecione localidades disponÃ­veis na lista compartilhada do mapa.')
    available=set(access_pois(p,ids));used={r[k] for r in p['routes'] for k in ('origin','destination')}
    require(used<=available,'Uma localidade usada por trajetos existentes nÃ£o pode ser desmarcada. Preserve os trajetos ou remova-os explicitamente antes de alterar esta seleÃ§Ã£o.')
    active=set(effective(p,ids))|set(ids)
    require(all(r.get(k) in active for r in p['routes'] for k in ('origin_locality_id','destination_locality_id','origin_parent_locality_id','destination_parent_locality_id') if r.get(k)),'Uma localidade explicitamente usada no trajeto precisa permanecer selecionada.')
    return list(ids)
def summary(p):
    import localities
    c=p.get('locality_configuration') or {};chosen=set(selected(p));used={r[k] for r in p['routes'] for k in ('origin','destination')};rows=[]
    for l in roots(p):
        children=localities.unit_children(c,l['id']);places=children or [l];details=[]
        for place in places:
            aids={s['access_id'] for s in c['access_services'] if s['locality_id']==place['id'] and s['review_status']=='confirmed'}
            accesses=[copy.deepcopy(a) for a in c['accesses'] if a['id'] in aids]
            details.append({'id':place['id'],'name':place['name'],'accesses':accesses})
        own={a['poi_id'] for x in details for a in x['accesses']}
        rows.append({'id':l['id'],'name':l['name'],'selected':l['id'] in chosen,'units':details if children else [],'accesses':details[0]['accesses'] if not children else [],'used_by_routes':bool(used&own)})
    return {'contract_version':'package-locality-selection-v1','selected_locality_ids':list(chosen),'effective_locality_ids':effective(p),'localities':rows,'access_poi_ids':access_pois(p),'explicit':'selected_locality_ids' in p}

def add_routes(p,progress=None,library=None):
    import core,interconnection
    endpoints,_=interconnection.destinations(p);require(len(endpoints)>=2,'Selecione pelo menos duas localidades/unidades finais.')
    graph,_,_,_=interconnection.build_graph(p['source']['snapshot'])
    limit=core.alternative_limit(p);report={'pairs':len(endpoints)*(len(endpoints)-1),'limit':limit,'added':0,'existing':0,'unavailable':0,'shared_access':0,'details':[]};done=0
    for origin in endpoints:
        for destination in endpoints:
            if origin['id']==destination['id']:continue
            shared=interconnection.shared_access(origin,destination,p,graph)
            if shared:
                report['shared_access']+=1;report['details'].append({'origin':origin['name'],'destination':destination['name'],'status':'shared_arrival','existing':0,'added':0,'reason':'Mesmo acesso; textos internos pendentes, sem criar trajeto artificial.'});done+=1
                if progress:progress(done,report['pairs'],origin['name']+' → '+destination['name'])
                continue
            oa={a['id'] for a in origin['accesses']};da={a['id'] for a in destination['accesses']}
            existing=[r for r in p['routes'] if r['origin'] in oa and r['destination'] in da and r.get('origin_locality_id',origin['id'])==origin['id'] and r.get('destination_locality_id',destination['id'])==destination['id']]
            row={'origin':origin['name'],'destination':destination['name'],'existing':len(existing),'added':0,'reason':''};choices=[]
            for a in origin['accesses']:
                for b in destination['accesses']:
                    if a['id']==b['id']:continue
                    try:choices.extend({**c,'origin':a['id'],'destination':b['id']} for c in core.candidates(p,a['id'],b['id']))
                    except ValueError as e:row['reason']=str(e)
            choices.sort(key=lambda c:c['distance_m'])
            variants=[]
            for kind in ('ramp','stairs'):
                choice=next((c for c in choices if c.get('access_variant')==kind),None)
                if choice:variants.append(choice)
            choices=variants+[c for c in choices if c not in variants];pair_limit=max(limit,len(variants));seen={(r['origin'],r['destination'],tuple(r['segment_ids'])) for r in existing}
            existing_kinds={r.get('access_variant') for r in existing}
            for c in choices:
                kind=c.get('access_variant');key=(c['origin'],c['destination'],tuple(c['segment_ids']))
                if key in seen:continue
                if len(existing)+row['added']>=pair_limit and not (kind in ('ramp','stairs') and kind not in existing_kinds):continue
                r=core.add_route(p,c['origin'],c['destination'],c['segment_ids'],route_title(origin['name'],destination['name'],{'ramp':'via rampa','stairs':'via escada'}.get(kind,'alternativa '+str(row['added']+1))),_library=library)
                for end,item in (('origin',origin),('destination',destination)):
                    r[end+'_locality_id']=item['id']
                    if item.get('parent_ids'):r[end+'_parent_locality_id']=item['parent_ids'][0]
                seen.add(key);existing_kinds.add(kind);row['added']+=1
            report['added']+=row['added'];report['existing']+=len(existing)
            if not choices and not existing:report['unavailable']+=1;row['reason']=row['reason'] or 'Sem trajeto entre os acessos habilitados das localidades selecionadas.'
            report['details'].append(row);done+=1
            if progress:progress(done,report['pairs'],origin['name']+' â†’ '+destination['name'])
    return report


def apply(project,ids):
    """Keep deselected routes recoverable, separate from this package's active routes."""
    from core import now
    candidate=copy.deepcopy(project);candidate['routes']=[];validate(candidate,ids)
    active=set(effective(project,ids))|set(ids);available=set(access_pois(project,ids))
    def retained(r):return all(r[k] in available for k in ('origin','destination')) and all(r.get(k) in active for k in ('origin_locality_id','destination_locality_id','origin_parent_locality_id','destination_parent_locality_id') if r.get(k))
    archive=project.setdefault('selection_route_archive',[])
    kept=[]
    for r in project['routes']:
        if retained(r):kept.append(r)
        else:
            texts=project.get('navigation_texts',{});bindings=[b for b in texts.get('bindings',[]) if b['route_id']==r['id']]
            if 'bindings' in texts:texts['bindings']=[b for b in texts['bindings'] if b['route_id']!=r['id']]
            events=[e for e in project.get('guidance_events',[]) if e['route_id']==r['id']]
            if 'guidance_events' in project:project['guidance_events']=[e for e in project['guidance_events'] if e['route_id']!=r['id']]
            archive.append({'route':r,'navigation_bindings':bindings,'guidance_events':events,'archived_at':now(),'reason':'locality_deselected'})
    for row in list(archive):
        if retained(row['route']) and not any(r['id']==row['route']['id'] for r in kept):
            kept.append(row['route']);archive.remove(row)
            if row.get('navigation_bindings'):project['navigation_texts']['bindings'].extend(row['navigation_bindings'])
            if row.get('guidance_events'):project.setdefault('guidance_events',[]).extend(row['guidance_events'])
    project['routes']=kept;project['selected_locality_ids']=list(ids)
    return project
