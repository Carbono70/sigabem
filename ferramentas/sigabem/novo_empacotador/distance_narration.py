"""Calculated draft instructions: distance anchors without invented landmarks."""
import copy
import math
from .config import ConfigurationError


def scope(document):
    value=document.get('guidance',{}).get('distance_scope','all_movements')
    if value not in ('all_movements','non_tactile_only'):
        raise ConfigurationError('guidance.distance_scope: all_movements ou non_tactile_only')
    return value


def settings(document):
    guidance=document.get('guidance',{})
    if not isinstance(guidance,dict):raise ConfigurationError('guidance deve ser uma tabela')
    scope(document)
    value=guidance.get('distance_rounding')
    if value is None:return None
    if (not isinstance(value,dict) or set(value)!={'step_m','threshold_m'}
        or type(value['step_m']) is not int or value['step_m'] not in (1,3,5)
        or type(value['threshold_m']) is not int or not 2*value['step_m']<=value['threshold_m']<=100):
        raise ConfigurationError('guidance.distance_rounding: step_m = 1, 3 ou 5; threshold_m inteiro entre 2*step_m e 100')
    return copy.deepcopy(value)


def rounded(value,parameters):
    if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ConfigurationError('Distância calculada deve ser positiva e finita')
    step=parameters['step_m'] if value>=parameters['threshold_m'] else 1
    result=value if value<1 else max(1,math.floor(value/step+.5)*step)
    return result,{'actual_length_m':value,'rounded_length_m':result,'rounding_step_m':step,
                   'threshold_m':parameters['threshold_m'],'small_distances_step_m':1,
                   'method':'nearest-step-half-up/1','physical_measurement_confirmed':False}


def calculated(action,section,movements,narrated,document,composer,say_distance):
    if action['kind']=='traverse' and action['mode']=='tactile_follow' and scope(document)=='non_tactile_only':
        clip=composer.expression('tactile_follow',{},context={'relation':'movement','crosses_mandatory_checkpoint':False})
        return 'tactile_follow_movement',clip['text'],{'clip':clip,'action_id':action['id'],
            'oriented_segments':copy.deepcopy(action['oriented_segments']),
            'source':'frozen_map_tactile_path','distance_scope':'non_tactile_only','distance_narrated':False}
    if document.get('preparation',{}).get('allow_metric_guidance') is not True:return None
    parameters=settings(document)
    if parameters is None:return None
    if action['kind']=='traverse':
        if action['mode']!='tactile_follow':return None
        amount,evidence=rounded(action['length_m'],parameters)
        clip=composer.expression('tactile_distance',{'distance':say_distance(amount)},
                                context={'relation':'movement','crosses_mandatory_checkpoint':False})
        evidence.update(clip=clip,action_id=action['id'],oriented_segments=copy.deepcopy(action['oriented_segments']),
                        length_sources=copy.deepcopy(action['length_sources']),source='frozen_map_tactile_path')
        return 'tactile_metric_movement',clip['text'],evidence
    if action['kind']!='turn' or action['classification'] not in ('left','right','straight'):return None
    expected={'left':'vire à esquerda','right':'vire à direita','straight':'siga em frente'}[action['classification']]
    if action.get('canonical_action')!=expected or action.get('geometry',{}).get('status')!='geometric_draft':return None
    anchors=[a for a in movements if a['end_offset']==action['offset'] and a['end_node']==action['node_id']
             and a['oriented_segments'][-1]=={'segment_id':action['incoming_segment_id'],'direction':action['incoming_direction']}]
    if len(anchors)!=1 or anchors[0]['id'] not in narrated:return None
    initial=section['actions'][0]['id']==action['id']
    name='turn_at_section_start' if initial else 'turn_after_distance'
    clip=composer.expression(name,{'action':expected},context={'relation':'checkpoint_start' if initial else 'after_distance','crosses_mandatory_checkpoint':False})
    return 'distance_anchored_turn',clip['text'],{'clip':clip,'source':'frozen_map_turn_geometry',
        'geometry':copy.deepcopy(action['geometry']),'incoming_movement_id':anchors[0]['id'],
        'incoming_oriented_segment':copy.deepcopy(anchors[0]['oriented_segments'][-1]),
        'node_id':action['node_id'],'checkpoint_between':initial,'physical_reference_invented':False,
        'physical_measurement_confirmed':False}
