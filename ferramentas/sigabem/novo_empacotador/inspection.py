"""Traceable review findings over a frozen candidate, action plan and narrative."""
from __future__ import annotations
import copy
from collections import Counter
from .config import ConfigurationError, digest
from .contract import validate_candidate
from .actions import validate_action_plan
from .narrative import validate_narrative

METHOD = 'sigabem.inspection-report/1'
LABELS = {
    'initial_user_orientation_requires_review': 'Orientação inicial ainda precisa de revisão',
    'distance_checkpoint_requires_editorial_and_field_review': 'Conferir confirmação por distância sem marco físico',
    'initial_orientation_requires_editorial_and_field_review': 'Conferir orientação inicial no local',
    'action_without_narration': 'Ação sem instrução resolvida',
    'movement_expression_requires_review': 'Instrução de deslocamento precisa de revisão',
    'checkpoint_confirmation_requires_review': 'Conferir confirmação de chegada ao trecho',
    'checkpoint_and_expression_review_required': 'Revisar referência e instrução do trecho',
    'checkpoint_reference_requires_review': 'Referência de chegada precisa de revisão',
    'native_text_unresolved': 'Texto do mapa ausente ou sem escolha resolvida',
    'navigation_text_missing': 'Texto necessário não cadastrado no mapa',
    'condition_not_fully_verifiable': 'Condição do caminho não está inteiramente cadastrada',
    'departure_handoff_requires_editorial_and_field_review': 'Conferir passagem da preparação ao percurso e cobertura do deslocamento inicial',
    'calculated_movement_requires_review': 'Conferir deslocamento tátil estimado por distância',
    'calculated_turn_requires_review': 'Conferir direção calculada e sua âncora no deslocamento',
    'calculated_expression_unresolved': 'Expressão calculada ainda não resolvida',
    'metric_movement_requires_field_review': 'Conferir orientação por distância no local',
    'metric_guidance_disabled_or_not_configured': 'Orientação por distância não está configurada',
    'search_limit_reached': 'Busca interrompida por limite configurado',
    'pair_without_distributed_route': 'Par sem trajeto distribuído para inspeção',
    'native_access_link_missing': 'Acesso sem vínculo nativo ao mapa',
    'segment_target_deviation': 'Trecho com quantidade de segmentos diferente da meta',
    'below_min_length': 'Trecho abaixo da meta mínima de comprimento',
    'above_max_length': 'Trecho acima da meta máxima de comprimento',
    'ramp_slope_direction_missing': 'Sentido de subida/descida da rampa não cadastrado',
}


def build_report(candidate, plan, narrative, sections=None, *, method_version='inspection/2'):
    if method_version not in ('inspection/1', 'inspection/2'):
        raise ConfigurationError('Método de inspeção não suportado')
    validate_candidate(candidate)
    validate_action_plan(plan, candidate)
    validate_narrative(narrative, plan, candidate)
    if sections is not None and digest(sections) != plan['section_draft_sha256']:
        raise ConfigurationError('Divisão em trechos difere da fonte do plano inspecionado')
    routes = {r['id']: (pair, r) for pair in candidate['package']['pairs'] for r in pair['routes']}
    planned = {r['route_id']: r for r in plan['routes']}
    rows = []

    def add(artifact, pointer, evidence, pair_id=None, route_id=None):
        evidence = copy.deepcopy(evidence)
        code = evidence.get('code', evidence.get('issue', 'source_finding'))
        rid = evidence.get('route_id', route_id)
        pair_route = routes.get(rid)
        target = {'pair_id': pair_id, 'route_id': None, 'section_id': None,
                  'action_id': None, 'segment_ids': [], 'available': False}
        if pair_route is not None and (pair_id is None or pair_id == pair_route[0]['id']):
            pair, route = pair_route
            target.update(pair_id=pair['id'], route_id=rid, available=True)
            sections = planned[rid]['sections']
            section = next((s for s in sections if s['section_id'] == evidence.get('section_id')), None)
            action = next(((s, a) for s in sections for a in s['actions'] if a['id'] == evidence.get('action_id')), None)
            if action is not None:
                section, value = action
                target['action_id'] = value['id']
                target['segment_ids'] = (value.get('segment_ids') or
                    [value[k] for k in ('incoming_segment_id', 'outgoing_segment_id') if k in value])
            if section is not None:
                target['section_id'] = section['section_id']
                if not target['segment_ids']: target['segment_ids'] = section['segment_ids'][:]
            explicit = evidence.get('segment_ids', [])
            if evidence.get('segment_id'): explicit = [*explicit, evidence['segment_id']]
            if explicit:
                target['segment_ids'] = [s for s in dict.fromkeys(explicit) if s in route['segment_ids']]
            if code.startswith('initial_') and not target['segment_ids']:
                target['segment_ids'] = route['segment_ids'][:1]
        policy = evidence.get('missing_policy', evidence.get('slot', {}).get('missing_policy'))
        if method_version == 'inspection/2' and policy is None:
            policy = evidence.get('policy')
        # Preserve a declared policy; the report does not invent acceptance rules.
        level = policy if policy in ('report_only', 'require_review', 'require_resolution') else 'require_review'
        source = {'artifact': artifact, 'pointer': pointer}
        title = LABELS.get(code, 'Conferir ocorrência: '+code)
        if method_version == 'inspection/1' and code == 'ramp_slope_direction_missing':
            title = 'Conferir ocorrência: '+code
        row = {'code': code, 'title': title,
               'level': level, 'level_basis': 'declared_policy' if policy == level else 'review_default',
               'source': source, 'target': target, 'evidence': evidence}
        row['id'] = 'finding-' + digest(row)[:24]
        rows.append(row)

    audit = candidate['report']
    for field in ('configuration_diagnostics', 'map_issues'):
        for i, evidence in enumerate(audit.get(field, [])):
            add('candidate', f'/report/{field}/{i}', evidence)
    for i, pair in enumerate(audit['pairs']):
        for j, evidence in enumerate(pair.get('pending', [])):
            add('candidate', f'/report/pairs/{i}/pending/{j}', evidence, pair['pair_id'])
        for j, limit in enumerate(pair.get('limits_reached', [])):
            add('candidate', f'/report/pairs/{i}/limits_reached/{j}',
                {'code': 'search_limit_reached', 'limit': limit}, pair['pair_id'])
        selected_pair = next(p for p in candidate['package']['pairs'] if p['id'] == pair['pair_id'])
        if not selected_pair['routes']:
            add('candidate', f'/report/pairs/{i}/status',
                {'code': 'pair_without_distributed_route', 'status': pair['status']}, pair['pair_id'])
    for i, route in enumerate(narrative['routes']):
        for field in ('pending', 'source_pending'):
            for j, evidence in enumerate(route[field]):
                add('narrative', f'/routes/{i}/{field}/{j}', evidence, route['pair_id'], route['route_id'])
    if sections is not None:
        for i, route in enumerate(sections['routes']):
            for j, section in enumerate(route['sections']):
                for k, code in enumerate(section['exceptions']):
                    add('sections', f'/routes/{i}/sections/{j}/exceptions/{k}',
                        {'code': code, 'section_id': section['id'], 'length_m': section['length_m'],
                         'segment_count': len(section['segment_ids']), 'context': section['exception_context']},
                        route['pair_id'], route['route_id'])
    return {'format': METHOD, 'method_version': method_version,
            'candidate_sha256': digest(candidate), 'action_plan_sha256': digest(plan),
            'narrative_sha256': digest(narrative), 'map': copy.deepcopy(plan['map']),
            'section_draft_sha256': plan['section_draft_sha256'],
            'section_exceptions_included': sections is not None,
            'configuration_sha256': plan['configuration_sha256'],
            'findings': rows, 'counts': {'occurrences': len(rows), 'by_level': dict(Counter(r['level'] for r in rows))},
            'checks': [{'code': code, 'status': 'passed'} for code in
                       ('candidate_contract', 'action_plan_provenance_and_coverage', 'narrative_provenance_and_coverage')],
            'operational': False, 'approval_granted': False, 'audio_synthesized': False,
            'publication_performed': False,
            'limitations': ['Ocorrências de etapas diferentes podem descrever a mesma pendência.',
                'Este relatório não executa testes no emulador, testes de áudio ou verificação física.',
                'A ausência de ocorrências não concede aprovação ao pacote.']}
