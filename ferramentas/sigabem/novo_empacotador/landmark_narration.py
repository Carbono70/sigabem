"""Reference-led prose: follow the tactile path, speak decisions at landmarks."""
import copy
import string
from .config import ConfigurationError,digest
from .scripting import text_hash

PHRASES={
 'depart_tactile':{'origin','until'},'follow':{'until'},
 'junction_turn':{'action','until'},'junction_straight':{'until'},
 'next_junction_turn':{'action','until'},'next_junction_straight':{'until'},
 'ramp_up':{'until'},'ramp_down':{'until'},'ramp_unknown':{'until'},
 'after_ramp':{'until'},'after_resume':{'until'},
 'metric':{'distance','until'},'plain_turn':{'action'},
 'confirm':set(),'confirm_destination':set(),
 'until_junction':set(),'until_ramp_start':set(),'until_ramp_end':set(),
 'until_stairs_start':set(),'until_stairs_end':set(),
 'until_tactile_end':set(),'until_tactile_resume':set(),
 'until_crossing_start':set(),'until_crossing_end':set(),
 'until_destination':{'destination'},
}

# Explicit configuration preset. The compositor never falls back to this table:
# selected phrases must be present in the frozen configuration.
EXAMPLE_PHRASES={
 'depart_tactile':'Parta {origin} e siga pelo piso tátil {until}.',
 'follow':'Siga {until}.',
 'junction_turn':'Na bifurcação, {action} e siga {until}.',
 'junction_straight':'Na bifurcação, siga em frente {until}.',
 'next_junction_turn':'Nessa bifurcação, {action} e siga {until}.',
 'next_junction_straight':'Nessa bifurcação, siga em frente {until}.',
 'ramp_up':'Suba a rampa {until}.','ramp_down':'Desça a rampa {until}.',
 'ramp_unknown':'Siga pela rampa {until}.','after_ramp':'Ao sair da rampa, siga {until}.',
 'after_resume':'Ao reencontrar o piso tátil, siga {until}.',
 'metric':'Prossiga por {distance} {until}.','plain_turn':'{action}.',
 'confirm':'Me avise quando chegar.','confirm_destination':'Chegou à entrada do destino? Confirme pelo botão.',
 'until_junction':'até a próxima bifurcação','until_ramp_start':'até o início da rampa',
 'until_ramp_end':'até o final da rampa','until_stairs_start':'até o início da escada',
 'until_stairs_end':'até o final da escada','until_tactile_end':'até a interrupção do caminho tátil',
 'until_tactile_resume':'até reencontrar o piso tátil','until_crossing_start':'até o início da travessia',
 'until_crossing_end':'até o final da travessia','until_destination':'até a {destination}',
}


def settings(document):
    guidance=document.get('guidance',{})
    if not isinstance(guidance,dict):raise ConfigurationError('guidance deve ser uma tabela')
    style=guidance.get('narration_style','segment_actions')
    if style not in ('segment_actions','landmark_sections'):raise ConfigurationError('guidance.narration_style: segment_actions ou landmark_sections')
    if style!='landmark_sections':return None
    if document.get('sections',{}).get('strategy')!='landmarks':raise ConfigurationError('Narração por referências exige sections.strategy=landmarks')
    value=guidance.get('landmark_phrases')
    if not isinstance(value,dict) or set(value)!=set(PHRASES):raise ConfigurationError('guidance.landmark_phrases: catálogo completo de frases por referência obrigatório')
    for key,variables in PHRASES.items():
        text=value[key]
        if not isinstance(text,str) or not text.strip() or len(text)>1000:raise ConfigurationError('Frase por referência inválida: '+key)
        try:
            fields=set()
            for _,name,spec,conversion in string.Formatter().parse(text):
                if name is not None:
                    if spec or conversion:raise ValueError()
                    fields.add(name)
        except ValueError as error:raise ConfigurationError('Formato de frase inválido: '+key) from error
        if fields!=variables:raise ConfigurationError('Variáveis inválidas na frase: '+key)
    return copy.deepcopy(value)


def _lower(text):return text[0].lower()+text[1:] if text else text
def _sentence(text):return text[0].upper()+text[1:] if text else text


def compose(candidate,plan,*,method_version='narrative/6'):
    from .narrative import compose_narrative,spoken_distance,validate_narrative
    from .distance_narration import settings as rounding_settings,rounded
    document=candidate['package']['configuration']['effective']['configuration'];phrases=settings(document)
    if phrases is None:raise ConfigurationError('Configure a composição por referências para narrative/6')
    if plan.get('routes') is None:raise ConfigurationError('Plano de ações ausente')
    from .concise_landmarks import settings as concise_settings, step_spans, brief_spans
    concise=concise_settings(document)
    result=compose_narrative(candidate,plan,method_version='narrative/5')
    result['method_version']=method_version
    from .metric_continuity import settings as metric_settings, runs as metric_runs
    continuity=metric_settings(document) if method_version in ('narrative/7','narrative/8') else None
    planned={r['route_id']:r for r in plan['routes']}
    def phrase(key,**values):return phrases[key].format(**values)
    for story in result['routes']:
        route=planned[story['route_id']];old=story['events'];events=[];pending=copy.deepcopy(story['pending'])
        context=route.get('landmark_context')
        if not context:raise ConfigurationError('Plano não contém o contexto nativo de referências')
        steps=step_spans(route,concise)
        brief=brief_spans(route,concise)
        step_conditions={clip['event']['offset']:clip['event']['condition'].removeprefix('single_step_')
            for section in route['sections'] for clip in section['warning_clips']
            if clip['event']['condition'].startswith('single_step_')}
        origin=context['origin_name'] or '';destination=_lower(context['destination_name'] or '')
        departure=('da '+_lower(origin)) if origin.lower().startswith('entrada ') else ('de '+origin)
        def until(marker):
            if concise and marker and marker['offset'] in step_conditions and 'stairs_start' in marker['features']:
                return concise['until_step_'+step_conditions[marker['offset']]]
            if marker and marker['kind']=='destination' and not destination:return None
            return phrase('until_'+marker['kind'],**({'destination':destination} if marker['kind']=='destination' else {})) if marker else None
        def emit(kind,text,section,offset,actions,evidence):
            events.append({'kind':kind,'text':text,'text_sha256':text_hash(text) if text else None,
              'stage':'await_checkpoint_confirmation' if kind in ('checkpoint_reference','checkpoint_pending') else 'section_movement',
              'section_id':section['section_id'],'offset':offset,'action_ids':[a['id'] for a in actions],
              'evidence':evidence,'status':'requires_review','operational':False})
        for event in old:
            if event['stage']!='before_route':continue
            if event['kind']=='initial_orientation_pending' and context['origin_tactile_arms']==1 and origin:
                pending.append({'code':'native_departure_anchor_requires_review','node_id':context['origin_node'],'basis':'unique_native_tactile_connection'})
                continue
            events.append(copy.deepcopy(event))
        for section in route['sections']:
            sid=section['section_id'];actions=section['actions']
            start=min(a.get('offset',a.get('start_offset')) for a in actions)
            end=max(a.get('end_offset',a.get('offset')) for a in actions)
            marks={m['offset']:m for m in section.get('landmarks',[])}
            previous=[e for e in old if e['section_id']==sid]
            notices=[e for e in previous if e['kind'] in ('warning','arrival_approach','tactile_gap_approach')]
            integrated=[]
            if concise:
                revised=[]
                for notice in notices:
                    item=copy.deepcopy(notice);gap=item['evidence'] if item['kind']=='tactile_gap_approach' else None
                    if gap and gap.get('start_offset') in steps:
                        integrated.append(item);continue
                    if gap and gap.get('straight') and gap['length_m']<concise['brief_gap_under_m'] and not gap.get('vehicle_contexts'):
                        item['text']=concise['brief_approach'];item['text_sha256']=text_hash(item['text'])
                        item['evidence']['concise_distance_omission']='brief_straight_gap_without_vehicle_context'
                    condition=item['evidence'].get('clip',{}).get('event',{}).get('condition')
                    if start in steps and condition=='non_tactile':
                        integrated.append(item);continue
                    if start in steps and condition and condition.startswith('single_step_'):
                        item['text']=concise['step_passage_'+condition.removeprefix('single_step_')];item['text_sha256']=text_hash(item['text'])
                    revised.append(item)
                notices=revised
            # A notice must precede the composite that contains its risk. Native
            # physical offsets remain evidence; nothing moves a confirmation.
            for notice in notices:
                copied=copy.deepcopy(notice)
                if copied.get('offset',start)>start:
                    copied['evidence']['composite_anticipation']={'physical_offset':copied['offset'],'presentation_offset':start,'requires_review':True}
                events.append(copied)
            targets=sorted(set(p for p in marks if start<p<=end)|{end})
            cursor=start
            for target in targets:
                covered=[a for a in actions if cursor<=a.get('offset',a.get('start_offset'))<target]
                moves=[a for a in covered if a['kind']=='traverse']
                if not moves:continue
                if method_version=='narrative/8':
                    from .manual_landmark_commands import preserve
                    manual=preserve(previous,covered,cursor,target)
                    if manual is not None:
                        events.extend(manual)
                        cursor=target
                        continue
                marker=marks.get(target);begin=marks.get(cursor);goal=until(marker)
                if concise and marker and marker['kind']=='junction':
                    if cursor==0:goal=concise['first_junction']
                    elif cursor>start:goal=concise['new_junction']
                text=None;implicit=[];metric_evidence=[];entry_turn=None
                reliable_turns=all(a.get('classification') in ('left','right','straight') and a.get('geometry',{}).get('status')=='geometric_draft' for a in covered if a['kind']=='turn')
                if goal and all(a['mode']=='tactile_follow' for a in moves) and reliable_turns:
                    turn=next((a for a in covered if a['kind']=='turn' and a['offset']==cursor),None)
                    implicit=[a['id'] for a in covered if a['kind']=='turn']
                    if cursor==0:
                        if context['origin_tactile_arms']==1 and origin:text=phrase('depart_tactile',origin=departure,until=goal)
                    elif method_version in ('narrative/7','narrative/8') and begin and begin['kind']=='tactile_resume':
                        text=phrase('after_resume',until=goal)
                        if 'ramp_start' in begin['features']:
                            slope=moves[0]['slope'];key='ramp_up' if slope=='up' else 'ramp_down' if slope=='down' else 'ramp_unknown'
                            text=phrase(key,until=goal)
                        elif 'ramp_end' in begin['features']:text=phrase('after_ramp',until=goal)
                        if turn:
                            implicit.remove(turn['id']);entry_turn=turn['id']
                            if turn['classification'] in ('left','right'):
                                continuation=text if any(f in begin['features'] for f in ('ramp_start','ramp_end')) else phrase('follow',until=goal)
                                text=_sentence(phrase('plain_turn',action=turn['canonical_action']))+' '+continuation
                    elif begin and begin['junction']['is_junction']:
                        if turn and turn['geometry'].get('status')=='geometric_draft' and turn.get('classification') in ('left','right','straight'):
                            prefix='next_junction_' if cursor>start else 'junction_'
                            text=phrase(prefix+'straight',until=goal) if turn['classification']=='straight' else phrase(prefix+'turn',action=turn['canonical_action'],until=goal)
                            if concise and marker['kind']=='destination' and cursor==start and turn['classification'] in ('left','right'):
                                text=concise['last_junction_turn'].format(action=_sentence(turn['canonical_action']),until=goal)
                            implicit.remove(turn['id'])
                    elif begin and 'ramp_start' in begin['features']:
                        slope=moves[0]['slope'];key='ramp_up' if slope=='up' else 'ramp_down' if slope=='down' else 'ramp_unknown'
                        text=phrase(key,until=goal)
                    elif begin and 'ramp_end' in begin['features']:text=phrase('after_ramp',until=goal)
                    elif begin and begin['kind']=='tactile_resume':text=phrase('after_resume',until=goal)
                    else:text=phrase('follow',until=goal)
                elif goal and all(a['mode']=='metric_guidance' for a in moves):
                    parts=[];valid=True
                    stops=set(marks)|{clip['event']['offset'] for clip in section['warning_clips']}
                    units=metric_runs(covered,route.get('metric_continuity_context',{}),continuity,stops) if continuity else None
                    render=[unit['action'] if unit['kind']=='turn' else {**unit['actions'][0],'length_m':unit['length_m']} for unit in units] if units is not None else covered
                    final_move=next(a for a in reversed(render) if a['kind']=='traverse')
                    for action in render:
                        if action['kind']=='turn':
                            if not action.get('canonical_action'):valid=False;break
                            parts.append(_sentence(phrase('plain_turn',action=action['canonical_action'])))
                        else:
                            amount=action['length_m'];parameters=rounding_settings(document)
                            if parameters:amount,_=rounded(amount,parameters)
                            parts.append(phrase('metric',distance=spoken_distance(amount),until=goal if action is final_move else '').replace(' .','.'))
                    if units is not None:
                        metric_evidence=[{'action_ids':[a['id'] for a in unit['actions']],
                            'technical_straight_action_ids':unit['technical_straight_action_ids'],
                            'length_m_before_rounding':unit['length_m']} for unit in units if unit['kind']=='traverse']
                    if valid:text=' '.join(parts)
                    if concise and valid and cursor in steps and target==steps[cursor]['end_offset'] and len(moves)==1:
                        text=concise['after_step']
                    elif concise and valid and marker and marker['kind']=='tactile_resume' and brief.get(cursor)==target:
                        text=concise['brief_passage']
                evidence={'landmark_start':copy.deepcopy(begin),'landmark_end':copy.deepcopy(marker),
                    'implicit_tactile_bend_action_ids':implicit,'source_event_ids':[e['id'] for e in previous if set(e['action_ids'])&{a['id'] for a in covered}],
                    'physical_approval_granted':False,'method':'landmark_composition/2' if concise else 'landmark_composition/1'}
                if method_version in ('narrative/7','narrative/8'):
                    evidence.update(method='landmark_composition/3',metric_runs=metric_evidence,
                        metric_continuity_settings=copy.deepcopy(continuity),tactile_entry_turn_action_id=entry_turn)
                if concise:
                    evidence['concise_settings']=copy.deepcopy(concise)
                    evidence['integrated_notices']=copy.deepcopy(integrated)
                    if cursor in steps:evidence['single_step_span']=copy.deepcopy(steps[cursor])
                emit('landmark_guidance' if text else 'unresolved_action',text,section,cursor,covered,evidence)
                if not text:pending.append({'code':'landmark_instruction_unresolved','section_id':sid,'start_offset':cursor,'end_offset':target})
                cursor=target
            endpoint=marks.get(end)
            if endpoint:
                closing=phrase('confirm_destination' if endpoint['kind']=='destination' else 'confirm')
                if concise and end in step_conditions and 'stairs_start' in endpoint['features']:closing=concise['confirm_step']
                elif concise and endpoint['kind']=='tactile_resume':closing=concise['confirm_resume']
                emit('checkpoint_reference',closing,section,end,[],{'landmark':copy.deepcopy(endpoint),'physical_approval_granted':False})
            else:
                prior=next(e for e in previous if e['kind'] in ('checkpoint_pending','checkpoint_reference'))
                events.append(copy.deepcopy(prior))
        events.extend(copy.deepcopy(e) for e in old if e['stage'] in ('after_final_checkpoint_confirmation','after_arrival_guidance'))
        compact=[]
        for event in events:
            if (compact and event['kind']=='landmark_guidance' and event['text']
                and compact[-1]['kind']=='landmark_guidance' and compact[-1]['section_id']==event['section_id'] and compact[-1]['text']):
                previous=compact[-1];previous['text']+=' '+event['text'];previous['text_sha256']=text_hash(previous['text'])
                previous['action_ids'].extend(event['action_ids'])
                previous['evidence'].setdefault('following_spans',[]).append(event['evidence'])
            else:compact.append(event)
        events=compact
        for index,event in enumerate(events,1):
            event['index']=index
            event['id']='narrative-'+digest({'route_id':story['route_id'],'event':{k:v for k,v in event.items() if k!='id'}})[:24]
        story['events']=events;story['pending']=pending
    validate_narrative(result,plan,candidate)
    return result
