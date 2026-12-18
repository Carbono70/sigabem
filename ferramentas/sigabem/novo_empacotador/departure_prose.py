"""Keep sourced departure prose separate from an unspoken heading review."""
from .config import ConfigurationError
from .scripting import text_hash


def unspoken_orientation_events(story, route):
    """Identify only empty heading-review markers backed by selected exit prose.

    The marker remains a blocking requirement in adaptation/9. It is not an
    instruction, never supplies a heading, and cannot cover a movement action.
    Draft prose is still draft: this function does not change any approval.
    """
    inventory={e['entity_id']:e for e in route['native_texts']['inventory']
        if e.get('selected') and not e.get('issues') and e.get('purpose')=='exit_guidance'}
    prose=[]
    for event in story['events']:
        if event['stage']!='before_route' or event['kind']!='native_text':continue
        evidence=event.get('evidence',{});entry=inventory.get(evidence.get('entity_id'))
        if not entry or evidence.get('purpose')!='exit_guidance':continue
        text=event.get('text');record=entry['record']
        if (not isinstance(text,str) or not text.strip() or text!=record.get('text')
            or text_hash(text)!=entry.get('text_hash') or evidence.get('text_hash')!=entry['text_hash']
            or evidence.get('entity_revision')!=entry.get('entity_revision')
            or evidence.get('text_revision')!=entry.get('text_revision')):
            raise ConfigurationError('Prosa de saída diverge da seleção nativa congelada')
        prose.append(event['id'])
    if not prose:return {}
    result={}
    origin=route['sections'][0]['start_node']
    for event in story['events']:
        if event['kind']!='initial_orientation_pending':continue
        if (event['stage']!='before_route' or event.get('text') is not None
            or event.get('section_id') is not None or event.get('action_ids')
            or event.get('evidence',{}).get('node_id')!=origin):
            raise ConfigurationError('Pendência inicial não pode substituir uma instrução ou ação')
        result[event['id']]={'origin_node':origin,'exit_prose_event_ids':list(prose)}
    return result
