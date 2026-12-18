"""Locate an instruction's start without splitting its prose or adding facts."""
def movement_start(route,event,actions):
    if event['stage']!='section_movement' or event['kind']=='warning':return None
    offset=event.get('offset');path=route['oriented_segments']
    if type(offset) is not int or not 0<=offset<len(path):return None
    referenced=[actions[aid] for aid in event['action_ids']]
    starts=[a for a in referenced if a['kind']=='traverse' and a['start_offset']==offset]
    if len(starts)!=1 or not referenced:return None
    if min(a.get('offset',a.get('start_offset')) for a in referenced)!=offset:return None
    action=starts[0];step=path[offset]
    if action['oriented_segments']!=path[offset:action['end_offset']] or not action['segment_ids'] or action['segment_ids'][0]!=step['segment_id']:return None
    return {'segment_id':step['segment_id'],'direction':step['direction'],
        'fraction':0 if step['direction']=='forward' else 1,'path_offset':offset,
        'source_action_id':action['id'],'source_event_id':event['id']}


def matches_start(instruction,step,offset,actions):
    anchor=instruction.get('start_anchor')
    if not isinstance(anchor,dict):return False
    aid=anchor.get('source_action_id');action=actions.get(aid)
    return (anchor.get('segment_id')==step['segment_id'] and anchor.get('direction')==step['direction']
        and type(anchor.get('fraction')) in (int,float) and anchor['fraction']==(0 if step['direction']=='forward' else 1)
        and type(anchor.get('path_offset')) is int and anchor['path_offset']==offset
        and anchor.get('source_event_id')==instruction['source_event_id'] and aid in instruction['source_action_ids']
        and action is not None and action['kind']=='traverse' and action['start_offset']==offset
        and action['oriented_segments'][0]==step)
