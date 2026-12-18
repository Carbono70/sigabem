"""Manual assessments pinned to one inspection report; never a package approval."""
from __future__ import annotations
import copy
from collections import Counter
from datetime import datetime
from .config import ConfigurationError, digest

FORMAT = 'sigabem.inspection-assessment/1'
STATUSES = ('open', 'needs_change', 'reviewed', 'accepted_exception')


def text(value, name, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ConfigurationError(f'{name}: informe texto de até {maximum} caracteres')
    return value.strip()


def normalize(report, change):
    if not isinstance(change, dict) or set(change) != {'finding_id', 'status', 'note', 'evidence'}:
        raise ConfigurationError('Avaliação exige finding_id, status, note e evidence')
    findings = {row['id']: row for row in report['findings']}
    if not isinstance(change['finding_id'], str) or change['finding_id'] not in findings:
        raise ConfigurationError('Ocorrência não pertence ao relatório escolhido')
    if not isinstance(change['status'], str) or change['status'] not in STATUSES:
        raise ConfigurationError('Estado da avaliação desconhecido')
    if findings[change['finding_id']]['level'] == 'require_resolution' and change['status'] == 'accepted_exception':
        raise ConfigurationError('Uma exigência de resolução não pode ser aceita como exceção manual')
    evidence = change['evidence']
    if not isinstance(evidence, list) or len(evidence) > 20:
        raise ConfigurationError('Informe até 20 referências de evidência')
    evidence = [text(value, 'Referência de evidência', 2000) for value in evidence]
    if len(set(evidence)) != len(evidence):
        raise ConfigurationError('Referências de evidência duplicadas')
    if change['status'] in ('reviewed', 'accepted_exception') and not evidence:
        raise ConfigurationError('Análise registrada e exceção exigem referência de evidência')
    return {'finding_id': change['finding_id'], 'status': change['status'],
            'note': text(change['note'], 'Avaliação', 4000), 'evidence': evidence}


def compose(report_key, report, previous, changes, actor, reason, created_at):
    actor = text(actor, 'Responsável', 120); reason = text(reason, 'Motivo', 2000)
    if not isinstance(created_at, str) or len(created_at) > 40:
        raise ConfigurationError('Data da avaliação inválida')
    try:
        moment = datetime.fromisoformat(created_at)
        if moment.tzinfo is None: raise ValueError('timezone required')
    except ValueError as error:
        raise ConfigurationError('Data da avaliação exige fuso horário') from error
    if not isinstance(changes, list) or not 1 <= len(changes) <= 100:
        raise ConfigurationError('Envie entre 1 e 100 avaliações')
    normalized = [normalize(report, change) for change in changes]
    if len({c['finding_id'] for c in normalized}) != len(normalized):
        raise ConfigurationError('A mesma ocorrência foi enviada mais de uma vez')
    if previous and (previous['review']['report_key'] != report_key or previous['review']['report_sha256'] != digest(report)):
        raise ConfigurationError('Histórico de avaliação pertence a outro relatório')
    revision = previous['revision'] + 1 if previous else 1
    decisions = {row['finding_id']: copy.deepcopy(row) for row in previous['review']['assessments']} if previous else {}
    for change in normalized:
        decisions[change['finding_id']] = {**copy.deepcopy(change), 'actor': actor, 'reason': reason,
            'created_at': created_at, 'introduced_revision': revision}
    counts = Counter(row['status'] for row in decisions.values())
    required = {row['id'] for row in report['findings'] if row['level'] == 'require_resolution'}
    body = {'format': FORMAT, 'report_key': report_key, 'report_sha256': digest(report),
        'revision': revision, 'parent_sha256': previous['sha256'] if previous else None,
        'actor': actor, 'reason': reason, 'created_at': created_at, 'changes': normalized,
        'assessments': [decisions[key] for key in sorted(decisions)],
        'summary': {'total_occurrences': len(report['findings']), 'with_annotation': len(decisions),
            'without_annotation': len(report['findings'])-len(decisions), 'by_status': dict(counts),
            'require_resolution_still_pending': len(required)},
        'approval_granted': False, 'operational': False,
        'meaning': 'Registro de análise; não elimina achados, não altera fontes e não aprova o pacote.'}
    key = report_key + f'-r{revision}'
    return {'key': key, 'revision': revision, 'sha256': digest(body), 'review': body}
