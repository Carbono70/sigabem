"""Sequenced, non-operational narrative drafts pinned to an action-plan revision."""
from __future__ import annotations
import copy
import math
from .actions import validate_action_plan
from .config import ConfigurationError,digest
from .scripting import Composer,text_hash

METHOD='sigabem.narrative-draft/1'


def spoken_distance(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ConfigurationError('Distância de deslocamento deve ser positiva e finita')
    rounded=math.floor(value+0.5)
    return 'menos de um metro' if value<1 else 'aproximadamente um metro' if rounded==1 else f'aproximadamente {rounded} metros'


def compose_narrative(candidate,plan,*,method_version='narrative/2',departure_handoffs=None):
    if method_version in ('narrative/6','narrative/7','narrative/8'):
        if departure_handoffs is not None:raise ConfigurationError('Vinculação manual de partida ainda não suportada na composição por referências')
        from .landmark_narration import compose
        return compose(candidate,plan,method_version=method_version)
    if method_version=='narrative/5':
        from .arrival_approach import compose
        return compose(candidate,plan,departure_handoffs)
    if method_version=='narrative/4':
        from .departure_handoff import compose
        return compose(candidate,plan,departure_handoffs)
    if departure_handoffs is not None:raise ConfigurationError('Vinculação de partida exige narrative/4')
    if method_version not in ('narrative/1','narrative/2','narrative/3'):
        raise ConfigurationError('Método narrativo não suportado')
    validate_action_plan(plan,candidate)
    document=candidate['package']['configuration']['effective']['configuration']
    editorial=document['editorial'];routes=[]
    for route in plan['routes']:
        composer=Composer(editorial,route['route_id']);events=[];pending=[]
        movements=[a for section in route['sections'] for a in section['actions'] if a['kind']=='traverse']
        narrated_movements=set()
        def emit(kind,text,stage,*,section_id=None,offset=None,action_ids=None,evidence=None):
            event={'index':len(events)+1,'kind':kind,'text':text,'text_sha256':text_hash(text) if text else None,
                   'stage':stage,'section_id':section_id,'offset':offset,'action_ids':action_ids or [],
                   'evidence':copy.deepcopy(evidence or {}),'status':'requires_review','operational':False}
            event['id']='narrative-'+digest({'route_id':route['route_id'],'event':event})[:24]
            events.append(event)
        # Native prose remains verbatim; never deduplicate different scopes by text.
        def prose(purpose,stage):
            for scope in ('locality','access'):
                for slot in route['native_texts']['slots']:
                    if slot['purpose']!=purpose or slot['scope']!=scope:continue
                    entry=next((e for e in route['native_texts']['inventory'] if e['entity_id']==slot['selected_text_id'] and e['purpose']==purpose and e['scope']==scope and e['selected']),None)
                    if entry:
                        emit('native_text',entry['record']['text'],stage,evidence={'entity_id':entry['entity_id'],
                            'entity_revision':entry['entity_revision'],'text_revision':entry['text_revision'],
                            'text_hash':entry['text_hash'],'purpose':purpose,'scope':scope})
                    elif slot['status']!='not_supplied':pending.append({'code':'native_text_unresolved','slot':copy.deepcopy(slot)})
        if method_version in ('narrative/2','narrative/3') and 'presentation' in document:
            from .presentation import introduction
            source=next(r for pair in candidate['package']['pairs'] for r in pair['routes'] if r['id']==route['route_id'])
            emit('route_presentation',introduction(source,route['sections'],document['presentation']),'before_route',
                 evidence={'real_length_m':source['distance_m'],'effective_section_count':len(route['sections']),
                           'section_ids':[s['section_id'] for s in route['sections']],
                           'settings':document['presentation'],'source':'frozen_candidate_and_effective_action_plan'})
        prose('exit_guidance','before_route')
        initial=route.get('initial_orientation')
        if initial:
            emit('initial_orientation',initial['text'],'before_route',evidence=initial)
            pending.append({'code':'initial_orientation_requires_editorial_and_field_review'})
        else:
            emit('initial_orientation_pending',None,'before_route',evidence={'node_id':route['sections'][0]['start_node'] if route['sections'] else None})
            pending.append({'code':'initial_user_orientation_requires_review','meaning':'Departure prose is not proof of the user heading; no geometric heading assumed'})
        for section in route['sections']:
            sid=section['section_id'];rows=[];covered=set()
            closing=section['checkpoint'].get('instruction')
            last_movement=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
            for clip in section['action_clips']:
                covered.update(clip['action_ids'])
                rows.append((clip['offset'],1,clip.get('sequence_index',0),'action_expression',clip['text'],clip['action_ids'],{'clip':copy.deepcopy(clip)}))
            for action in section['actions']:
                if action['id'] in covered:continue
                offset=action.get('offset',action.get('start_offset'))
                if closing and action['id']==last_movement['id'] and action['mode']=='tactile_follow':
                    try:
                        clip=composer.expression('continue_until',{'reference_until':closing['reference_until']},context={'relation':'approach','crosses_mandatory_checkpoint':False})
                        rows.append((offset,1,section['actions'].index(action),'checkpoint_approach',clip['text'],[action['id']],
                                     {'clip':clip,'checkpoint':copy.deepcopy(section['checkpoint'])}))
                        covered.add(action['id'])
                    except ConfigurationError as exc:pending.append({'code':'checkpoint_approach_unresolved','section_id':sid,'detail':str(exc)})
                if action['kind']=='traverse' and action['mode']=='metric_guidance':
                    if document.get('preparation',{}).get('allow_metric_guidance') is not True:
                        pending.append({'code':'metric_guidance_disabled_or_not_configured','action_id':action['id']})
                    else:
                        try:
                            amount=action['length_m'];rounding=None
                            if method_version=='narrative/3':
                                from .distance_narration import settings,rounded
                                parameters=settings(document)
                                if parameters:amount,rounding=rounded(amount,parameters)
                            distance=spoken_distance(amount)
                            clip=composer.expression('metric_distance',{'distance':distance},context={'relation':'movement','crosses_mandatory_checkpoint':False})
                            rows.append((offset,1,section['actions'].index(action),'metric_movement',clip['text'],[action['id']],
                                         {'clip':clip,'length_m':action['length_m'],'length_sources':action['length_sources'],
                                          'oriented_segments':action['oriented_segments'],**({'rounding':rounding} if rounding else {})}))
                            covered.add(action['id'])
                            pending.append({'code':'metric_movement_requires_field_review','action_id':action['id']})
                        except ConfigurationError as exc:pending.append({'code':'metric_expression_unresolved','action_id':action['id'],'detail':str(exc)})
                if method_version=='narrative/3' and action['id'] not in covered:
                    from .distance_narration import calculated
                    narrated=narrated_movements | {a['id'] for a in section['actions'] if a['kind']=='traverse' and a['id'] in covered}
                    try:
                        extra=calculated(action,section,movements,narrated,document,composer,spoken_distance)
                        if extra:
                            kind,text,evidence=extra
                            rows.append((offset,1,section['actions'].index(action),kind,text,[action['id']],evidence))
                            covered.add(action['id'])
                            pending.append({'code':'calculated_movement_requires_review' if action['kind']=='traverse' else 'calculated_turn_requires_review','action_id':action['id']})
                    except ConfigurationError as exc:
                        pending.append({'code':'calculated_expression_unresolved','action_id':action['id'],'detail':str(exc)})
                if action['id'] not in covered:
                    rows.append((offset,1,section['actions'].index(action),'unresolved_action',None,[action['id']],{'action':copy.deepcopy(action)}))
                    pending.append({'code':'action_without_narration','section_id':sid,'action_id':action['id']})
            narrated_movements.update(a['id'] for a in section['actions'] if a['kind']=='traverse' and a['id'] in covered)
            for index,warning in enumerate(section['warning_clips']):
                # A warning is presented before the risk at the same native offset.
                # after_actions is preserved as evidence but needs explicit review.
                if warning['placement']!='before_actions':pending.append({'code':'warning_requested_after_actions','section_id':sid,'event_id':warning['event']['event_id']})
                offset=warning['event']['offset'];presentation=offset
                action_offsets={a['id']:a.get('offset',a.get('start_offset')) for a in section['actions']}
                for clip in section['action_clips']:
                    if clip['offset']<offset<=max(action_offsets[a] for a in clip['action_ids']):
                        presentation=min(presentation,clip['offset'])
                if presentation!=offset:pending.append({'code':'warning_anticipated_for_composite_review','section_id':sid,'event_id':warning['event']['event_id']})
                rows.append((presentation,0,index,'warning',warning['text'],[],{'clip':copy.deepcopy(warning),'physical_offset':offset}))
            for offset,_,_,kind,text,ids,evidence in sorted(rows,key=lambda r:r[:3]):
                emit(kind,text,'section_movement',section_id=sid,offset=offset,action_ids=ids,evidence=evidence)
            # This is a request for confirmation, never an assertion that the
            # user has arrived or a sensor event inferred by the packager.
            metric_closing=section['checkpoint'].get('distance_instruction')
            if metric_closing and method_version not in ('narrative/3','narrative/4'):raise ConfigurationError('Fechamento métrico exige narrativa /3 ou posterior')
            checkpoint_clip=None
            if closing or metric_closing:
                try:checkpoint_clip=composer.expression('checkpoint_reference',{'reference':(closing or metric_closing)['reference_name']},context={'relation':'checkpoint','crosses_mandatory_checkpoint':False})
                except ConfigurationError as exc:pending.append({'code':'checkpoint_expression_unresolved','section_id':sid,'detail':str(exc)})
            if checkpoint_clip:
                emit('checkpoint_reference',checkpoint_clip['text'],'await_checkpoint_confirmation',section_id=sid,evidence={'checkpoint':section['checkpoint'],'clip':checkpoint_clip})
            else:
                emit('checkpoint_pending',None,'await_checkpoint_confirmation',section_id=sid,evidence={'checkpoint':section['checkpoint']})
            pending.append({'code':'checkpoint_confirmation_requires_review','section_id':sid})
            frequency=editorial['confirmation_reminder']['frequency']
            if frequency=='every_checkpoint' or frequency=='first_checkpoint' and section is route['sections'][0]:
                reminder=composer.choose('confirmation_reminder',editorial['confirmation_reminder']['variants'])
                emit('confirmation_reminder',reminder['text'],'await_checkpoint_confirmation',section_id=sid,evidence={'clip':reminder,'confirmation_mode':'manual_button'})
        prose('arrival_guidance','after_final_checkpoint_confirmation')
        prose('entry_guidance','after_final_checkpoint_confirmation')
        farewell=composer.choose('farewell',editorial['farewell'])
        emit('farewell',farewell['text'],'after_arrival_guidance',evidence={'clip':farewell})
        routes.append({'route_id':route['route_id'],'pair_id':route['pair_id'],'events':events,'pending':pending,
                       'source_pending':copy.deepcopy(route['pending']+route['editorial_pending']+route.get('manual_pending',[])),
                       'status':'draft_requires_review','operational':False})
    result={'format':METHOD,'method_version':method_version,'candidate_sha256':digest(candidate),'action_plan_sha256':digest(plan),
            'configuration_sha256':plan['configuration_sha256'],'map':copy.deepcopy(plan['map']),'routes':routes,
            'approval':{'editorial':'not_evaluated','listening':'not_evaluated','field':'not_evaluated'},
            'operational':False,'audio_synthesized':False,'publication_performed':False}
    validate_narrative(result,plan,candidate)
    return result


def validate_narrative(narrative,plan,candidate):
    if (narrative.get('method_version') not in ('narrative/1','narrative/2','narrative/3','narrative/4','narrative/5','narrative/6','narrative/7','narrative/8')
        or narrative['format']!=METHOD or narrative['candidate_sha256']!=digest(candidate)
        or narrative['action_plan_sha256']!=digest(plan) or narrative['operational'] is not False
        or narrative['audio_synthesized'] or narrative['publication_performed']
        or any(v!='not_evaluated' for v in narrative['approval'].values())):
        raise ConfigurationError('Rascunho narrativo incompatível ou indevidamente aprovado')
    if narrative['method_version']=='narrative/4' or narrative['method_version']=='narrative/5' and narrative.get('departure_handoffs'):
        from .departure_handoff import validate
        checked=validate(plan,narrative.get('departure_handoffs'))
        for route in narrative['routes']:
            handoff=checked.get(route['route_id'])
            if handoff:
                aid=handoff['movement']['id']
                covers=[e for e in route['events'] if aid in e['action_ids']]
                if len(covers)!=1 or covers[0]['kind']!='native_text' or covers[0]['stage']!='before_route' or covers[0]['evidence'].get('departure_handoff')!=handoff['binding']:
                    raise ConfigurationError('Prefixo não está coberto pela preparação vinculada')
    elif 'departure_handoffs' in narrative:raise ConfigurationError('Vinculação não suportada neste método')
    expected={r['route_id']:r for r in plan['routes']}
    if len(narrative['routes'])!=len(expected) or {r['route_id'] for r in narrative['routes']}!=set(expected):
        raise ConfigurationError('Narrativa deve conter exatamente os trajetos do plano')
    for route in narrative['routes']:
        source=expected[route['route_id']];covered=[]
        presentations=[e for e in route['events'] if e['kind']=='route_presentation']
        settings=candidate['package']['configuration']['effective']['configuration'].get('presentation')
        if narrative['method_version'] in ('narrative/2','narrative/3','narrative/4','narrative/5','narrative/6','narrative/7','narrative/8') and settings is not None:
            from .presentation import introduction
            original=next(r for pair in candidate['package']['pairs'] for r in pair['routes'] if r['id']==route['route_id'])
            evidence={'real_length_m':original['distance_m'],'effective_section_count':len(source['sections']),
                      'section_ids':[s['section_id'] for s in source['sections']],
                      'settings':settings,'source':'frozen_candidate_and_effective_action_plan'}
            if (len(presentations)!=1 or route['events'][0]!=presentations[0]
                or presentations[0]['text']!=introduction(original,source['sections'],settings)
                or presentations[0]['evidence']!=evidence or presentations[0]['stage']!='before_route'
                or presentations[0]['action_ids'] or presentations[0]['section_id'] is not None):
                raise ConfigurationError('Apresentação difere da distância real, cortes efetivos ou configuração')
        elif presentations:
            raise ConfigurationError('Apresentação não configurada para este método narrativo')
        for event in route['events']:
            if event['text_sha256']!=(text_hash(event['text']) if event['text'] else None) or event['operational'] is not False:
                raise ConfigurationError('Texto narrativo adulterado')
            covered.extend(event['action_ids'])
        actions=[a['id'] for s in source['sections'] for a in s['actions']]
        if len(covered)!=len(set(covered)) or set(covered)!=set(actions):
            raise ConfigurationError('Narrativa deve representar cada ação uma vez, como frase ou pendência')
    if narrative['method_version'] in ('narrative/5','narrative/6','narrative/7','narrative/8'):
        from .arrival_approach import validate_placement
        validate_placement(narrative,plan)
    return True
