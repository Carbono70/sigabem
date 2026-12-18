"""Explicit, opt-in prose rules; never remove a maneuver or a vehicle warning."""
import copy
import math
import string
from .config import ConfigurationError

EXAMPLE = {
    'enabled': True,
    'brief_gap_under_m': 1.0,
    'single_step_max_span_m': 2.0,
    'first_junction': 'até a bifurcação',
    'new_junction': 'até encontrar uma nova bifurcação',
    'last_junction_turn': 'Você está na última bifurcação. {action} e siga {until}.',
    'until_step_marked': 'até o degrau sinalizado com blocos de alerta',
    'until_step_unmarked': 'até o degrau sem sinalização de alerta',
    'until_step_unknown_warning': 'até o degrau; sua sinalização de alerta não foi confirmada',
    'step_passage_marked': 'Prossiga com atenção ao degrau sinalizado.',
    'step_passage_unmarked': 'Prossiga com atenção ao degrau sem sinalização de alerta.',
    'step_passage_unknown_warning': 'Prossiga com atenção ao degrau. Sua sinalização de alerta não foi confirmada.',
    'after_step': 'Após o degrau, você reencontrará o piso tátil.',
    'brief_approach': 'Há uma breve interrupção do piso tátil à frente.',
    'brief_passage': 'Prossiga por essa breve interrupção até reencontrar o piso tátil.',
    'confirm_step': 'Me avise quando chegar ao degrau.',
    'confirm_resume': 'Me avise quando reencontrar o piso tátil.',
}
COMMENTS = {
    'enabled': ('Valores: true ativa a redação concisa; false preserva a redação anterior.',),
    'brief_gap_under_m': ('Metros reais, antes do arredondamento; intervalo (0, 1]. Padrão 1.',
                          'Somente abaixo deste limite, em linha reta e sem risco de veículos, omitir a distância numérica.'),
    'single_step_max_span_m': ('Metros reais; intervalo (0, 2]. Padrão 2 para tolerar a resolução cartográfica.',
                             'Omitir metros apenas se todo o intervalo for um único degrau, com alerta confirmado nos dois extremos e piso tátil imediatamente antes/depois.',
                             'Não altera geometria, comprimento, custos ou confirmação. Outros riscos e manobras permanecem.'),
}


def settings(document):
    value = document.get('guidance', {}).get('concise_landmarks')
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != set(EXAMPLE) or type(value['enabled']) is not bool:
        raise ConfigurationError('guidance.concise_landmarks: catálogo completo obrigatório')
    if document.get('guidance', {}).get('narration_style') != 'landmark_sections':
        raise ConfigurationError('Redação concisa exige narração por referências')
    for key, maximum in (('brief_gap_under_m', 1), ('single_step_max_span_m', 2)):
        number = value[key]
        if type(number) not in (int, float) or not math.isfinite(number) or not 0 < number <= maximum:
            raise ConfigurationError('Limite de redação concisa inválido: ' + key)
    for key in set(EXAMPLE) - {'enabled', 'brief_gap_under_m', 'single_step_max_span_m'}:
        text = value[key]
        if not isinstance(text, str) or not text.strip() or len(text) > 1000:
            raise ConfigurationError('Frase concisa inválida: ' + key)
        try:
            fields = set()
            for _, name, spec, conversion in string.Formatter().parse(text):
                if name is not None:
                    if spec or conversion:
                        raise ValueError()
                    fields.add(name)
        except ValueError as error:
            raise ConfigurationError('Formato de frase concisa inválido: ' + key) from error
        if fields != ({'action', 'until'} if key == 'last_junction_turn' else set()):
            raise ConfigurationError('Variáveis de frase concisa inválidas: ' + key)
    return copy.deepcopy(value) if value['enabled'] else None


def step_spans(route, parameters):
    """Only a whole, isolated and signalled step can replace metric narration."""
    if not parameters:
        return {}
    moves = [a for s in route['sections'] for a in s['actions'] if a['kind'] == 'traverse']
    moves.sort(key=lambda a: a['start_offset'])
    facts = route.get('concise_landmark_context', {}).get('single_steps', [])
    found = {}
    for fact in facts:
        index = next((i for i, a in enumerate(moves) if a['start_offset'] == fact['offset']), None)
        if index is None or index == 0 or index == len(moves) - 1:
            continue
        action = moves[index]
        # A larger non-tactile run, a turn or another segment must not be hidden.
        section = next(s for s in route['sections'] if action in s['actions'])
        turns = [a for a in section['actions'] if a['kind'] == 'turn']
        straight = all(a.get('classification') == 'straight' and a.get('geometry', {}).get('status') == 'geometric_draft' for a in turns)
        if (action['segment_ids'] != [fact['segment_id']] or action['mode'] != 'metric_guidance'
            or moves[index-1]['mode'] != 'tactile_follow' or moves[index+1]['mode'] != 'tactile_follow'
            or action['length_m'] > parameters['single_step_max_span_m'] or not straight
            or fact['warning_a'] is not True or fact['warning_b'] is not True
            or fact['vehicle_crossing'] is not False or fact['vehicle_shared_circulation'] is True):
            continue
        found[fact['offset']] = {'action_id': action['id'], 'end_offset': action['end_offset'], 'fact': copy.deepcopy(fact)}
    return found


def brief_spans(route, parameters):
    if not parameters:
        return {}
    moves = sorted([a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse'],key=lambda a:a['start_offset'])
    result={};i=0
    while i<len(moves):
        if moves[i]['mode']!='metric_guidance':
            i+=1;continue
        first=i
        while i<len(moves) and moves[i]['mode']=='metric_guidance':i+=1
        span=moves[first:i];start=span[0]['start_offset'];end=span[-1]['end_offset']
        if first==0 or i==len(moves) or sum(a['length_m'] for a in span)>=parameters['brief_gap_under_m']:continue
        risks=[w for s in route['sections'] for w in s['warning_clips'] if start<=w['event']['offset']<end and w['event']['condition'] not in ('non_tactile','tactile_resume')]
        turns=[t for t in route['transitions'] if start<=t['offset']<end]
        if risks or any(t['classification']!='straight' or t['status']!='geometric_draft' for t in turns):continue
        proof=route.get('narration_geometry',{}).get('segments',[])[start:end]
        headings=[]
        if len(proof)!=end-start or any(not item['points'] for item in proof):continue
        for item in proof:
            for a,b in zip(item['points'],item['points'][1:]):
                dx=(b[0]-a[0])*math.cos(math.radians((a[1]+b[1])/2));dy=b[1]-a[1]
                if dx or dy:headings.append(math.degrees(math.atan2(dy,dx)))
        if headings and all(abs((h-headings[0]+180)%360-180)<=15 for h in headings):result[start]=end
    return result
