"""Explicit, bounded expansion of configured locality/access contexts."""
from collections import Counter
from .config import ConfigurationError

MAX_PAIRS = 2000


def plan_pairs(snapshot, document, selected):
    selection = document.get('selection', {})
    mode = selection.get('pairs', 'all_directed')
    endpoints = []
    issues = []
    names = {row['id']: row.get('name', row['id']) for row in snapshot.get('localities', [])}
    for point in sorted(snapshot['pois'], key=lambda row: row['id']):
        if point.get('active') is False or point.get('access_availability') == 'unavailable':
            continue
        served = set(point.get('served_locality_ids', []))
        if point.get('locality_id'): served.add(point['locality_id'])
        contexts = served if selected is None else served & selected
        if not contexts and selected is None: contexts = {''}
        for locality in sorted(contexts):
            endpoints.append({'point_id': point['id'], 'locality_id': locality,
                'name': (names.get(locality, locality)+' — ' if locality else '')+point.get('name', point['id']),
                'origin': point.get('origin') is not False, 'destination': point.get('destination') is not False})
    if len(endpoints) > 2000:
        raise ConfigurationError('Mais de 2000 contextos de acesso; reduza a seleção antes de expandir os pares')
    for locality in sorted(selected or []):
        if not any(row['locality_id'] == locality and (row['origin'] or row['destination']) for row in endpoints):
            issues.append({'code': 'selected_locality_without_eligible_access', 'locality_id': locality})
    explicit = {(row['origin_id'], row['destination_id']) for row in selection.get('explicit_pairs', [])} if mode == 'explicit' else None
    if explicit is not None:
        for a, b in sorted(explicit):
            if not any(row['locality_id'] == a and row['origin'] for row in endpoints) or not any(row['locality_id'] == b and row['destination'] for row in endpoints):
                issues.append({'code': 'explicit_pair_without_eligible_locality', 'origin_id': a, 'destination_id': b})
    pairs = []; total = 0
    # Accesses serving the same locality are alternative entry points, not
    # separate destinations. Different localities sharing an access remain pairs.
    for a in endpoints:
        if not a['origin']: continue
        for b in endpoints:
            if not b['destination']: continue
            if a['locality_id'] and a['locality_id'] == b['locality_id']: continue
            if a['point_id'] == b['point_id'] and a['locality_id'] == b['locality_id']: continue
            if explicit is not None and (a['locality_id'], b['locality_id']) not in explicit: continue
            total += 1
            if len(pairs) < MAX_PAIRS:
                pairs.append({'origin_id': a['point_id'], 'destination_id': b['point_id'],
                    'origin_locality_id': a['locality_id'] or None, 'destination_locality_id': b['locality_id'] or None})
    if total == 0: issues.append({'code': 'empty_pair_selection'})
    if total > MAX_PAIRS: issues.append({'code': 'pair_limit_exceeded', 'total': total, 'limit': MAX_PAIRS})
    return {'mode': mode, 'endpoints': endpoints, 'pairs': pairs,
        'total_pairs': total, 'pair_limit': MAX_PAIRS, 'issues': issues,
        'counts_by_origin': dict(Counter(row['origin_locality_id'] or row['origin_id'] for row in pairs)),
        'ready': not issues, 'complete': total <= MAX_PAIRS}
