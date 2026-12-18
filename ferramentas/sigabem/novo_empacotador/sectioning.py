"""Reviewable section drafts for distributed routes only; no navigation or audio."""
from __future__ import annotations
import copy
from .config import ConfigurationError, digest, configure, _number
from .contract import validate_candidate
from .model import graph_from_snapshot

METHOD = 'sigabem.section-draft/1'
BOUNDARIES = ('isolate_street_crossings', 'isolate_non_tactile_spans',
              'isolate_stairways', 'isolate_single_steps', 'isolate_ramps',
              'isolate_vehicle_zones', 'isolate_obstacle_passages')


def validate_settings(settings):
    required={'target_segments','min_length_m','max_length_m','boundaries'}
    if not isinstance(settings, dict) or not required<=set(settings) or set(settings)-required-{'strategy','landmarks_per_section'}:
        raise ConfigurationError('sections: informe as três metas e boundaries; campos desconhecidos não são ignorados')
    if settings.get('strategy','segment_targets') not in ('segment_targets','landmarks'):
        raise ConfigurationError('sections.strategy: segment_targets ou landmarks')
    if 'landmarks_per_section' in settings and (type(settings['landmarks_per_section']) is not int or not 1<=settings['landmarks_per_section']<=3):
        raise ConfigurationError('sections.landmarks_per_section: inteiro de 1 a 3')
    _number(settings['target_segments'], 'sections.target_segments', 2, True)
    if settings['target_segments'] > 10:
        raise ConfigurationError('sections.target_segments: intervalo suportado de 2 a 10')
    for key in ('min_length_m','max_length_m'):
        _number(settings[key], 'sections.'+key)
    if not 0 < settings['min_length_m'] < settings['max_length_m']:
        raise ConfigurationError('sections: comprimentos positivos e mínimo menor que máximo')
    flags = settings['boundaries']
    if not isinstance(flags, dict) or set(flags) != set(BOUNDARIES) or any(type(v) is not bool for v in flags.values()):
        raise ConfigurationError('sections.boundaries: informe os sete campos booleanos documentados')


def _boundary_events(edges, flags):
    cuts = {0: {'route_start'}, len(edges): {'route_end'}}
    pending = []
    def add(a,b,code):
        cuts.setdefault(a,set()).add(code+'_start')
        cuts.setdefault(b,set()).add(code+'_end')
    # Continuous physical occurrences, including technical splits of crossings.
    runs = []
    for code, enabled, key in (
        ('non_tactile', flags['isolate_non_tactile_spans'],
         lambda e: 'non_tactile' if e.attributes.get('piso_tatil') is False else None),
        ('street_crossing', flags['isolate_street_crossings'],
         lambda e: (e.attributes.get('vehicle_crossing_id') or e.id)
         if e.attributes.get('vehicle_crossing') is True and e.attributes.get('vehicle_crossing_type') == 'street' else None),
        ('vehicle_zone', flags['isolate_vehicle_zones'],
         lambda e: e.attributes.get('vehicle_shared_zone_id','shared') if e.attributes.get('vehicle_shared_circulation') is True else None),
        ('vehicle_crossing', flags['isolate_vehicle_zones'],
         lambda e: (e.attributes.get('vehicle_crossing_id') or e.id) if e.attributes.get('vehicle_crossing') is True else None)):
        if not enabled:
            continue
        start, previous = None, None
        for i in range(len(edges)+1):
            value = key(edges[i]) if i < len(edges) else None
            if value != previous:
                if start is not None:
                    add(start,i,code); runs.append({'start':start,'end':i,'condition':code})
                start = i if value is not None else None
            previous = value
    for i,e in enumerate(edges):
        a=e.attributes
        if a.get('escada') is True:
            single = a.get('step_count') == 1
            if flags['isolate_single_steps' if single else 'isolate_stairways']:
                add(i,i+1,'single_step' if single else 'stairway')
            if a.get('step_count') is None:
                pending.append({'code':'stair_count_unknown','segment_id':e.id})
        if a.get('rampa') is True and flags['isolate_ramps']:
            add(i,i+1,'ramp')
        for field in ('piso_tatil','escada','rampa','vehicle_crossing','vehicle_shared_circulation'):
            if a.get(field) is None:
                pending.append({'code':'boundary_information_unknown','field':field,'segment_id':e.id})
    if flags['isolate_obstacle_passages']:
        pending.append({'code':'obstacle_passage_boundaries_not_supported',
                        'meaning':'No native maneuver boundary contract is integrated; no passage invented'})
    return cuts, runs, pending


def _partition(lengths, settings):
    """Exact DP within one mandatory span; normalized squared target deviations.

    This is a versioned draft heuristic, not a reuse optimization. Native segments
    remain indivisible. Equal scores prefer fewer sections then earlier cuts.
    """
    prefix=[0.0]
    for length in lengths: prefix.append(prefix[-1]+length)
    best={0:(0.0,())}
    for b in range(1,len(lengths)+1):
        options=[]
        for a in range(b):
            length=prefix[b]-prefix[a]
            count_cost=((b-a-settings['target_segments'])/settings['target_segments'])**2
            short=max(0,settings['min_length_m']-length)/settings['min_length_m']
            long=max(0,length-settings['max_length_m'])/settings['max_length_m']
            cost=best[a][0]+count_cost+short**2+long**2
            options.append((cost,best[a][1]+(b,)))
        best[b]=min(options,key=lambda v:(round(v[0],12),len(v[1]),v[1]))
    return best[len(lengths)][1]


def draft_route(graph, route, request, settings, manual_positions=None, node_coordinates=None):
    nodes, oriented=graph.traverse(route['segment_ids'],request['origin_node'])
    if oriented != route['oriented_segments'] or nodes[-1] != request['destination_node']:
        raise ConfigurationError('Trajeto orientado não corresponde ao mapa/candidato congelado')
    edges=[graph.edges[e['segment_id']] for e in oriented]
    cuts,runs,pending=_boundary_events(edges,settings['boundaries'])
    mandatory=sorted(cuts)
    landmark_mode=settings.get('strategy')=='landmarks'
    landmarks=[]
    if landmark_mode:
        from .landmarks import route_landmarks
        landmarks=route_landmarks(graph,nodes,edges,node_coordinates)
    for a,b in zip(mandatory,mandatory[1:]):
        # A physical occurrence is kept whole unless another mandatory rule
        # requires an internal cut. Do not shorten a crossing solely for targets.
        inside=any(r['start'] <= a and b <= r['end'] for r in runs)
        if landmark_mode:
            candidates=[] if inside else [m['offset'] for m in landmarks if a<m['offset']<b]
            selected=[]
            if a==0 and candidates:selected.append(candidates.pop(0))
            count=settings.get('landmarks_per_section',2)
            selected.extend(candidates[count-1::count])
            ends=tuple(p-a for p in [*selected,b])
        else:
            ends=(b-a,) if inside else _partition([e.length_m for e in edges[a:b]],settings)
        for end in ends:
            cuts.setdefault(a+end,set()).add(('landmark_partition' if landmark_mode else 'target_partition') if a+end not in mandatory else 'structural_or_endpoint')
    if manual_positions is not None:
        if (not isinstance(manual_positions,list) or any(type(p) is not int for p in manual_positions)
                or manual_positions != sorted(set(manual_positions))
                or not set(mandatory) <= set(manual_positions)
                or any(p < 0 or p > len(edges) for p in manual_positions)):
            raise ConfigurationError('Cortes devem ser nós nativos ordenados e preservar todos os limites obrigatórios')
        # Physical occurrences must remain whole, even when their endpoints coincide
        # with other structural boundaries. Existing mandatory cuts remain valid.
        if any(r['start'] < p < r['end'] and p not in mandatory for r in runs for p in manual_positions):
            raise ConfigurationError('Não é permitido subdividir uma ocorrência física isolada')
        cuts={p:(cuts[p] if p in mandatory else {'manual_cut'}) for p in manual_positions}
    sections=[]
    positions=sorted(cuts)
    for a,b in zip(positions,positions[1:]):
        length=sum(e.length_m for e in edges[a:b])
        exceptions=[]
        if not landmark_mode and b-a != settings['target_segments']: exceptions.append('segment_target_deviation')
        if length < settings['min_length_m']: exceptions.append('below_min_length')
        if length > settings['max_length_m']: exceptions.append('above_max_length')
        content={'oriented_segments':oriented[a:b]}
        identifier='section-'+digest(content)[:24]
        section={'id':identifier,'index':len(sections)+1,'start_offset':a,'end_offset':b,
                 'start_node':nodes[a],'end_node':nodes[b], 'length_m':length,
                 'oriented_segments':copy.deepcopy(oriented[a:b]),'segment_ids':route['segment_ids'][a:b],
                 'start_reasons':sorted(cuts[a]),'end_reasons':sorted(cuts[b]),
                 'exceptions':exceptions,'review_required':True,
                 'exception_context':{'method':'normalized_squared_deviations',
                     'native_segments_indivisible':True,'mandatory_boundary_positions':mandatory,
                     'start_reasons':sorted(cuts[a]),'end_reasons':sorted(cuts[b]),
                     'meaning':'Structural boundaries precede target optimization; exceptions require human review'} if exceptions else None,
                 'checkpoint':{'status':'requires_review','reference':None},
                 'script_status':'pending','audio_status':'pending'}
        sections.append(section)
        if landmark_mode:
            section['landmarks']=copy.deepcopy([m for m in landmarks if a<=m['offset']<=b])
        pending.append({'code':'checkpoint_reference_requires_review','section_id':identifier,'node_id':nodes[b]})
    return {'route_id':route['id'],'sections':sections,'pending':pending,
            'boundary_events':runs,'status':'draft_requires_review'}


def prepare_section_draft(candidate, snapshot, manual_cuts=None):
    validate_candidate(candidate)
    package=candidate['package']
    effective=package['configuration']['effective']
    config=configure(effective['configuration'],effective['resolved_adjustments'])
    settings=config.document.get('sections')
    validate_settings(settings)
    if package['map'].get('source_snapshot_sha256') != digest(snapshot):
        raise ConfigurationError('Preparação exige o snapshot integral exato usado no candidato')
    graph=graph_from_snapshot(snapshot,config)
    if graph.sha256 != package['map']['sha256']:
        raise ConfigurationError('O grafo difere do candidato')
    routes=[]
    route_ids={r['id'] for pair in package['pairs'] for r in pair['routes']}
    if manual_cuts is not None and (not isinstance(manual_cuts,dict) or set(manual_cuts)-route_ids):
        raise ConfigurationError('Cortes apontam para trajeto ausente do candidato')
    for pair in package['pairs']:
        for route in pair['routes']:
            draft=draft_route(graph,route,pair['request'],settings,(manual_cuts or {}).get(route['id']),snapshot['nodes'])
            draft['pair_id']=pair['id']
            routes.append(draft)
    output={'format':METHOD,'method_version':'sectioning/1','stage':'draft',
            'candidate_sha256':digest(candidate),'map':copy.deepcopy(package['map']),
            'configuration_sha256':config.sha256,'settings':copy.deepcopy(settings),
            'routes':routes,'audio_synthesized':False,'publication_performed':False,
            'approval':copy.deepcopy(package['approval']),
            'limitations':['Checkpoint references require review; cuts are not approved navigation instructions',
                           'Scripts, audio and manual cut adjustments not produced by this draft']}
    return output
