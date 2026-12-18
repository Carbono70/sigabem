"""Project explicit preparation coverage into a future operational manifest draft."""
import copy
from .config import ConfigurationError,digest

FEATURE='departure-preparation-coverage-v1'
MIN_APP_VERSION='0.22.0'


def project(record):
    adaptation=record['adaptation']
    if record['sha256']!=digest(adaptation):raise ConfigurationError('Adaptação alterada antes da projeção de partida')
    bindings=adaptation.get('departure_handoffs',[])
    if not bindings:return None
    fields=adaptation['manifest_fields'];entries=[];seen=set()
    routes={r['id']:r for r in fields['routes']};segments={s['id']:s for s in fields['segments']}
    instructions={i['id']:i for i in fields['instructions']}
    for binding in bindings:
        rid=binding['route_id']
        if rid in seen or rid not in routes:raise ConfigurationError('Trajeto de partida alheio ou duplicado')
        seen.add(rid);route=routes[rid];steps=route['oriented_path']
        matches=[i for i,s in enumerate(steps) if s==binding['incoming_oriented_segment']]
        if len(matches)!=1:raise ConfigurationError('Prefixo de partida ambíguo no percurso')
        prefix=steps[:matches[0]+1];last=prefix[-1];segment=segments[last['segment_id']]
        if segment['nodeB' if last['direction']=='forward' else 'nodeA']!=binding['convergence_node_id']:
            raise ConfigurationError('Convergência de partida difere do extremo do segmento')
        story=next(r for r in adaptation['source_events'] if r['route_id']==rid)
        source=[e for e in story['events'] if e['evidence'].get('departure_handoff')==binding and e['kind']=='native_text']
        if len(source)!=1 or source[0]['stage']!='before_route' or source[0]['action_ids']!=binding['covered_action_ids']:
            raise ConfigurationError('Cobertura de partida sem evento nativo único')
        texts=[t for t in fields['navigation_texts']['entries'] if t['target_id']==rid and t['purpose']=='departure_preparation' and source[0]['id'] in t['source_event_ids']]
        if len(texts)!=1 or not texts[0]['text'] or not texts[0]['text_hash']:
            raise ConfigurationError('Preparação de partida incompleta ou ambígua')
        text=texts[0]
        if not route['instruction_ids']:raise ConfigurationError('Partida sem instrução seguinte')
        first=instructions[route['instruction_ids'][0]]
        if set(first['source_action_ids']) & set(binding['covered_action_ids']):raise ConfigurationError('Primeira instrução repete a preparação')
        entry={'route_id':rid,'navigation_text_id':text['id'],'navigation_text_hash':text['text_hash'],
            'source_text_id':binding['text_id'],'source_text_revision':binding['text_revision'],
            'source_text_hash':binding['text_hash'],'source_binding_sha256':digest(binding),
            'covered_action_ids':copy.deepcopy(binding['covered_action_ids']),
            'covered_oriented_segments':copy.deepcopy(prefix),'convergence_node_id':binding['convergence_node_id'],
            'incoming_oriented_segment':copy.deepcopy(last),'first_instruction_id':first['id']}
        entry['id']='departure-coverage-'+digest(entry)[:24];entries.append(entry)
    return {'contract_version':FEATURE,'schema_version':1,'entries':entries}
