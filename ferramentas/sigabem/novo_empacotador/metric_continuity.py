"""Conservative prose grouping; never merge or delete source actions."""
import copy
import math
import re
from .config import ConfigurationError, digest

FIELDS = ('piso', 'estado', 'floor_condition', 'tactile_condition', 'acessivel',
          'slope_direction', 'slope_grade', 'warning_tactile_paving_a',
          'warning_tactile_paving_b', 'flood_prone', 'vehicle_crossing',
          'vehicle_shared_circulation', 'tactile_defect', 'obstacles', 'faixa_pedestre')
HAZARDS = ('rampa', 'escada', 'vehicle_crossing', 'vehicle_shared_circulation',
           'tactile_defect', 'obstacles', 'flood_prone', 'faixa_pedestre')
COMMENTS = {
    'enabled': ('Valores: true agrupa somente divisões técnicas comprovadas; false mantém a redação anterior.',
                'Não altera ações, trajetos, riscos, referências, confirmações ou aprovações.'),
    'collinear_tolerance_degrees': ('Número finito entre 0 e 1 grau, inclusive. Padrão 1.',
                                   'Limita a variação de direção de cada junção e do grupo inteiro; não é critério de escolha de rota.'),
}

def settings(document):
    value = document.get('guidance', {}).get('metric_continuity')
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'enabled', 'collinear_tolerance_degrees', 'technical_reference_hashes'}:
        raise ConfigurationError('guidance.metric_continuity exige enabled, collinear_tolerance_degrees e technical_reference_hashes')
    tolerance = value['collinear_tolerance_degrees']
    ids = value['technical_reference_hashes']
    if (type(value['enabled']) is not bool or type(tolerance) not in (int, float)
        or not math.isfinite(tolerance) or not 0 <= tolerance <= 1
        or not isinstance(ids, dict) or any(not isinstance(i,str) or not i.strip() or not isinstance(h,str) or not re.fullmatch('[a-f0-9]{64}',h) for i,h in ids.items())):
        raise ConfigurationError('Configuração de continuidade métrica inválida')
    return copy.deepcopy(value) if value['enabled'] else None

def project(graph, nodes, edges, transitions, native_refs, warning_offsets, sections, policy):
    """Freeze join proofs with the same map/config as the original actions."""
    stops = {m['offset'] for section in sections for m in section.get('landmarks', [])}
    joins = []
    for offset in range(1, len(edges)):
        before, after = edges[offset-1].attributes, edges[offset].attributes
        refs = native_refs.get(offset, [])
        transition = transitions.get(offset, {})
        reason = None
        if offset in stops or offset in warning_offsets:
            reason = 'landmark_checkpoint_or_warning'
        elif before.get('piso_tatil') is not False or after.get('piso_tatil') is not False:
            reason = 'guidance_mode_boundary'
        elif any(before.get(k) or after.get(k) for k in HAZARDS):
            reason = 'hazard_or_feature'
        elif not before.get('piso') or any(before.get(k) != after.get(k) for k in FIELDS):
            reason = 'surface_or_condition_boundary'
        elif (transition.get('status') != 'geometric_draft' or transition.get('classification') != 'straight'
              or abs(transition.get('angle_degrees', math.inf)) > policy['collinear_tolerance_degrees']):
            reason = 'maneuver_or_unverified_geometry'
        elif refs and any(policy['technical_reference_hashes'].get(r['entity_id']) != r.get('source_sha256')
                         or r.get('checkpoint_approved') is True or r.get('approval_scope') == 'physical_guidance'
                         for r in refs):
            reason = 'reference_requires_announcement_or_review'
        elif not refs and graph.degree[nodes[offset]] != 2:
            reason = 'unclassified_junction'
        joins.append({'offset': offset, 'mergeable': reason is None, 'reason': reason,
                      'condition_sha256': [digest({k:a.get(k) for k in FIELDS}) for a in (before, after)],
                      'reference_candidates': copy.deepcopy(refs), 'physical_approval_granted': False})
    return {'method': 'metric-continuity/1', 'settings_sha256': digest(policy), 'joins': joins}

def runs(actions, context, policy, stop_offsets=()):
    """Group only traverse/technical-straight/traverse inside one landmark span."""
    if context.get('method') != 'metric-continuity/1' or context.get('settings_sha256') != digest(policy):
        raise ConfigurationError('Plano sem provas de continuidade da configuração congelada')
    joins = {r['offset']: r for r in context['joins']}
    result = []
    index = 0
    while index < len(actions):
        action = actions[index]
        if action['kind'] != 'traverse':
            result.append({'kind': 'turn', 'action': action})
            index += 1
            continue
        group = [action]
        hidden = []
        drift = 0.0
        index += 1
        while index + 1 < len(actions):
            turn, following = actions[index:index+2]
            if turn['kind'] != 'turn' or following['kind'] != 'traverse':
                break
            offset = turn.get('offset')
            angle = turn.get('geometry', {}).get('angle_degrees', math.inf)
            if (turn.get('classification') != 'straight' or turn.get('geometry', {}).get('status') != 'geometric_draft'
                or offset in stop_offsets or not joins.get(offset, {}).get('mergeable') or group[-1]['end_offset'] != offset
                or following['start_offset'] != offset or abs(drift + angle) > policy['collinear_tolerance_degrees']):
                break
            drift += angle
            group.append(following)
            hidden.append(turn['id'])
            index += 2
        result.append({'kind': 'traverse', 'actions': group, 'length_m': math.fsum(a['length_m'] for a in group),
                       'technical_straight_action_ids': hidden})
    return result
