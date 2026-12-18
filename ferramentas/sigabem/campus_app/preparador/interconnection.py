"""Read-only all-pairs feasibility using exactly the packager's explicit graph."""
import localities
import source_context
import locality_selection
from route_network import preferred_step_ids,build_graph,route_options,warning

def destinations(project):
    snapshot=project['source']['snapshot']; selected=set(project.get('selected_poi_ids',[]))
    if 'selected_locality_ids' in project:selected=set(locality_selection.access_pois(project))
    if project.get('locality_configuration') is None:
        return [{'id':p['id'],'name':p['name'],'accesses':[p]} for p in snapshot['pois'] if p['id'] in selected and source_context.destination_state(project,p['id'])=='included'],source_context.issues(project)
    config=localities.validate(project,project['locality_configuration'])
    pois={p['id']:p for p in snapshot['pois']}; result=[]
    for place in config['localities']:
        if 'selected_locality_ids' in project and place['id'] not in locality_selection.effective(project):continue
        if ('selected_locality_ids' not in project and place['destination_selection']!='included') or place['operational_status']=='inactive' or localities.unit_children(config,place['id']):continue
        parents=[g['locality_id'] for g in config.get('unit_groups',[]) if place['id'] in g['unit_ids']]
        if parents and not any(p['id'] in parents and ('selected_locality_ids' in project or p['destination_selection']=='included') and p['operational_status']!='inactive' for p in config['localities']):continue
        accesses=[pois[a['poi_id']] for a in localities.eligible(project,config,place['id']) if a['poi_id'] in selected]
        result.append({'id':place['id'],'name':place['name'],'parent_ids':parents,'accesses':accesses})
    return result,localities.report(project,config)['issues']+source_context.issues(project)

def check(project,progress=None):
    if not project.get('source'):raise ValueError('Importe uma fonte primeiro.')
    endpoints,issues=destinations(project)
    if len(endpoints)<2:raise ValueError('Selecione pelo menos dois destinos; confira também a curadoria das localidades e unidades.')
    graph,_,edges,graph_issues=build_graph(project['source']['snapshot'])
    pairs=[]; total=len(endpoints)*(len(endpoints)-1);cache={}
    def nodes(endpoint):
        return [(a,'node:'+str(a['source_node_id'])) for a in endpoint['accesses'] if a.get('source_node_id') and 'node:'+str(a['source_node_id']) in graph]
    for origin in endpoints:
        for destination in endpoints:
            if origin['id']==destination['id']:continue
            row={'origin':origin['id'],'destination':destination['id'],'origin_name':origin['name'],'destination_name':destination['name'],'status':'disconnected','reason':'Não há caminho entre os nós explícitos dos acessos.'}
            starts,ends=nodes(origin),nodes(destination)
            if not starts or not ends:
                row.update(status='access_pending',reason='Origem ou destino sem acesso selecionado, habilitado e conectado ao grafo explícito.')
            else:
                found=[]; shared=None
                for a,start in starts:
                    for b,end in ends:
                        if start==end:
                            shared=(a.get('source_id',a['id']),b.get('source_id',b['id']),start);continue
                        key=(start,end)
                        if key not in cache:
                            import guidance_transitions
                            cache[key]=route_options(graph,edges,start,end,1,allow_metric=guidance_transitions.settings(project)['allow_metric_guidance'],preferred_steps=preferred_step_ids(project))
                        tier,paths=cache[key]
                        if paths:
                            path=paths[0]
                            found.append({'origin_access_id':a.get('source_id',a['id']),'destination_access_id':b.get('source_id',b['id']),'connectivity_tier':tier,'distance_m':round(path['cost'],1),'segment_ids':path['edges'],'warning':warning([edges[s] for s in path['edges']])})
                if shared:row.update(status='shared_arrival',reason='Acesso compartilhado: interconexão atendida. Textos internos de chegada e saída podem ser preenchidos depois.',origin_access_id=shared[0],destination_access_id=shared[1],shared_node_id=shared[2],internal_texts_pending=True)
                elif found:
                    rank={'continuous':0,'preferred_single_step':1,'discontinuous':2,'barriers':3}
                    best=min(found,key=lambda r:(rank[r['connectivity_tier']],r['distance_m'],r['origin_access_id'],r['destination_access_id']))
                    row.update(status='connected',reason='Trajeto calculável no cadastro atual.',**best)
            pairs.append(row)
            if progress:progress(len(pairs),total,'Verificando '+origin['name']+' → '+destination['name'])
    connected=sum(r['status']=='connected' for r in pairs);shared=sum(r['status']=='shared_arrival' for r in pairs)
    return {'selected_locality_ids':locality_selection.selected(project) if project.get('locality_configuration') else None,'effective_locality_ids':locality_selection.effective(project) if 'selected_locality_ids' in project else None,'project_revision':project['revision'],'source_revision':project['source']['snapshot'].get('revision'),'source_sha256':project['source'].get('sha256'),'selected_poi_ids':list(project.get('selected_poi_ids',[])), 'destination_count':len(endpoints),'pair_count':total,'connected':connected,'shared_access':shared,'interconnection_satisfied':connected+shared,'unavailable':total-connected-shared,'all_pairs_have_route':connected+shared==total,'pairs':pairs,'issues':issues,'graph_issues':graph_issues,'limitations':['Diagnóstico da fonte importada e seleção atual; não consulta a revisão ao vivo do Editor.','Ida e volta examinadas separadamente segundo os sentidos modelados pelo grafo atual; sentidos físicos não certificados.','Calculável não significa acessível, aprovado ou validado em campo. Escadas e descontinuidades são informadas.','Localidades com vários acessos: basta um par de acessos permitir trajeto. Unidades são verificadas individualmente; nenhuma é escolhida por proximidade.']}


def shared_access(origin,destination,project,graph=None):
    # Explicit node identity, never coordinate proximity. Access eligibility was
    # checked by destinations(); require the node to belong to the route graph.
    if graph is None:graph,_,_,_=build_graph(project['source']['snapshot'])
    starts={a.get('source_node_id') for a in origin['accesses'] if a.get('source_node_id') and 'node:'+str(a['source_node_id']) in graph}
    return bool(starts & {a.get('source_node_id') for a in destination['accesses']})
