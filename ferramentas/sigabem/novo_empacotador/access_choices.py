"""Compare native access combinations already calculated for a locality journey."""
import copy
from itertools import islice, product
from .config import ConfigurationError, configure, digest
from .contract import validate_candidate
from .model import Request, graph_from_snapshot
from .scoring import PairRules, Scorer, score_key
from .search import recommendation_tiers
from .pipeline import _path_in_group

POLICIES=('offer_relevant_alternatives','best_ranked_access')
COMMENTS=(
    'accesses.choice_policy: valores válidos:',
    'offer_relevant_alternatives oferece as combinações de portas com trajetos calculados, com suas diferenças;',
    'best_ranked_access seleciona a combinação com melhor trajeto recomendado para esse par dirigido de localidades.',
    'A comparação usa preferência tátil/regras específicas, comprimento equivalente e desempate configurado.',
    'Combinações ausentes ou busca incompleta impedem escolha automática definitiva; não inventar portas ou percursos.',
    'Esta etapa aplica a política na bancada; integração operacional no aplicativo permanece necessária.')


def validate_settings(settings):
    if not isinstance(settings,dict):raise ConfigurationError('accesses: informe uma tabela')
    if 'choice_policy' in settings and settings['choice_policy'] not in POLICIES:
        raise ConfigurationError('accesses.choice_policy: offer_relevant_alternatives ou best_ranked_access')


def compare(snapshot,candidate):
    validate_candidate(candidate)
    package=candidate['package'];document=package['configuration']['effective']['configuration']
    if digest(snapshot)!=package['map']['source_snapshot_sha256']:
        raise ConfigurationError('Comparação de acessos exige o snapshot exato do candidato')
    settings=document.get('accesses',{});validate_settings(settings)
    policy=settings.get('choice_policy')
    config=configure(document,package['configuration']['effective']['resolved_adjustments'])
    graph=graph_from_snapshot(snapshot,config)
    if graph.sha256!=package['map']['sha256']:raise ConfigurationError('Grafo difere do candidato')
    from .workspace import resolve_selection
    selected=resolve_selection(snapshot,document)
    points={p['id']:p for p in snapshot['pois']};names={p['id']:p.get('name',p['id']) for p in snapshot.get('localities',[])}
    audits={a['pair_id']:a for a in candidate['report']['pairs']}
    if len(audits)!=len(package['pairs']) or set(audits)!={p['id'] for p in package['pairs']}:
        raise ConfigurationError('Relatório de busca não cobre os pares do candidato')
    groups={};unscoped=[]
    for pair in package['pairs']:
        request=pair['request'];key=(request.get('origin_locality_id'),request.get('destination_locality_id'))
        if not all(isinstance(v,str) and v for v in key) or key[0]==key[1]:
            unscoped.append(pair['id']);continue
        groups.setdefault(key,[]).append(pair)
    output=[]
    for (origin,destination),pairs in sorted(groups.items()):
        eligible={};issues=[]
        for locality in (origin,destination):
            record=next((p for p in snapshot.get('localities',[]) if p['id']==locality),None)
            if record is None or record.get('review_status')!='confirmed' or record.get('operational_status')!='active':
                issues.append({'code':'locality_context_not_verified','locality_id':locality})
        for role,locality in (('origin',origin),('destination',destination)):
            eligible[role]={}
            for point in points.values():
                served=set(point.get('served_locality_ids',[]))
                if point.get('locality_id'):served.add(point['locality_id'])
                if (locality not in served or selected is not None and locality not in selected
                    or point.get('active') is False or point.get(role) is False or point.get('access_availability')=='unavailable'):continue
                if 'access_services' in snapshot and not any(
                    s.get('from')==point['id'] and s.get('to')==locality and s.get('review_status')=='confirmed'
                    and s.get('mode') in ('direct','own_external_access','building_access')
                    and s.get('id') in point.get('access_service_ids',[]) for s in snapshot['access_services']):
                    issues.append({'code':'access_service_not_verified','role':role,'poi_id':point['id'],'locality_id':locality})
                    continue
                eligible[role][point['id']]=point
                if point.get('source_node_id') not in graph.nodes:
                    issues.append({'code':'access_native_link_missing','role':role,'poi_id':point['id']})
        rows=[];ranks={};seen=set()
        for pair in sorted(pairs,key=lambda p:p['id']):
            req=Request(**pair['request']);audit=audits[pair['id']]
            if req.key!=pair['id']:raise ConfigurationError('Identidade do par difere dos seus contextos nativos')
            combo=(req.origin_id,req.destination_id)
            if combo in seen:raise ConfigurationError('Combinação de acessos duplicada no mesmo contexto')
            seen.add(combo)
            native=all(req.__dict__[role+'_id'] in eligible[role] for role in ('origin','destination'))
            if not native:issues.append({'code':'calculated_access_not_eligible','pair_id':pair['id']})
            for role in ('origin','destination'):
                point=points.get(req.__dict__[role+'_id'])
                if point is None or point.get('source_node_id')!=req.__dict__[role+'_node']:
                    raise ConfigurationError('Contexto do trajeto difere do nó nativo da porta')
            route=pair['routes'][0] if pair['routes'] else None
            verified=bool(route and audit.get('recommendation_search_complete') is True and not audit.get('limits_reached'))
            if not verified:issues.append({'code':'access_route_comparison_incomplete','pair_id':pair['id'],
                'search_status':audit.get('status'),'limits_reached':copy.deepcopy(audit.get('limits_reached',[]))})
            tiers=[]
            if route:
                rules=PairRules(graph,config,req);scorer=Scorer(graph,config,req,rules)
                tiers=recommendation_tiers(graph,config,rules)
                # Recheck physical length, costs and preferred tier from the
                # frozen graph; a rehashed altered score is not authoritative.
                for distributed in pair['routes']:
                    expected=scorer.evaluate(distributed['segment_ids'])
                    if any(distributed.get(k)!=v for k,v in expected.items()):
                        raise ConfigurationError('Custo ou percurso distribuído difere das fontes congeladas')
                    group=next((i for i,(_,adj) in enumerate(tiers) if _path_in_group({**distributed,'_origin_node':req.origin_node},adj)),len(tiers))
                    if distributed.get('recommendation_group')!=group:raise ConfigurationError('Preferência do percurso difere das regras congeladas')
                ranks[pair['id']]=(*score_key(route),pair['id'])
            row={'pair_id':pair['id'],'origin_id':req.origin_id,'destination_id':req.destination_id,
                'origin_name':points[req.origin_id].get('name',req.origin_id),'destination_name':points[req.destination_id].get('name',req.destination_id),
                'route_ids':[r['id'] for r in pair['routes']],'recommended_route_id':route['id'] if route else None,
                'native_eligible':native,'search_verified':verified,'search_status':audit.get('status'),
                'limits_reached':copy.deepcopy(audit.get('limits_reached',[])),
                'recommendation_tiers':[name for name,_ in tiers],
                'recommendation_group':route['recommendation_group'] if route else None,
                'equivalent_m':route['score']['equivalent_m'] if route else None,
                'physical_m':route['distance_m'] if route else None,
                'penalties':copy.deepcopy(route['score']['components']) if route else None,
                'tie_breaker':route['score']['tie_breaker'] if route else document['recommendation']['tie_breaker'],
                'tie_value':route['score']['rank'][1] if route else None,
                'conditions':{key:value['status'] for key,value in route['features'].items()} if route else {},
                'source_route_sha256':digest(route) if route else None}
            rows.append(row)
        a,b=eligible['origin'],eligible['destination'];expected_count=len(a)*len(b)
        present={(r['origin_id'],r['destination_id']) for r in rows if r['native_eligible']}
        missing_count=expected_count-len(present)
        missing=[{'origin_id':x,'destination_id':y} for x,y in islice((v for v in product(sorted(a),sorted(b)) if v not in present),50)]
        if missing_count:issues.append({'code':'access_combinations_not_calculated','count':missing_count})
        options=sorted((r for r in rows if r['recommended_route_id'] and r['native_eligible']),key=lambda r:ranks[r['pair_id']])
        order={r['pair_id']:i+1 for i,r in enumerate(options)}
        for row in rows:row['rank']=order.get(row['pair_id'])
        complete=bool(options) and expected_count>0 and not issues
        best=options[0]['pair_id'] if options else None
        chosen=best if policy=='best_ranked_access' and complete else None
        offered=[r['pair_id'] for r in options] if policy=='offer_relevant_alternatives' else [chosen] if chosen else []
        value={'origin_locality_id':origin,'destination_locality_id':destination,
            'origin_name':names.get(origin,origin),'destination_name':names.get(destination,destination),
            'expected_access_combinations':expected_count,'calculated_access_combinations':len(present),
            'missing_combination_count':missing_count,'missing_combinations_sample':missing,
            'rows':sorted(rows,key=lambda r:(r['rank'] is None,r['rank'] or 0,r['pair_id'])),
            'comparison_complete':complete,'best_known_pair_id':best,'selected_pair_id':chosen,'offered_pair_ids':offered,
            'issues':issues,'status':'not_configured' if policy is None else 'selected' if chosen else
                'alternatives_offered' if policy=='offer_relevant_alternatives' and options else 'requires_calculation_or_review'}
        value['id']='access-choices-'+digest([origin,destination])[:24];output.append(value)
    return {'format':'sigabem.access-choice-plan/1','candidate_sha256':digest(candidate),'snapshot_sha256':digest(snapshot),
        'configuration_sha256':package['configuration']['sha256'],'policy':policy,'configured':policy is not None,
        'groups':output,'pairs_without_locality_context':unscoped,'operational':False,'approval_granted':False,
        'routes_removed':False,'new_paths_calculated':False,
        'ranking_meaning':'Comparação dos trajetos recomendados: preferência tátil e regras específicas, custo equivalente, desempate configurado; IDs somente para igualdade residual.',
        'limitations':['Comparação limitada aos caminhos e sentidos do grafo registrado e à busca realizada.',
            'Cobre os pares de localidades presentes no candidato; não substitui conferir a seleção de pares da configuração.',
            'Adequação física das portas é conferida separadamente; desconhecido não significa inadequado.',
            'A política é aplicada na bancada; o aplicativo operacional ainda exige integração própria.']}

def consumer_contract(plan):
    """Project only a complete frozen comparison; no route is removed or recalculated."""
    if (not plan['configured'] or not plan['groups'] or plan['pairs_without_locality_context']
            or any(not group['comparison_complete'] for group in plan['groups'])):
        return None
    return {'contract_version':'producer-access-choices-v1','schema_version':1,
        'candidate_sha256':plan['candidate_sha256'],'configuration_sha256':plan['configuration_sha256'],
        'policy':plan['policy'],'groups':[{
            'origin_locality_id':group['origin_locality_id'],'destination_locality_id':group['destination_locality_id'],
            'combinations':[{key:row[key] for key in ('pair_id','origin_id','destination_id','recommended_route_id','rank')}
                for row in group['rows']]} for group in plan['groups']]}
