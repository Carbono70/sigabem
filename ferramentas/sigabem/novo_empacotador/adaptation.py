"""Lossless entity/text adaptation draft; deliberately not an operational ZIP."""
import copy
from collections import Counter
from .config import ConfigurationError, digest
from .contract import validate_candidate
from .narrative import compose_narrative
from .operational_metadata import contract_plan
from .scripting import text_hash

FORMAT = 'sigabem.operational-adaptation/1'


def adapt(candidate, plan, narrative, snapshot, *, method_version='adaptation/4'):
    if method_version not in ('adaptation/1', 'adaptation/2', 'adaptation/3', 'adaptation/4', 'adaptation/5', 'adaptation/6', 'adaptation/7','adaptation/8','adaptation/9'):
        raise ConfigurationError('Método de adaptação não suportado')
    if method_version!='adaptation/9' and (narrative.get('method_version')=='narrative/8') != (method_version=='adaptation/8'):
        raise ConfigurationError('Narrativa /8 exige adaptation/8, preservando os métodos anteriores')
    if method_version!='adaptation/9' and (narrative.get('method_version')=='narrative/7') != (method_version=='adaptation/7'):
        raise ConfigurationError('Narrativa /7 exige adaptation/7, preservando os métodos anteriores')
    if method_version=='adaptation/9' and narrative.get('method_version') not in ('narrative/7','narrative/8'):
        raise ConfigurationError('Adaptação /9 exige narrativa por referências /7 ou /8')
    validate_candidate(candidate)
    if digest(snapshot) != candidate['package']['map']['source_snapshot_sha256']:
        raise ConfigurationError('Adaptação exige o snapshot integral do candidato')
    if narrative != compose_narrative(candidate, plan, method_version=narrative.get('method_version'),departure_handoffs=narrative.get('departure_handoffs')):
        raise ConfigurationError('Adaptação exige a narrativa exata do plano efetivo')
    if narrative.get('departure_handoffs') and method_version!='adaptation/5':raise ConfigurationError('Passagem da preparação exige adaptation/5')
    metadata = contract_plan(candidate)
    source_routes = {r['id']: (pair, r) for pair in candidate['package']['pairs'] for r in pair['routes']}
    planned = {r['route_id']: r for r in plan['routes']}
    pois = {p['id']: p for p in snapshot['pois']}
    localities = {p['id']: p for p in snapshot.get('localities', [])}
    routes = []; sections = []; instructions = []; instruction_values = {}; texts = []; bindings = []; lineage = []; blockers = []

    unspoken_departures = []

    def block(code, **target):
        blockers.append({'code': code, **target})

    # Missing values remain missing: none is never replaced by invented speech.
    for point in pois.values():
        if not isinstance(point.get('name'), str) or not point['name'].strip():
            block('poi_name_missing', poi_id=point['id'])
    for pair in candidate['package']['pairs']:
        if not pair['routes']: block('pair_without_distributed_route', pair_id=pair['id'])

    for story in narrative['routes']:
        rid = story['route_id']; pair, route = source_routes[rid]; effective = planned[rid]
        section_ids = {}; local_sections = {}
        for index, section in enumerate(effective['sections']):
            sid = 'adapted-section-'+digest([rid, section['section_id']])[:24]
            section_ids[section['section_id']] = sid
            value = {'id': sid, 'title': f'Trecho {index+1}', 'instruction_ids': [],
                'segment_ids': copy.deepcopy(section['segment_ids']),
                'source_route_id': rid, 'source_section_id': section['section_id'],
                'source_checkpoint': copy.deepcopy(section['checkpoint'])}
            local_sections[section['section_id']] = value; sections.append(value)
        phase_events = {}; route_instructions = []; checkpoints = Counter()
        actions = {a['id']: a for s in effective['sections'] for a in s['actions']}
        from .departure_prose import unspoken_orientation_events
        unspoken = unspoken_orientation_events(story,effective) if method_version=='adaptation/9' else {}
        for event in story['events']:
            eid = event['id']; sid = event['section_id']; stage = event['stage']; text = event['text']
            target = {'route_id': rid, 'source_event_id': eid, 'source_section_id': sid}
            if eid in unspoken:
                pending_id='departure-pending-'+digest([rid,eid])[:24]
                unspoken_departures.append({**target,'id':pending_id,'event':copy.deepcopy(event),
                    **unspoken[eid],'approval_granted':False})
                block('departure_orientation_requires_review',**target,**unspoken[eid])
                lineage.append({**target,'destination_kind':'unspoken_departure_pending','destination_id':pending_id})
                continue
            if not isinstance(text, str) or not text.strip(): block('event_text_unresolved', **target)
            if stage in ('section_movement', 'await_checkpoint_confirmation'):
                if sid not in section_ids: raise ConfigurationError('Evento sem trecho nativo correspondente')
                segment_ids = []
                for aid in event['action_ids']:
                    action = actions[aid]
                    segment_ids.extend(action.get('segment_ids') or [action[key] for key in ('incoming_segment_id', 'outgoing_segment_id') if key in action])
                confirmable = event['kind'] in ('checkpoint_reference', 'checkpoint_pending')
                if confirmable:
                    segment_ids = local_sections[sid]['segment_ids'][-1:]
                    checkpoints[sid] += 1
                    if event['kind'] == 'checkpoint_pending': block('checkpoint_reference_unresolved', **target)
                # Warning anchors and action IDs are retained even when no single
                # segment can honestly be named as the complete instruction.
                if event['kind'] == 'warning':
                    warning = event['evidence'].get('clip', {}).get('event', {})
                    if warning.get('segment_id'): segment_ids.append(warning['segment_id'])
                segment_ids = list(dict.fromkeys(segment_ids))
                if any(segment not in route['segment_ids'] for segment in segment_ids):
                    raise ConfigurationError('Instrução referencia segmento alheio ao trajeto')
                iid = 'adapted-instruction-'+digest([rid, eid])[:24]
                instruction = {'id': iid, 'text': text, 'confirmable': confirmable,
                    'section_id': section_ids[sid], 'source_event_id': eid,
                    'source_event_kind': event['kind'], 'source_stage': stage,
                    'source_action_ids': copy.deepcopy(event['action_ids']), 'segment_ids': segment_ids}
                if len(segment_ids) == 1: instruction['segment_id'] = segment_ids[0]
                if method_version in ('adaptation/4','adaptation/5','adaptation/6','adaptation/7','adaptation/8','adaptation/9'):
                    from .instruction_anchors import movement_start
                    anchor=movement_start(route,event,actions)
                    if anchor is not None:
                        instruction['start_anchor']=anchor
                        # segment_id locates the start; segment_ids still retains
                        # every segment covered by this unchanged instruction.
                        instruction['segment_id']=anchor['segment_id']
                instructions.append(instruction); instruction_values[iid] = instruction; route_instructions.append(iid)
                local_sections[sid]['instruction_ids'].append(iid)
                lineage.append({**target, 'destination_kind': 'instruction', 'destination_id': iid})
            else:
                if stage == 'before_route': phase = 'departure_preparation'
                elif stage == 'after_arrival_guidance': phase = 'farewell'
                elif stage == 'after_final_checkpoint_confirmation':
                    purpose = event['evidence'].get('purpose')
                    if purpose not in ('arrival_guidance', 'entry_guidance'):
                        raise ConfigurationError('Finalidade de texto após chegada não suportada')
                    phase = 'destination_entry' if purpose == 'entry_guidance' else 'arrival_guidance'
                else: raise ConfigurationError('Estágio narrativo não suportado pelo adaptador')
                phase_events.setdefault(phase, []).append(event)
        partition = [iid for s in effective['sections'] for iid in local_sections[s['section_id']]['instruction_ids']]
        if partition != route_instructions: raise ConfigurationError('Trechos não formam partição ordenada integral das instruções')
        for sid, section in local_sections.items():
            if checkpoints[sid] != 1: raise ConfigurationError('Cada trecho deve preservar exatamente um ponto de confirmação')
            pieces = [instruction_values[iid]['text'] for iid in section['instruction_ids']]
            section['text'] = '\n\n'.join(pieces) if pieces and all(isinstance(t, str) and t.strip() for t in pieces) else None
        for phase, events in phase_events.items():
            text_id = 'adapted-text-'+digest([rid, phase, [e['id'] for e in events]])[:24]
            complete = all(isinstance(e['text'], str) and e['text'].strip() for e in events)
            combined = '\n\n'.join(e['text'] for e in events) if complete else None
            texts.append({'id': text_id, 'revision': 1, 'target_type': 'route', 'target_id': rid,
                'purpose': phase, 'support_profile': 'visual', 'language': 'pt-BR',
                'text': combined, 'text_hash': text_hash(combined) if combined else None,
                'review_status': 'draft', 'fact_check_status': 'unverified',
                'source_refs': [{'route_id': rid, 'event_id': e['id'], 'event_sha256': digest(e),
                                 'text_sha256': e['text_sha256']} for e in events],
                'source_event_ids': [e['id'] for e in events]})
            bindings.append({'route_id': rid, 'purpose': phase, 'text_id': text_id, 'status': 'proposed_not_active'})
            for e in events: lineage.append({'route_id': rid, 'source_event_id': e['id'],
                'source_section_id': None, 'destination_kind': 'navigation_text', 'destination_id': text_id})
            if not complete: block('phase_text_unresolved', route_id=rid, phase=phase, text_id=text_id)
        def label(role):
            locality = pair['request'].get(role+'_locality_id')
            entity = localities.get(locality) or pois[route[role+'_id']]
            return entity.get('name') or entity['id']
        routes.append({'id': rid, 'origin': route['origin_id'], 'destination': route['destination_id'],
            'title': label('origin')+' → '+label('destination'), 'status': 'draft', 'eligible': False,
            'distance_m': route['distance_m'], 'distance_method': 'frozen_candidate_physical_length',
            'estimated_time_minutes': None, 'recommendation_reason': None, 'overview': '',
            'conditions': [{'code': name, 'status': value['status']} for name, value in route['features'].items()],
            'section_ids': [section_ids[s['section_id']] for s in effective['sections']],
            'instruction_ids': route_instructions, 'segment_ids': copy.deepcopy(route['segment_ids']),
            'oriented_path': copy.deepcopy(route['oriented_segments']), 'source_pair_id': pair['id'],
            'source_request': copy.deepcopy(pair['request']), 'source_features': copy.deepcopy(route['features'])})
        if method_version in ('adaptation/6','adaptation/7','adaptation/8','adaptation/9'):
            presentation=next((e for e in story['events'] if e['kind']=='route_presentation'),None)
            if presentation:
                routes[-1]['overview']=presentation['text']
                routes[-1]['overview_source_event_id']=presentation['id']
        if story['pending'] or story['source_pending']:
            block('source_review_pending', route_id=rid, pending_count=len(story['pending'])+len(story['source_pending']),
                  source='source_events: pending e source_pending deste trajeto')

    expected = Counter((r['route_id'], e['id']) for r in narrative['routes'] for e in r['events'])
    actual = Counter((row['route_id'], row['source_event_id']) for row in lineage)
    if actual != expected or any(value != 1 for value in actual.values()):
        raise ConfigurationError('Cada evento narrativo deve ser adaptado exatamente uma vez')
    for code in ('editorial_and_field_approval_required', 'real_media_and_recordings_required',
                 'package_identity_and_manifest_required', 'operational_import_and_execution_tests_required'):
        block(code)
    if method_version == 'adaptation/1' and (snapshot.get('localities') or snapshot.get('access_services')):
        block('locality_navigation_projection_requires_validation')
    projection = None
    if method_version in ('adaptation/2','adaptation/3','adaptation/4','adaptation/5','adaptation/6','adaptation/7','adaptation/8','adaptation/9'):
        from .locality_projection import project_localities
        from .workspace import resolve_selection
        projection = project_localities(snapshot, resolve_selection(snapshot, candidate['package']['configuration']['effective']['configuration']),
            [pair['request'] for pair in candidate['package']['pairs']])
        for finding in projection['issues']: block('locality_projection_issue', issue=finding)
    body = {'format': FORMAT, 'method_version': method_version,
        'candidate_sha256': digest(candidate), 'action_plan_sha256': digest(plan),
        'narrative_sha256': digest(narrative), 'snapshot_sha256': digest(snapshot),
        'configuration_sha256': plan['configuration_sha256'], 'map': copy.deepcopy(plan['map']),
        'manifest_fields': {'pois': copy.deepcopy(snapshot['pois']), 'segments': copy.deepcopy(snapshot['segments']),
            'routes': routes, 'sections': sections, 'instructions': instructions,
            'navigation_texts': {'contract_version': 'navigation-texts-v1', 'schema_version': 1,
                                 'entries': texts, 'bindings': []},
            'producer_route_ranking': metadata['producer_route_ranking'],
            'navigation_phase_timing': metadata['navigation_phase_timing']},
        'locality_sources': {key: copy.deepcopy(snapshot.get(key, [])) for key in ('localities', 'access_services', 'locality_relations')},
        'proposed_navigation_bindings': bindings, 'event_lineage': lineage,
        'source_events': copy.deepcopy(narrative['routes']),
        'coverage': {'events_planned': sum(expected.values()), 'events_adapted': len(lineage), 'complete': True},
        'blockers': blockers, 'export_blocked': True, 'operational': False, 'approval_granted': False,
        'audio_synthesized': False, 'publication_performed': False,
        'meaning': 'Adaptação rastreável em revisão; campos incompletos e textos não aprovados impedem pacote operacional.'}
    if method_version=='adaptation/9':body['unspoken_departure_events']=unspoken_departures
    if projection is not None:
        body['locality_projection'] = projection
        # A blocked projection is retained for diagnosis, not activated as a
        # partially usable extension in the future manifest.
        if projection['status'] == 'ready':
            body['manifest_fields']['locality_navigation'] = projection['contract']
    if method_version in ('adaptation/3','adaptation/4','adaptation/5','adaptation/6','adaptation/7','adaptation/8','adaptation/9'):
        from .guidance_projection import project_guidance
        guidance = project_guidance(snapshot,body['manifest_fields'],plan,method_version='guidance-projection/2' if method_version in ('adaptation/4','adaptation/5','adaptation/6','adaptation/7','adaptation/8','adaptation/9') else 'guidance-projection/1')
        body['guidance_projection'] = guidance
        body['manifest_fields']['segment_revisions'] = guidance['segment_revisions']
        body['manifest_fields']['segment_provenance'] = guidance['segment_provenance']
        if guidance['contract']['entries']:
            body['manifest_fields']['guidance_transitions'] = guidance['contract']
        for finding in guidance['issues']:
            block('guidance_projection_issue',route_id=finding.get('route_id'),issue=finding)
    if method_version=='adaptation/5':
        body['departure_handoffs']=copy.deepcopy(narrative.get('departure_handoffs',[]))
        block('departure_handoff_consumer_validation_required')
    return body
