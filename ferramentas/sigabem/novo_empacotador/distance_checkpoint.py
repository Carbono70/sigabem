"""Explicit draft distance checkpoint, distinct from an approved physical landmark."""
import copy
from .config import ConfigurationError,digest
from .distance_narration import settings,rounded,scope

FIELDS={'kind','route_id','section_id','context_token','source_reference','basis','basis_note','reference_name'}
ALLOWED_SOURCE_ISSUES={'physical_reference_review_pending','reference_physical_metadata_pending'}

def context(route,section,source):
    movement=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
    return {'route_id':route['route_id'],'section_id':section['section_id'],'end_node':section['end_node'],
            'last_movement_id':movement['id'],'last_movement_length_m':movement['length_m'],
            'last_movement_oriented_segments':copy.deepcopy(movement['oriented_segments']),
            'source_reference':copy.deepcopy(source)}

def normalize(route,section,change):
    if not isinstance(change,dict) or set(change)!=FIELDS or change['kind']!='distance_checkpoint' or change['basis']!='user_confirmed_no_landmark':
        raise ConfigurationError('Fechamento métrico exige contrato e base explícita de ausência de marco')
    if change['route_id']!=route['route_id'] or change['section_id']!=section['section_id'] or section['section_id']==route['sections'][-1]['section_id']:
        raise ConfigurationError('Fechamento métrico não pode substituir a decisão específica de chegada ao destino')
    source=change['source_reference']
    if not isinstance(source,dict) or set(source)!={'entity_id','entity_revision','source_sha256'}:raise ConfigurationError('Referência-fonte métrica inválida')
    if type(source['entity_revision']) is not int or source['entity_revision']<1:raise ConfigurationError('Revisão da referência-fonte inválida')
    choices=[r for r in section['checkpoint']['native_candidates'] if all(r.get(k)==v for k,v in source.items())]
    if (len(choices)!=1 or choices[0].get('approval_scope')!='topology_and_route_logic'
        or not set(choices[0].get('issues',[]))<=ALLOWED_SOURCE_ISSUES):
        raise ConfigurationError('Fonte de orientação ausente, alterada ou incompatível com o contexto métrico')
    expected=context(route,section,source)
    if change['context_token']!=digest(expected):raise ConfigurationError('Deslocamento, sentido, nó ou fonte métrica mudou')
    for field,limit in (('reference_name',500),('basis_note',2000)):
        if not isinstance(change[field],str) or not change[field].strip() or len(change[field])>limit:raise ConfigurationError('Informe o nome falado e a base documentada do fechamento métrico')
    if change['reference_name'][-1] in '.!?':raise ConfigurationError('Nome da referência sem pontuação final')
    return copy.deepcopy(change)

def materialize(route,section,entry,candidate):
    if not isinstance(entry,dict) or not isinstance(entry.get('change'),dict):raise ConfigurationError('Ajuste métrico sem procedência')
    change=normalize(route,section,entry['change']);document=candidate['package']['configuration']['effective']['configuration']
    if document.get('preparation',{}).get('allow_metric_guidance') is not True:raise ConfigurationError('Orientação métrica não habilitada nesta configuração')
    parameters=settings(document)
    if parameters is None:raise ConfigurationError('Arredondamento métrico não configurado')
    movement=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
    if scope(document)=='non_tactile_only' and movement['mode']=='tactile_follow':
        following=[a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse'
                   and a['start_offset']==movement['end_offset'] and a['start_node']==movement['end_node']]
        if len(following)!=1 or following[0]['mode']!='metric_guidance':
            raise ConfigurationError('Esta configuração não permite fechamento por distância sobre piso tátil, salvo na saída para um deslocamento sem piso tátil')
    if (movement['mode'] not in ('tactile_follow','metric_guidance') or movement.get('manual_override')
        or any(movement['id'] in c['action_ids'] for c in section['action_clips'])):
        raise ConfigurationError('Último deslocamento possui outro comando ou modo não compatível; revisar antes do fechamento métrico')
    amount,evidence=rounded(movement['length_m'],parameters)
    return {'reference_name':change['reference_name'],'basis':change['basis'],'basis_note':change['basis_note'],
            'context':context(route,section,change['source_reference']),'rounding':evidence,
            'adjustment':copy.deepcopy(entry),'status':'draft_requires_review','physical_approval_granted':False,
            'meaning':'Ponto estimado pelo último deslocamento, sem afirmar marco perceptível, medição em campo ou chegada.'}
