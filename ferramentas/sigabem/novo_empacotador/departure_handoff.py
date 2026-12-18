"""Explicit, source-pinned draft handoff of one initial movement to native prose."""
import copy
from datetime import datetime
from .config import ConfigurationError,digest
from .reviewing import departure_context
from .scripting import Composer

FORMAT='sigabem.departure-handoff/1'
FIELDS={'format','route_id','departure_token','text_id','text_revision','text_hash',
        'convergence_node_id','covered_action_ids','incoming_oriented_segment','actor','reason','created_at'}


def validate(plan,bindings):
    if not isinstance(bindings,list) or not bindings:raise ConfigurationError('Informe vinculações explícitas de preparação/partida')
    result={}
    for binding in bindings:
        if not isinstance(binding,dict) or set(binding)!=FIELDS or binding['format']!=FORMAT:
            raise ConfigurationError('Contrato de passagem da preparação inválido')
        route=next((r for r in plan['routes'] if r['route_id']==binding['route_id']),None)
        if not route or route['route_id'] in result:raise ConfigurationError('Partida alheia ou repetida')
        if 'initial_orientation' in route:raise ConfigurationError('Resolver orientação inicial existente antes da passagem')
        if binding['departure_token']!=departure_context(route)['token']:raise ConfigurationError('Contexto de partida alterado')
        for field in ('actor','reason','created_at'):
            if not isinstance(binding[field],str) or not binding[field].strip():raise ConfigurationError('Autoria, motivo e data obrigatórios')
        try:
            timestamp=datetime.fromisoformat(binding['created_at'])
            if timestamp.utcoffset() is None:raise ValueError()
        except (ValueError,TypeError):raise ConfigurationError('Data da vinculação exige fuso')
        section=route['sections'][0];first=section['actions'][0]
        if first['kind']!='traverse' or binding['covered_action_ids']!=[first['id']]:
            raise ConfigurationError('Este contrato cobre apenas o primeiro deslocamento completo')
        if first['end_node']!=binding['convergence_node_id'] or first['oriented_segments'][-1]!=binding['incoming_oriented_segment']:
            raise ConfigurationError('Nó ou sentido de convergência difere do deslocamento')
        if any(first['id'] in c['action_ids'] for c in section['action_clips']):raise ConfigurationError('Deslocamento já possui composição/ajuste; resolver conflito')
        if any(c['event']['offset']<first['end_offset'] for c in section['warning_clips']):
            raise ConfigurationError('Avisos no prefixo exigem tratamento explícito antes da passagem')
        if len(section['actions'])<2 or section['actions'][1]['kind']!='turn':raise ConfigurationError('Convergência exige manobra seguinte no mesmo trecho')
        turn=section['actions'][1]
        if (turn['node_id']!=first['end_node'] or turn['offset']!=first['end_offset']
            or turn['incoming_segment_id']!=binding['incoming_oriented_segment']['segment_id']
            or turn['incoming_direction']!=binding['incoming_oriented_segment']['direction']
            or turn['classification'] not in ('left','right','straight') or turn['geometry']['status']!='geometric_draft'):
            raise ConfigurationError('Manobra seguinte não está ancorada na chegada da preparação')
        texts=[t for t in route['native_texts']['inventory'] if t['selected'] and t['purpose']=='exit_guidance' and t['scope']=='access' and t['entity_id']==binding['text_id']]
        if len(texts)!=1:raise ConfigurationError('Texto de saída não é a seleção explícita deste acesso')
        text=texts[0]
        if (text['issues'] or text['text_hash']!=binding['text_hash'] or text['text_revision']!=binding['text_revision']
            or text['record'].get('review_status')!='approved'
            or text['record'].get('fact_check_status') not in ('confirmed','not_applicable')
            or not text['record'].get('reviewed_by') or not text['record'].get('reviewed_at')):
            raise ConfigurationError('Texto alterado, inelegível ou não aprovado')
        result[route['route_id']]={'binding':copy.deepcopy(binding),'movement':first,'turn':turn,'text':text}
    return result


def compose(candidate,plan,bindings):
    from .narrative import compose_narrative,validate_narrative
    checked=validate(plan,bindings)
    result=compose_narrative(candidate,plan,method_version='narrative/3')
    result['method_version']='narrative/4';result['departure_handoffs']=copy.deepcopy(bindings)
    document=candidate['package']['configuration']['effective']['configuration']
    for route in result['routes']:
        handoff=checked.get(route['route_id'])
        if not handoff:continue
        binding=handoff['binding'];aid=handoff['movement']['id'];turn=handoff['turn']
        consumed=[e for e in route['events'] if aid in e['action_ids']]
        native=[e for e in route['events'] if e['kind']=='native_text' and e['stage']=='before_route' and e['evidence'].get('entity_id')==binding['text_id']]
        if len(consumed)!=1 or consumed[0]['action_ids']!=[aid] or len(native)!=1:
            raise ConfigurationError('Cobertura da preparação conflita com os eventos narrativos')
        native[0]['action_ids']=[aid];native[0]['evidence']['departure_handoff']=copy.deepcopy(binding)
        route['events']=[e for e in route['events'] if e is not consumed[0] and e['kind']!='initial_orientation_pending']
        next_events=[e for e in route['events'] if turn['id'] in e['action_ids']]
        if len(next_events)!=1 or next_events[0]['kind']!='distance_anchored_turn' or next_events[0]['action_ids']!=[turn['id']]:
            raise ConfigurationError('Manobra após preparação exige expressão individual calculada')
        clip=Composer(document['editorial'],route['route_id']).expression('turn_at_section_start',{'action':turn['canonical_action']},context={'relation':'checkpoint_start','crosses_mandatory_checkpoint':False})
        next_events[0]['text']=clip['text'];next_events[0]['evidence'].update(clip=clip,departure_handoff=copy.deepcopy(binding),checkpoint_between=False)
        route['pending']=[p for p in route['pending'] if p['code']!='initial_user_orientation_requires_review' and p.get('action_id')!=aid]
        route['pending'].append({'code':'departure_handoff_requires_editorial_and_field_review','binding_sha256':digest(binding)})
        from .scripting import text_hash
        for index,event in enumerate(route['events'],1):
            event['index']=index;event['text_sha256']=text_hash(event['text']) if event['text'] else None
            event.pop('id',None);event['id']='narrative-'+digest({'route_id':route['route_id'],'event':event})[:24]
    validate_narrative(result,plan,candidate)
    return result
