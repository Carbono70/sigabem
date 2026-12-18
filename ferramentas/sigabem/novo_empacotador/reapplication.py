"""Compare frozen adjustment dependencies. Never retarget by labels/proximity."""
from __future__ import annotations
import copy
from .config import ConfigurationError,configure,digest
from .model import graph_from_snapshot
from .reviewing import review_options,normalize_change,edit_key

METHOD='sigabem.adjustment-reapplication/1'
COSMETIC={'rev','color','width','dashed','showNumber','visible','locked','style'}


def _configuration(candidate):
    effective=candidate['package']['configuration']['effective']
    return configure(effective['configuration'],effective['resolved_adjustments'])


def _routes(candidate):
    return {r['id']:(p,r) for p in candidate['package']['pairs'] for r in p['routes']}


def _edge_value(edge):
    return {'id':edge.id,'a':edge.a,'b':edge.b,'length_m':edge.length_m,'directions':list(edge.directions),
            'attributes':{k:copy.deepcopy(v) for k,v in edge.attributes.items() if k not in COSMETIC}}


def _context(snapshot,graph,route,section,request):
    steps=route['oriented_segments'];path=[s['segment_id'] for s in steps]
    positions=[path.index(e) for e in section['segment_ids']]
    ids=set(path[max(0,min(positions)-1):min(len(path),max(positions)+2)])
    nodes={n for eid in ids for n in (graph.edges[eid].a,graph.edges[eid].b)}
    # Include all graph edges at those nodes: a new branch changes context even
    # when the old oriented path itself survives unchanged.
    ids.update(e.id for e in graph.edges.values() if e.a in nodes or e.b in nodes)
    result={'segment:'+eid:_edge_value(graph.edges[eid]) for eid in sorted(ids)}
    for node in sorted(nodes):
        value=snapshot['nodes'].get(node)
        result['node:'+node]=copy.deepcopy(value.get('coordinate') if isinstance(value,dict) else value)
    points={p['id']:p for p in snapshot['pois']};places={p['id']:p for p in snapshot.get('localities',[])}
    native={r['id']:r for r in snapshot.get('editor_records',[]) if not r.get('deleted')}
    for role in ('origin','destination'):
        point=request[role+'_id'];locality=request.get(role+'_locality_id')
        for category,identifier,fallback in (('access',point,points.get(point)),('locality',locality,places.get(locality))):
            if not identifier:continue
            value=native[identifier]['data'] if identifier in native else fallback
            result[category+':'+identifier]={k:copy.deepcopy(v) for k,v in value.items() if k not in COSMETIC} if isinstance(value,dict) else copy.deepcopy(value)
    return result


def _differences(before,after):
    result=[]
    for key in sorted(set(before)|set(after)):
        a,b=before.get(key),after.get(key)
        if digest(a)==digest(b):continue
        fields=[]
        if isinstance(a,dict) and isinstance(b,dict):
            fields=[name for name in sorted(set(a)|set(b)) if digest(a.get(name))!=digest(b.get(name))]
            if 'attributes' in fields:
                aa,bb=a.get('attributes',{}),b.get('attributes',{})
                fields.remove('attributes');fields+=['attributes.'+name for name in sorted(set(aa)|set(bb)) if digest(aa.get(name))!=digest(bb.get(name))]
        result.append({'dependency':key,'source_sha256':digest(a),'destination_sha256':digest(b),'changed_fields':fields,
                       'missing_in_source':key not in before,'missing_in_destination':key not in after})
    return result


def analyze_reapplication(source_review,source_plan,source_candidate,source_snapshot,
                          destination_plan,destination_candidate,destination_snapshot,destination_review=None):
    for plan,candidate,snapshot in ((source_plan,source_candidate,source_snapshot),(destination_plan,destination_candidate,destination_snapshot)):
        if plan['candidate_sha256']!=digest(candidate) or plan['map'].get('source_snapshot_sha256')!=digest(snapshot):raise ConfigurationError('Prévia exige plano/candidato/snapshot integral correspondentes')
    if source_review['review']['base_plan_sha256']!=digest(source_plan):raise ConfigurationError('Revisão de origem não corresponde ao plano')
    if destination_review and destination_review['review']['base_plan_sha256']!=digest(destination_plan):raise ConfigurationError('Revisão de destino não corresponde ao plano')
    source_config,dest_config=_configuration(source_candidate),_configuration(destination_candidate)
    source_graph=graph_from_snapshot(source_snapshot,source_config);dest_graph=graph_from_snapshot(destination_snapshot,dest_config)
    if source_graph.sha256!=source_plan['map']['sha256'] or dest_graph.sha256!=destination_plan['map']['sha256']:raise ConfigurationError('Grafo congelado não confere')
    source_routes=_routes(source_candidate);dest_routes=_routes(destination_candidate)
    source_planned={r['route_id']:r for r in source_plan['routes']};dest_planned={r['route_id']:r for r in destination_plan['routes']}
    source_options={r['route_id']:r for r in review_options(source_plan)};dest_options={r['route_id']:r for r in review_options(destination_plan)}
    present={e['key']:e for e in destination_review['review']['edits']} if destination_review else {}
    rows=[]
    global_issue=None
    if source_plan['map']['id']!=destination_plan['map']['id']:global_issue='different_map_project'
    elif any(source_candidate['package'][k]!=destination_candidate['package'][k] for k in ('support_profile','purpose','target')):global_issue='different_candidate_profile_or_purpose'
    elif any(source_plan.get(k)!=destination_plan.get(k) for k in ('method_version','geometry_method','lexicon_version')):global_issue='different_action_method'
    for entry in source_review['review']['edits']:
        change=entry['change'];rid=change['route_id']
        normalize_change(source_plan,change)
        if change['kind'] in {'action_text','initial_orientation'}:description=change['text']
        elif change['kind']=='distance_checkpoint':description=change['reference_name']
        elif change['kind']=='checkpoint_instruction':description=change['reference_until']+'; '+change['reference_name']
        elif change['kind']=='text_choice':
            slot=next(s for s in source_options[rid]['text_slots'] if s['slot_token']==change['slot_token'])
            description=next(c['record']['text'] for c in slot['choices'] if c['token']==change['text_token'])
        else:
            section=next(s for s in source_options[rid]['sections'] if s['section_id']==change['section_id'])
            description=next(c['label'] for c in section['reference_choices'] if c['token']==change['reference_token'])
        row={'id':entry['key'],'kind':change['kind'],'source_edit':copy.deepcopy(entry),'status':'conflict',
             'source_description':description,
             'reason_code':None,'destination_change':None,'dependency_differences':[]}
        rows.append(row)
        if change['kind']=='distance_checkpoint':row['reason_code']='distance_checkpoint_requires_explicit_rebinding';continue
        if global_issue:row['reason_code']=global_issue;continue
        if rid not in source_routes or rid not in dest_routes:
            row['reason_code']='oriented_route_or_endpoint_context_changed';continue
        sp,sr=source_routes[rid];dp,dr=dest_routes[rid]
        if sp['request']!=dp['request'] or sr['oriented_segments']!=dr['oriented_segments']:
            row['reason_code']='oriented_route_or_endpoint_context_changed';continue
        proposed=copy.deepcopy(change)
        if change['kind']=='initial_orientation':
            if source_options[rid]['departure']!=dest_options[rid]['departure']:
                row['reason_code']='departure_context_changed';continue
            # A cut farther along the route does not invalidate departure. Native
            # first-edge context and all branches at its ends do invalidate it.
            first=sr['segment_ids'][0]
            scope={'segment_ids':[first]}
            before=_context(source_snapshot,source_graph,sr,scope,sp['request'])
            after=_context(destination_snapshot,dest_graph,dr,scope,dp['request'])
            source_effective=next(r for r in source_review['effective_plan']['routes'] if r['route_id']==rid)
            dest_effective=next(r for r in destination_review['effective_plan']['routes'] if r['route_id']==rid) if destination_review else dest_planned[rid]
            before['departure_texts']=[e for e in source_effective['native_texts']['inventory'] if e['role']=='origin']
            after['departure_texts']=[e for e in dest_effective['native_texts']['inventory'] if e['role']=='origin']
            differences=_differences(before,after)
            if differences:row['reason_code']='local_map_dependencies_changed';row['dependency_differences']=differences;continue
            row['dependency_sha256']=digest(before)
        elif change['kind']=='text_choice':
            src=next((s for s in source_options[rid]['text_slots'] if s['slot_token']==change['slot_token']),None)
            dst=next((s for s in dest_options[rid]['text_slots'] if s['slot_token']==change['slot_token']),None)
            sc=next((c for c in src['choices'] if c['token']==change['text_token']),None) if src else None
            dc=next((c for c in dst['choices'] if c['token']==change['text_token']),None) if dst else None
            if not sc or not dc or digest(sc['record'])!=digest(dc['record']):row['reason_code']='native_text_changed_or_no_longer_eligible';continue
        else:
            ss=next(s for s in source_planned[rid]['sections'] if s['section_id']==change['section_id'])
            if change['kind']=='action_text':
                matches=[s for s in dest_planned[rid]['sections'] if s['section_id']==ss['section_id']]
            else:
                # A checkpoint choice may survive a different start cut only
                # when its exact native end node and incident path are retained.
                last=ss['segment_ids'][-1]
                matches=[s for s in dest_planned[rid]['sections'] if s['end_node']==ss['end_node'] and s['segment_ids'][-1]==last]
            if len(matches)!=1:row['reason_code']='section_boundary_changed_or_missing';continue
            ds=matches[0];proposed['section_id']=ds['section_id']
            if change['kind']=='action_text':
                sa=next(a for a in ss['actions'] if a['id']==change['action_id'])
                da=next((a for a in ds['actions'] if a['id']==change['action_id']),None)
                if da is None or digest(sa)!=digest(da):row['reason_code']='action_structure_or_geometry_changed';continue
                if da['kind']=='traverse' and da['mode']=='metric_guidance' and dest_config.document.get('preparation',{}).get('allow_metric_guidance') is not True:
                    row['reason_code']='metric_guidance_disabled_in_destination';continue
                before=_context(source_snapshot,source_graph,sr,ss,sp['request'])
                after=_context(destination_snapshot,dest_graph,dr,ds,dp['request'])
            else:
                src=next(s for s in source_options[rid]['sections'] if s['section_id']==ss['section_id'])
                dst=next(s for s in dest_options[rid]['sections'] if s['section_id']==ds['section_id'])
                if not any(c['token']==change['reference_token'] for c in dst['reference_choices']):row['reason_code']='reference_changed_stale_or_no_longer_eligible';continue
                # Compare the boundary neighborhood, not a newly enlarged section.
                boundary_source=dict(ss,segment_ids=[ss['segment_ids'][-1]])
                boundary_dest=dict(ds,segment_ids=[ds['segment_ids'][-1]])
                before=_context(source_snapshot,source_graph,sr,boundary_source,sp['request'])
                after=_context(destination_snapshot,dest_graph,dr,boundary_dest,dp['request'])
            differences=_differences(before,after)
            if differences:row['reason_code']='local_map_dependencies_changed';row['dependency_differences']=differences;continue
            row['dependency_sha256']=digest(before)
        try:normalize_change(destination_plan,proposed)
        except ConfigurationError as exc:row['reason_code']='destination_scope_ineligible';row['detail']=str(exc);continue
        row['destination_change']=proposed;key=edit_key(proposed)
        if key in present:
            row['destination_existing_edit']=copy.deepcopy(present[key])
            if present[key]['change']==proposed:row.update(status='already_present',reason_code='identical_adjustment_already_present')
            else:row['reason_code']='destination_has_different_adjustment'
        else:row.update(status='compatible',reason_code='declared_dependencies_unchanged')
    by_target={}
    for row in rows:
        if row['status']=='compatible':by_target.setdefault(edit_key(row['destination_change']),[]).append(row)
    for group in by_target.values():
        if len(group)>1:
            for row in group:row.update(status='conflict',reason_code='multiple_source_adjustments_for_same_target')
    return {'format':METHOD,'method_version':'reapplication/1','source_review_key':source_review['key'],
            'source_review_sha256':source_review['sha256'],'source_plan_sha256':digest(source_plan),
            'source_candidate_sha256':digest(source_candidate),'source_map':copy.deepcopy(source_plan['map']),
            'destination_plan_sha256':digest(destination_plan),'destination_candidate_sha256':digest(destination_candidate),
            'destination_map':copy.deepcopy(destination_plan['map']),
            'expected_destination_revision':destination_review['revision'] if destination_review else 0,
            'expected_destination_review_sha256':destination_review['sha256'] if destination_review else None,
            'rows':rows,'counts':{status:sum(r['status']==status for r in rows) for status in ('compatible','already_present','conflict')},
            'application_performed':False,'approval_transferred':False,
            'limitations':['Checks frozen declared dependencies; free prose is not semantically validated',
                           'Only exact oriented routes/endpoint contexts; no retargeting by labels, geometry proximity or similar text',
                           'Inactive/removed source edits are not propagated as deletions',
                           'Application creates another unapproved manual revision; source and original candidate remain intact']}
