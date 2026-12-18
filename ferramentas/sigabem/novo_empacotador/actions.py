"""Oriented geometric action drafts; native connections only, never field approval."""
from __future__ import annotations
import copy
import math
from .config import ConfigurationError, configure, digest
from .model import graph_from_snapshot
from .sectioning import prepare_section_draft
from .scripting import Composer, prepare_editorial_draft, native_reference_candidates, build_reference_context

METHOD='sigabem.oriented-actions/1'
GEOMETRY_METHOD='local-equirectangular-tangents/1'
# Technical initial classification for review; not a new routing preference.
STRAIGHT_DEGREES=15.0
TURN_BACK_DEGREES=165.0
LEXICON_VERSION='pt-BR-action-grammar/1'
ACTION_FORMS={'left':'vire à esquerda','right':'vire à direita','straight':'siga em frente'}


def _coordinate(value):
    if isinstance(value,dict):value=value.get('coordinate')
    if not isinstance(value,(list,tuple)) or len(value)<2 or any(type(n) not in (int,float) or not math.isfinite(n) for n in value[:2]):
        raise ConfigurationError('Coordenada ausente ou inválida')
    if not -180<=value[0]<=180 or not -90<=value[1]<=90:raise ConfigurationError('Coordenada geográfica fora do intervalo')
    return tuple(value[:2])


def oriented_geometry(edge,direction,snapshot):
    geometry=edge.attributes.get('geometry',{})
    if geometry.get('type')!='LineString':raise ConfigurationError('Geometria LineString ausente')
    points=[_coordinate(p) for p in geometry.get('coordinates',[])]
    if len(points)<2:raise ConfigurationError('Geometria incompleta')
    # Numerical equality only, not nearest-node snapping or physical tolerance.
    for point,node in ((points[0],edge.a),(points[-1],edge.b)):
        expected=_coordinate(snapshot['nodes'].get(node))
        if any(not math.isclose(a,b,rel_tol=0,abs_tol=1e-9) for a,b in zip(point,expected)):
            raise ConfigurationError('Extremo geométrico difere do nó nativo')
    return points if direction=='forward' else points[::-1]


def turn_between(previous,previous_direction,following,following_direction,snapshot):
    result={'method':GEOMETRY_METHOD,'source_segment_ids':[previous.id,following.id],
            'geometry_sha256':[digest(e.attributes.get('geometry')) for e in (previous,following)],
            'straight_threshold_degrees':STRAIGHT_DEGREES,'turn_back_threshold_degrees':TURN_BACK_DEGREES,
            'status':'requires_resolution','classification':'unknown','angle_degrees':None}
    try:
        previous_exit=previous.b if previous_direction=='forward' else previous.a
        following_entry=following.a if following_direction=='forward' else following.b
        if previous_exit!=following_entry:raise ConfigurationError('Segmentos sem conexão pelo mesmo ID de nó nativo')
        a=oriented_geometry(previous,previous_direction,snapshot)
        b=oriented_geometry(following,following_direction,snapshot)
        if a[-1]!=b[0] and any(not math.isclose(x,y,rel_tol=0,abs_tol=1e-9) for x,y in zip(a[-1],b[0])):
            raise ConfigurationError('Geometrias não compartilham o extremo nativo')
        lat=math.radians(a[-1][1]);scale=math.cos(lat)
        if abs(scale)<1e-8:raise ConfigurationError('Projeção local inadequada junto ao polo')
        def vector(p,q):return ((q[0]-p[0])*scale,q[1]-p[1])
        incoming=next((vector(p,a[-1]) for p in reversed(a[:-1]) if p!=a[-1]),None)
        outgoing=next((vector(b[0],p) for p in b[1:] if p!=b[0]),None)
        if incoming is None or outgoing is None:raise ConfigurationError('Tangente não disponível; vértices coincidentes')
        cross=incoming[0]*outgoing[1]-incoming[1]*outgoing[0]
        dot=incoming[0]*outgoing[0]+incoming[1]*outgoing[1]
        angle=math.degrees(math.atan2(cross,dot))
        classification='straight' if abs(angle)<=STRAIGHT_DEGREES else 'turn_back' if abs(angle)>=TURN_BACK_DEGREES else 'left' if angle>0 else 'right'
        result.update(status='geometric_draft',classification=classification,angle_degrees=angle)
    except (ConfigurationError,TypeError,ValueError,KeyError) as exc:result['issue']=str(exc)
    return result


def _feature_reference(edges,offset):
    # Arrival at the end of the preceding feature is distinct from departure
    # at the beginning of the next one. Do not rephrase either as "after".
    for index,relation in ((offset-1,'end'),(offset,'start')):
        if not 0<=index<len(edges):continue
        e=edges[index];attrs=e.attributes
        noun='rampa' if attrs.get('rampa') is True else 'escadaria' if attrs.get('escada') is True and type(attrs.get('step_count')) is int and attrs['step_count']>1 else None
        if noun:
            return {'source':'native_segment_classification','segment_id':e.id,'relation':relation,
                    'reference_of':'da '+noun,'reference_until':'até o '+('final' if relation=='end' else 'início')+' da '+noun,
                    'status':'requires_review','physical_reference_confirmed':False}
    return None


def _plain(edge):
    a=edge.attributes
    return not any(a.get(k) for k in ('rampa','escada','vehicle_crossing','vehicle_shared_circulation','tactile_defect','obstacles'))


def plan_route(graph,snapshot,route,request,divided,editorial_route,document, *, reference_context=None):
    if reference_context is None:reference_context=build_reference_context(snapshot)
    nodes,steps=graph.traverse(route['segment_ids'],request['origin_node'])
    if steps!=route['oriented_segments'] or nodes[-1]!=request['destination_node']:raise ConfigurationError('Plano não corresponde ao trajeto congelado')
    edges=[graph.edges[x['segment_id']] for x in steps]
    prefix=[0.0]
    for e in edges:prefix.append(prefix[-1]+e.length_m)
    transitions={i:turn_between(edges[i-1],steps[i-1]['direction'],edges[i],steps[i]['direction'],snapshot) for i in range(1,len(edges))}
    native_refs={i:refs for i in range(1,len(edges)) if (refs:=native_reference_candidates(snapshot,route,{'end_offset':i,'end_node':nodes[i]},context=reference_context))}
    warning_offsets={c['event']['offset'] for section in editorial_route['sections'] for c in section['clips']}
    pending=[{'code':'initial_user_orientation_requires_review','node_id':nodes[0]}]
    composer=Composer(document['editorial'],route['id']);sections=[]
    def identity(kind,start,end):return 'action-'+digest({'route':route['id'],'kind':kind,'start':start,'end':end})[:24]
    for section in divided['sections']:
        start,end=section['start_offset'],section['end_offset'];actions=[]
        for i in range(start,end):
            transition=transitions.get(i)
            if transition and (transition['classification']!='straight' or graph.degree[nodes[i]]>=3):
                ref=_feature_reference(edges,i)
                action={'id':identity('turn',i,i),'kind':'turn','offset':i,'distance_from_origin_m':prefix[i],
                        'node_id':nodes[i],'incoming_segment_id':edges[i-1].id,'outgoing_segment_id':edges[i].id,
                        'incoming_direction':steps[i-1]['direction'],'outgoing_direction':steps[i]['direction'],
                        'classification':transition['classification'],'canonical_action':ACTION_FORMS.get(transition['classification']),
                        'geometry':transition,'reference':ref,'review_status':'draft'}
                actions.append(action)
                if transition['classification'] in {'unknown','turn_back'}:pending.append({'code':'turn_requires_resolution','action_id':action['id']})
            e=edges[i];a=e.attributes
            mode='tactile_follow' if a.get('piso_tatil') is True else 'metric_guidance' if a.get('piso_tatil') is False else 'unknown'
            slope='up' if a.get('slope_direction')==steps[i]['direction'] else 'down' if a.get('slope_direction') in {'forward','reverse'} else 'unknown'
            if a.get('rampa') is True and slope=='unknown':pending.append({'code':'ramp_slope_direction_missing','segment_id':e.id,'policy':document.get('guidance',{}).get('missing_information',{}).get('ramp_slope_direction','not_configured')})
            if mode=='unknown':pending.append({'code':'guidance_mode_unknown','segment_id':e.id})
            if mode=='metric_guidance':pending.append({'code':'metric_guidance_review_required' if document.get('preparation',{}).get('allow_metric_guidance') is True else 'metric_guidance_disabled_or_not_configured','segment_id':e.id})
            movement={'id':identity('traverse',i,i+1),'kind':'traverse','start_offset':i,'end_offset':i+1,
                      'start_node':nodes[i],'end_node':nodes[i+1],'distance_from_origin_m':prefix[i],
                      'length_m':e.length_m,'mode':mode,'slope':slope,'segment_ids':[e.id],
                      'oriented_segments':[copy.deepcopy(steps[i])],'review_status':'draft',
                      'end_native_reference_candidates':copy.deepcopy(native_refs.get(i+1,[])),
                      'length_sources':[{'segment_id':e.id,'source':'declared_map_length' if 'length_m' in a else 'map_geometry_estimate'}]}
            can_merge=(document['editorial']['merge_forward'] and actions and actions[-1]['kind']=='traverse'
                       and actions[-1]['mode']==mode and actions[-1]['slope']==slope and mode!='unknown' and i not in warning_offsets and i not in native_refs
                       and edges[i-1].attributes.get('slope_grade')==a.get('slope_grade')
                       and all(edges[i-1].attributes.get(k)==a.get(k) for k in ('piso','estado','floor_condition','tactile_condition','acessivel','warning_tactile_paving_a','warning_tactile_paving_b','flood_prone'))
                       and transition is not None and transition['classification']=='straight'
                       and graph.degree[nodes[i]]<3 and _plain(edges[i-1]) and _plain(e))
            if can_merge:
                previous=actions[-1];previous['end_offset']=i+1;previous['end_node']=nodes[i+1]
                previous['segment_ids'].append(e.id);previous['oriented_segments'].append(copy.deepcopy(steps[i]))
                previous['length_m']+=e.length_m;previous['length_sources']+=movement['length_sources']
                previous['end_native_reference_candidates']=copy.deepcopy(native_refs.get(i+1,[]))
                previous['id']=identity('traverse',previous['start_offset'],i+1)
            else:actions.append(movement)
        turns=[a for a in actions if a['kind']=='turn'];clips=[];covered=set()
        def emit(name,variables,context,action_ids,offset):
            try:
                clip=composer.expression(name,variables,context=context)
                clip.update(kind='action_expression',action_ids=action_ids,offset=offset,sequence_index=len(clips),review_status='draft',physical_presentation='requires_review')
                clips.append(clip);covered.update(action_ids)
            except ConfigurationError as exc:pending.append({'code':'action_expression_unresolved','action_ids':action_ids,'detail':str(exc)})
        groups={}
        for first,second in zip(turns,turns[1:]):
            if (first['id'] in covered and first['id'] not in groups) or second['id'] in covered or not first['canonical_action'] or not second['canonical_action']:continue
            a,b=first['offset'],second['offset'];distance=prefix[b]-prefix[a]
            # Keep metric distances, condition changes and warnings explicit.
            if not (0<distance<document['editorial']['close_decisions_m']) or any(a<offset<=b for offset in warning_offsets|set(native_refs)) or any(e.attributes.get('piso_tatil') is not True or not _plain(e) for e in edges[a:b]):continue
            between=[m['id'] for m in actions if m['kind']=='traverse' and a<=m['start_offset'] and m['end_offset']<=b]
            if first['id'] in groups:
                emit('close_followup',{'action':second['canonical_action']},
                     {'relation':'followup','crosses_mandatory_checkpoint':False,'group_started':True,'separation_m':distance},
                     [*between,second['id']],groups[first['id']])
                if second['id'] in covered:groups[second['id']]=groups[first['id']]
                continue
            variables={'first_action':first['canonical_action'],'second_action':second['canonical_action']}
            if a==start:name='close_pair';relation='ordered_actions'
            elif first is turns[0] and first['reference'] and all(m['mode']=='tactile_follow' for m in actions if m['kind']=='traverse' and m['end_offset']<=a):
                name='approach_then_close_pair';relation='approach_then_ordered_actions';variables['reference_until']=first['reference']['reference_until']
            else:continue
            approach=[m['id'] for m in actions if m['kind']=='traverse' and m['end_offset']<=a] if name=='approach_then_close_pair' else []
            emit(name,variables,{'relation':relation,'crosses_mandatory_checkpoint':False,'separation_m':distance},[*approach,first['id'],*between,second['id']],start if approach else a)
            if second['id'] in covered:groups[second['id']]=start if approach else a
        for action in actions:
            if action['id'] in covered:continue
            if action['kind']=='turn':
                ref=action['reference']
                if action['canonical_action'] and ref:
                    emit('at_'+ref['relation'],{'reference_of':ref['reference_of'],'action':action['canonical_action']},
                         {'relation':ref['relation'],'crosses_mandatory_checkpoint':False},[action['id']],action['offset'])
                elif action['canonical_action']:pending.append({'code':'turn_reference_requires_review','action_id':action['id']})
            else:
                ref=_feature_reference(edges,action['end_offset'])
                if action['mode']=='tactile_follow' and ref:
                    emit('continue_until',{'reference_until':ref['reference_until']},
                         {'relation':'approach','crosses_mandatory_checkpoint':False},[action['id']],action['start_offset'])
                else:pending.append({'code':'movement_expression_requires_review','action_id':action['id'],'mode':action['mode']})
        clips.sort(key=lambda c:(c['offset'],c['sequence_index']))
        refs=native_reference_candidates(snapshot,route,section)
        sections.append({'section_id':section['id'],'index':section['index'],'start_node':section['start_node'],'end_node':section['end_node'],
                         'segment_ids':section['segment_ids'],'actions':actions,'action_clips':clips,
                         'warning_clips':copy.deepcopy(next(s for s in editorial_route['sections'] if s['section_id']==section['id'])['clips']),
                         'checkpoint':{'status':'requires_review','native_candidates':refs,'derived_feature_reference':_feature_reference(edges,end)},
                         'status':'draft_requires_review','operational':False})
        if 'landmarks' in section:sections[-1]['landmarks']=copy.deepcopy(section['landmarks'])
        pending.append({'code':'checkpoint_and_expression_review_required','section_id':section['id']})
    output={'route_id':route['id'],'pair_id':divided['pair_id'],'sections':sections,
            'transitions':[{'offset':i,'node_id':nodes[i],**t} for i,t in transitions.items()],
            'pending':pending,'editorial_pending':copy.deepcopy([p for p in editorial_route['pending'] if p['code']!='oriented_action_plan_missing']),
            'native_texts':copy.deepcopy(editorial_route['native_texts']),'status':'draft_requires_review','operational':False}
    from .metric_continuity import settings as metric_settings, project as metric_project
    if policy := metric_settings(document):
        output['metric_continuity_context']=metric_project(graph,nodes,edges,transitions,native_refs,warning_offsets,sections,policy)
    if document.get('sections',{}).get('strategy')=='landmarks':
        from .landmarks import junction
        points={p['id']:p for p in snapshot['pois']}
        output['landmark_context']={'origin_name':points[request['origin_id']].get('name'),
            'destination_name':points[request['destination_id']].get('name'),'origin_node':nodes[0],
            'origin_tactile_arms':junction(graph,nodes[0],snapshot['nodes'])['tactile_arm_count']}
    from .concise_landmarks import settings as concise_settings
    if concise_settings(document):
        output['concise_landmark_context']={'single_steps':[
            {'offset':i,'segment_id':edge.id,
             'warning_a':edge.attributes.get('warning_tactile_paving_a'),
             'warning_b':edge.attributes.get('warning_tactile_paving_b'),
             'vehicle_crossing':edge.attributes.get('vehicle_crossing'),
             'vehicle_shared_circulation':edge.attributes.get('vehicle_shared_circulation')}
            for i,edge in enumerate(edges) if edge.attributes.get('escada') is True and edge.attributes.get('step_count')==1]}
    if document.get('guidance',{}).get('tactile_gaps',{}).get('enabled') is True:
        geometry=[]
        for edge,step in zip(edges,steps):
            try:points=oriented_geometry(edge,step['direction'],snapshot)
            except (ConfigurationError,KeyError,TypeError,ValueError):points=None
            geometry.append({'segment_id':edge.id,'direction':step['direction'],'points':points})
        output['narration_geometry']={'method':'oriented-polylines/1','segments':geometry}
    return output


def prepare_action_plan(candidate,snapshot,manual_cuts=None, *, native_selection_version=1):
    section_draft=prepare_section_draft(candidate,snapshot,manual_cuts)
    editorial=prepare_editorial_draft(candidate,snapshot,manual_cuts,native_selection_version=native_selection_version)
    effective=candidate['package']['configuration']['effective'];config=configure(effective['configuration'],effective['resolved_adjustments'])
    graph=graph_from_snapshot(snapshot,config)
    routes={r['id']:(p,r) for p in candidate['package']['pairs'] for r in p['routes']}
    editorial_routes={r['route_id']:r for r in editorial['routes']}
    output=[]
    reference_context=build_reference_context(snapshot)
    for divided in section_draft['routes']:
        pair,route=routes[divided['route_id']]
        output.append(plan_route(graph,snapshot,route,pair['request'],divided,editorial_routes[route['id']],config.document,reference_context=reference_context))
    result={'format':METHOD,'method_version':'oriented-actions/1','stage':'draft','operational':False,
            'candidate_sha256':digest(candidate),'section_draft_sha256':digest(section_draft),'editorial_draft_sha256':digest(editorial),
            'map':copy.deepcopy(candidate['package']['map']),'configuration_sha256':config.sha256,
            'geometry_method':GEOMETRY_METHOD,'lexicon_version':LEXICON_VERSION,
            'settings':{'close_decisions_m':config.document['editorial']['close_decisions_m'],'merge_forward':config.document['editorial']['merge_forward']},
            'routes':output,'audio_synthesized':False,'publication_performed':False,
            'approval':{'editorial':'not_evaluated','listening':'not_evaluated','field':'not_evaluated'},
            'limitations':['Geometric turns are draft suggestions, not confirmed physical instructions',
                           'Initial user heading, references, checkpoints, grammar and metric movement require review',
                           'Canonical action forms are grammar realization, not an alternate hidden template catalogue',
                           'Territorial prose and warnings retained separately; no automatic duplication resolution or session confirmations']}
    if native_selection_version==2:result['native_selection_version']=2
    validate_action_plan(result,candidate)
    return result


def validate_action_plan(plan,candidate):
    if type(plan.get('native_selection_version',1)) is not int or plan.get('native_selection_version',1) not in (1,2):raise ConfigurationError('Versão de seleção territorial inválida')
    if plan['format']!=METHOD or plan.get('operational') is not False or plan['candidate_sha256']!=digest(candidate):raise ConfigurationError('Plano de ações incompatível com o candidato')
    if any(v!='not_evaluated' for v in plan['approval'].values()) or plan['audio_synthesized'] or plan['publication_performed']:raise ConfigurationError('Plano de rascunho não pode atribuir aprovação/áudio/publicação')
    expected={r['id']:r for pair in candidate['package']['pairs'] for r in pair['routes']}
    if len(plan['routes'])!=len(expected) or {r['route_id'] for r in plan['routes']}!=set(expected):raise ConfigurationError('Plano deve conter exatamente os trajetos distribuídos')
    for planned in plan['routes']:
        segments=[];length=0.;seen=set()
        if planned['operational'] is not False:raise ConfigurationError('Trajeto não está homologado')
        for section in planned['sections']:
            if section['operational'] is not False or section['checkpoint']['status']!='requires_review':raise ConfigurationError('Checkpoint não homologado')
            closing=section['checkpoint'].get('instruction')
            if closing:
                selected=section['checkpoint'].get('selected_reference',{})
                change=selected.get('adjustment',{}).get('change',{})
                if (set(closing)!={'reference_until','reference_name','reference_token','status','physical_approval_granted'}
                    or closing['status']!='draft_requires_review' or closing['physical_approval_granted'] is not False
                    or selected.get('status')!='selected_for_review' or closing['reference_token']!=selected.get('choice',{}).get('token')
                    or change!={'kind':'checkpoint_instruction','route_id':planned['route_id'],'section_id':section['section_id'],
                               'reference_token':closing['reference_token'],'reference_until':closing['reference_until'],'reference_name':closing['reference_name']}):
                    raise ConfigurationError('Fechamento do trecho difere da referência/ajuste ou atribui aprovação indevida')
            metric=section['checkpoint'].get('distance_instruction')
            if 'distance_instruction' in section['checkpoint']:
                if not isinstance(metric,dict) or not metric:raise ConfigurationError('Fechamento por distância inválido')
                from .distance_checkpoint import materialize
                if closing or section['checkpoint'].get('selected_reference') or metric!=materialize(planned,section,metric.get('adjustment',{}),candidate):
                    raise ConfigurationError('Fechamento métrico alterado ou conflitante com referência física')
            ids={a['id'] for a in section['actions']}
            if len(ids)!=len(section['actions']) or seen & ids:raise ConfigurationError('Ação repetida')
            seen.update(ids);covered=[]
            for action in section['actions']:
                if action['kind']=='traverse':segments.extend(action['oriented_segments']);length+=action['length_m']
            for clip in section['action_clips']:
                if not clip['action_ids'] or not set(clip['action_ids'])<=ids or clip['review_status']!='draft':raise ConfigurationError('Expressão sem ações locais válidas')
                covered.extend(clip['action_ids'])
            if len(set(covered))!=len(covered):raise ConfigurationError('Ação narrada mais de uma vez')
        if segments!=expected[planned['route_id']]['oriented_segments'] or abs(length-expected[planned['route_id']]['distance_m'])>1e-7:raise ConfigurationError('Plano perdeu ou duplicou segmentos do trajeto')
        if 'initial_orientation' in planned:
            initial=planned['initial_orientation']
            pair=next(p for p in candidate['package']['pairs'] if any(r['id']==planned['route_id'] for r in p['routes']))
            context={'route_id':planned['route_id'],'node_id':pair['request']['origin_node'],'first_oriented_segment':segments[0]}
            departure={'token':digest(context),**context}
            if (not isinstance(initial,dict) or set(initial)!={'text','basis','departure','adjustment','status','physical_approval_granted'}
                or initial['status']!='draft_requires_review' or initial['physical_approval_granted'] is not False
                or not isinstance(initial['adjustment'],dict) or initial['departure']!=departure
                or any(not isinstance(initial[k],str) or not initial[k].strip() for k in ('text','basis'))):
                raise ConfigurationError('Orientação inicial incompatível ou indevidamente aprovada')
            change=initial['adjustment'].get('change',{})
            if change!={'kind':'initial_orientation','route_id':planned['route_id'],'departure_token':departure['token'],'text':initial['text'],'basis':initial['basis']}:
                raise ConfigurationError('Orientação inicial difere do ajuste registrado')
    return True
