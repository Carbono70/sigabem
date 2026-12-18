"""Source-bound segment provenance and inert guidance transition drafts."""
import copy
from .config import canonical, digest, ConfigurationError


def project_guidance(snapshot, fields, plan, *, method_version='guidance-projection/1'):
    if method_version not in ('guidance-projection/1','guidance-projection/2'):raise ConfigurationError('Método de projeção de transições não suportado')
    snapshot_sha256 = digest(snapshot)
    segments = {s['id']:s for s in fields['segments']}
    native = {r['id']:r for r in snapshot.get('editor_records',[]) if not r.get('deleted') and r.get('kind')=='feature'}
    native_transitions = [copy.deepcopy(r) for r in snapshot.get('editor_records',[]) if not r.get('deleted') and r.get('kind')=='source' and r.get('data',{}).get('type')=='orientation_transition']
    revisions = {}; provenance = {}; issues = []; entries = []
    def issue(code, **context): issues.append({'code':code, **context})
    for sid, segment in segments.items():
        row = native.get(sid)
        if not row or type(row.get('rev')) is not int or row['rev']<1:
            issue('segment_native_revision_missing',segment_id=sid);continue
        # The Editor projection adds the outer native ID and revision only.
        data = {k:v for k,v in row['data'].items() if k not in ('id','rev')}
        projected = {k:v for k,v in segment.items() if k not in ('id','rev')}
        if data != projected or ('rev' in segment and segment['rev']!=row['rev']):
            issue('segment_native_record_mismatch',segment_id=sid);continue
        revisions[sid] = row['rev']
        provenance[sid] = {'revision':row['rev'],'sha256':digest(segment),
            'canonical_json':canonical(segment),'native_record_sha256':digest(row)}
    instructions = {i['id']:i for i in fields['instructions']}
    actions = {r['route_id']:{a['id']:a for section in r['sections'] for a in section['actions']} for r in plan['routes']}
    for route in fields['routes']:
        previous = None
        for index, step in enumerate(route['oriented_path']):
            sid = step['segment_id'];segment = segments[sid]
            method = 'tactile_follow' if segment.get('piso_tatil') is True else 'metric_guidance' if segment.get('piso_tatil') is False else None
            context = {'route_id':route['id'],'segment_id':sid,'path_offset':index}
            if method is None:
                issue('guidance_tactile_state_unknown',**context)
            if method=='metric_guidance' and previous is None:
                issue('initial_metric_orientation_requires_review' if index==0 else 'metric_orientation_after_unknown_requires_review',**context)
            events=[]
            if previous and method and previous!=method:
                events.append('leave_tactile' if method=='metric_guidance' else 'resume_tactile')
            vehicle = segment.get('vehicle_crossing') is True or segment.get('vehicle_shared_circulation') is True
            if vehicle:
                if method=='metric_guidance':events.append('before_vehicle_zone')
                else:issue('vehicle_zone_tactile_state_inconsistent',**context)
            for kind in events:
                matches = [instructions[i] for i in route['instruction_ids'] if instructions[i].get('segment_id')==sid and instructions[i].get('source_stage')=='section_movement']
                # A turn/warning elsewhere in a segment is not an arrival at its
                # oriented start. Only the first movement anchored to this segment.
                matches = [i for i in matches if any(actions[route['id']][aid]['kind']=='traverse' and actions[route['id']][aid]['start_offset']==index for aid in i['source_action_ids'])]
                if method_version=='guidance-projection/2':
                    from .instruction_anchors import matches_start
                    matches=[i for i in matches if matches_start(i,step,index,actions[route['id']])]
                instruction = matches[0] if len(matches)==1 else None
                eid='guidance-draft-'+digest([route['id'],index,sid,kind])[:24]
                anchor={'segment_id':sid,'direction':step['direction'],'fraction':0 if step['direction']=='forward' else 1,
                    'segment_revision':revisions.get(sid),'segment_sha256':provenance.get(sid,{}).get('sha256')}
                candidates=[r['id'] for r in native_transitions if r['data'].get('anchors',{}).get('to',{}).get('segment_id')==sid]
                entry={'id':eid,'route_id':route['id'],'section_id':instruction['section_id'] if instruction else None,
                    'instruction_id':instruction['id'] if instruction else None,'at_instruction_id':instruction['id'] if instruction else None,
                    'event_type':kind,'anchor':anchor,'from_method':previous or method,'to_method':method,
                    'distance':None,'reference_kind':None,'landmark':None,'surface':copy.deepcopy(segment.get('piso')),
                    'vehicle_risk':'present' if vehicle else 'absent' if segment.get('vehicle_crossing') is False and segment.get('vehicle_shared_circulation') is False else 'unknown',
                    'evidence_refs':[],'review_status':'draft','fact_check_status':'unverified','reviewed_by':None,'reviewed_at':None,
                    'manual_confirmation_required':True,'connection_review_status':'pending','physical_passage_confirmed':False,
                    'source_refs':{'snapshot_sha256':snapshot_sha256,'native_record_sha256':digest(native[sid]) if sid in native else None,'path_offset':index},
                    'native_transition_candidate_ids':candidates}
                entries.append(entry)
                issue('guidance_transition_physical_review_required',**context,event_id=eid)
                if instruction is None:issue('guidance_transition_instruction_anchor_unresolved',**context,event_id=eid)
                if candidates:issue('native_transition_binding_requires_review',**context,event_id=eid,native_ids=candidates)
            previous = method
    return {'method_version':method_version,'segment_revisions':revisions,'segment_provenance':provenance,'native_transition_sources':native_transitions,
        'contract':{'contract_version':'guidance-transitions-v1','schema_version':1,'source_revision':snapshot['revision'],
            'source_sha256':snapshot_sha256,'entries':entries},
        'issues':issues,'status':'blocked' if issues else 'ready',
        'operational':False,'approval_granted':False,
        'meaning':'Procedência técnica e eventos em rascunho; distância com incerteza, marcos, evidências e confirmação física exigem revisão explícita.'}
