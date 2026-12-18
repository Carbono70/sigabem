"""Explicit review-only omissions from an immutable route distribution."""
import copy
from .config import ConfigurationError,digest
from .contract import validate_candidate

FORMAT='sigabem.distribution-subset/1'


def _composition(source,kept,limit):
    result=copy.deepcopy(source)
    if 'reasons' in result:result['reasons']=[r for r in result['reasons'] if r['route_id'] in kept]
    for row in [*result.get('coverage',{}).values(),*result.get('combinations',[])]:
        if 'distributed_ids' not in row:continue
        row['distributed_ids']=[r for r in row['distributed_ids'] if r in kept]
        if row['candidate_ids']:row['status']='represented' if row['distributed_ids'] else 'not_distributed'
    result['stopped_below_cap']=len(kept)<limit
    return result


def project(parent,excluded_route_ids,*,parent_key,actor,reason):
    """Remove named NON-recommended alternatives, retaining every pair and path.

    Search inventory remains in the report, marked as not distributed. No text,
    score, route, condition, map/configuration or approval is fabricated.
    """
    validate_candidate(parent)
    if (not isinstance(excluded_route_ids,list) or not excluded_route_ids
        or any(not isinstance(r,str) or not r for r in excluded_route_ids)
        or len(excluded_route_ids)!=len(set(excluded_route_ids))):
        raise ConfigurationError('Selecione alternativas únicas para manter em revisão')
    if any(not isinstance(v,str) or not v.strip() for v in (parent_key,actor,reason)):
        raise ConfigurationError('Fonte, responsável e motivo explícitos são obrigatórios')
    source={r['id']:r for p in parent['package']['pairs'] for r in p['routes']}
    omitted=set(excluded_route_ids)
    if not omitted<=source.keys():raise ConfigurationError('Alternativa alheia ao candidato')
    if any(source[r]['is_recommended'] for r in omitted):raise ConfigurationError('Esta projeção não pode retirar uma rota recomendada')
    # Copy only containers edited below. Search evidence can be hundreds of MB;
    # retaining its unchanged values avoids a second full in-memory graph.
    child={**parent,'package':{**parent['package'],'pairs':[
        {**p,'routes':list(p['routes'])} for p in parent['package']['pairs']]},
        'report':{**parent['report'],'pairs':[{**p} for p in parent['report']['pairs']]}}
    audit={p['pair_id']:p for p in child['report']['pairs']}
    rows=[];kept_all=set();recommended={};affected=[]
    for pair in child['package']['pairs']:
        before=pair['routes'];removed=[r for r in before if r['id'] in omitted]
        pair['routes']=[r for r in before if r['id'] not in omitted]
        kept={r['id'] for r in pair['routes']};kept_all.update(kept)
        recommended[pair['id']]=pair['recommended_route_id']
        if before and (not pair['routes'] or pair['routes'][0]['id']!=pair['recommended_route_id']):
            raise ConfigurationError('Seleção deixaria o par sem sua recomendação original')
        if not removed:continue
        composition=_composition(pair['composition'],kept,child['package']['configuration']['distribution']['max_routes_per_pair'])
        pair['composition']=composition
        report=audit[pair['id']];report['composition']=copy.deepcopy(composition);report['selected_count']=len(kept)
        report['candidate_inventory']=[dict(item) for item in report['candidate_inventory']]
        for item in report['candidate_inventory']:
            item['selected']=item['id'] in kept
            if item['id'] in omitted:item['selection_reason']='held_for_user_requested_review'
        affected.append({'pair_id':pair['id'],'before':len(before),'after':len(kept),'recommended_route_id':pair['recommended_route_id']})
        rows.extend({'pair_id':pair['id'],'route_id':r['id'],'route_sha256':digest(r),'original_rank':before.index(r)+1,
            'request':copy.deepcopy(pair['request']),'reason':reason} for r in removed)
    if len(rows)!=len(omitted):raise ConfigurationError('Cobertura de exclusões divergente')
    selection={'format':FORMAT,'parent_key':parent_key,'parent_candidate_sha256':digest(parent),
        'source_map':copy.deepcopy(parent['package']['map']),
        'configuration_sha256':parent['package']['configuration']['sha256'],
        'actor':actor,'reason':reason,'excluded_routes':rows,'affected_pairs':affected,
        'kept_route_ids':sorted(kept_all),'preserved_recommendations':recommended,
        'pair_coverage_preserved':True,'new_paths_calculated':False,'approval_granted':False}
    child['report']['distribution_selection']=selection
    child['package']['distribution_selection_sha256']=digest(selection)
    child['package']['report_sha256']=digest(child['report'])
    child['preparation_plan']=[r for r in child['preparation_plan'] if r['route_id'] in kept_all]
    validate_candidate(child)
    return child


def verify(child,parent,*,parent_key):
    selection=child.get('report',{}).get('distribution_selection',{})
    if selection.get('format')!=FORMAT or selection.get('parent_key')!=parent_key:
        raise ConfigurationError('Fonte da seleção divergente')
    expected=project(parent,[r['route_id'] for r in selection['excluded_routes']],
        parent_key=parent_key,actor=selection['actor'],reason=selection['reason'])
    if child!=expected:raise ConfigurationError('Seleção altera conteúdo além das alternativas declaradas')
    return True
