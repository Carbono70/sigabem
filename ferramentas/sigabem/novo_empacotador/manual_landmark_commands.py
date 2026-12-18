"""Preserve explicit command wording within a native landmark interval."""
import copy
from .config import ConfigurationError


def preserve(previous, actions, start, end):
    edited=[a for a in actions if a.get('manual_override')]
    if not edited:return None
    wanted={a['id'] for a in actions}
    selected=[event for event in previous if wanted.intersection(event['action_ids'])]
    covered=[]
    for event in selected:
        if (not set(event['action_ids'])<=wanted or event.get('offset') is None
            or not start<=event['offset']<end or event['stage']!='section_movement'):
            raise ConfigurationError('Ajuste manual cruza um marco ou ponto de apresentação; revise os limites do trecho')
        covered.extend(event['action_ids'])
    if len(covered)!=len(set(covered)) or set(covered)!=wanted:
        raise ConfigurationError('Ajuste manual deve conservar a cobertura exata das ações do intervalo')
    result=copy.deepcopy(selected)
    for event in result:
        event['evidence']['manual_landmark_commands']={
            'method':'manual-landmark-commands/1','start_offset':start,'end_offset':end,
            'manual_action_ids':[a['id'] for a in edited],
            'source_event_id':event['id'],'physical_approval_granted':False}
    return result
