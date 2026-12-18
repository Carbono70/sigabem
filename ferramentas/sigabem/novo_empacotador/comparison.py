"""Conservative comparison of inspection evidence; never resolves findings."""
from __future__ import annotations
import copy
import re
from collections import Counter, defaultdict
from .config import ConfigurationError, digest

FORMAT = 'sigabem.inspection-comparison/1'


def identity(row):
    evidence = row['evidence']
    slot = evidence.get('slot', {})
    native = {key: evidence[key] for key in ('field', 'condition', 'node_id', 'segment_id', 'segment_ids', 'limit') if key in evidence}
    if slot:
        native['slot'] = {key: slot[key] for key in ('role', 'scope', 'target_id', 'purpose') if key in slot}
    # Collection positions may shift after an insertion. Native IDs do not get
    # replaced by name/proximity matching when a route or partition changes.
    return {'artifact': row['source']['artifact'],
        'collection': re.sub(r'/[0-9]+(?=/|$)', '/*', row['source']['pointer']),
        'code': row['code'], 'pair_id': row['target']['pair_id'],
        'route_id': row['target']['route_id'] or evidence.get('route_id'),
        'section_id': row['target']['section_id'], 'action_id': row['target']['action_id'], 'native': native}


def content(row):
    return {key: value for key, value in row.items() if key not in ('id', 'source')}


def compare(source_key, source, destination_key, destination, source_context, destination_context):
    if source_key == destination_key:
        raise ConfigurationError('Escolha dois relatórios diferentes para comparar')
    if source['map']['id'] != destination['map']['id'] or source_context != destination_context:
        raise ConfigurationError('Compare relatórios do mesmo projeto, perfil de apoio e finalidade')
    old = defaultdict(list); new = defaultdict(list)
    for row in source['findings']: old[digest(identity(row))].append(row)
    for row in destination['findings']: new[digest(identity(row))].append(row)
    groups = []
    for key in sorted(set(old) | set(new)):
        before, after = old[key], new[key]
        if not before: status = 'new'
        elif not after: status = 'no_longer_reported'
        elif len(before) != 1 or len(after) != 1: status = 'ambiguous'
        else: status = 'unchanged_evidence' if content(before[0]) == content(after[0]) else 'changed_evidence'
        group = {'status': status, 'source_findings': copy.deepcopy(before), 'destination_findings': copy.deepcopy(after),
                 'identity': identity((after or before)[0]), 'matching': 'exact_native_context_and_source_collection'}
        group['id'] = 'comparison-' + digest(group)[:24]
        groups.append(group)
    return {'format': FORMAT, 'method_version': 'inspection-comparison/1',
        'source': {'key': source_key, 'sha256': digest(source), 'context': copy.deepcopy(source_context)},
        'destination': {'key': destination_key, 'sha256': digest(destination), 'context': copy.deepcopy(destination_context)},
        'groups': groups, 'summary': {'source_occurrences': len(source['findings']),
            'destination_occurrences': len(destination['findings']), 'groups_by_status': dict(Counter(g['status'] for g in groups))},
        'approval_granted': False, 'assessments_transferred': False, 'operational': False,
        'limitations': ['Não constar no relatório de destino não comprova correção nem resolução.',
            'Mudanças de trajeto ou trecho não são associadas por semelhança, nome ou proximidade.',
            'Correspondências múltiplas exigem comparação manual; nenhuma avaliação é transferida.',
            'Contagens por categoria são de grupos de comparação, não de problemas únicos.']}
