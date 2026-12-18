"""Native locality/access projection for the app's shared-list contract v2."""
import copy
from .config import digest


def project_localities(snapshot, selected_ids, requests=()):
    native = {row['id']: row for row in snapshot.get('localities', [])}
    services = snapshot.get('access_services', [])
    points = {row['id']: row for row in snapshot['pois']}
    issues = []; lineage = []

    def issue(code, **target): issues.append({'code': code, **target})
    if not native and not services:
        if selected_ids or any(r.get(role+'_locality_id') for r in requests for role in ('origin', 'destination')):
            issue('locality_catalog_missing')
        return {'status': 'blocked' if issues else 'not_applicable', 'contract': None,
            'issues': issues, 'lineage': [], 'selected_ids': sorted(selected_ids or []),
            'required_features': [], 'min_app_version': None}
    requested = {r[role+'_locality_id'] for r in requests for role in ('origin','destination') if r.get(role+'_locality_id')}
    selected = set(selected_ids) if selected_ids is not None else requested or {
        row['id'] for row in native.values() if row.get('destination_selection') == 'included' and row.get('review_status') == 'confirmed'}
    candidates = {identifier: {key: set() for key in ('building_locality_id','parent_locality_id')} for identifier in native}
    for identifier, row in native.items():
        for key in candidates[identifier]:
            if row.get(key): candidates[identifier][key].add(row[key])
    relations = snapshot.get('locality_relations', [])
    for relation in relations:
        if relation.get('from') not in native or relation.get('review_status') != 'confirmed': continue
        key = {'associated_building':'building_locality_id','part_of':'parent_locality_id'}.get(relation.get('type'))
        if key and relation.get('to'): candidates[relation['from']][key].add(relation['to'])
    links = {identifier: {key: next(iter(values)) if len(values) == 1 else None for key, values in fields.items()} for identifier, fields in candidates.items()}
    included = set(selected); todo = list(sorted(selected))
    while todo:
        identifier = todo.pop(); row = native.get(identifier)
        if row is None:
            issue('selected_locality_missing', locality_id=identifier); continue
        for values in candidates[identifier].values():
            for parent in values:
                if parent not in included: included.add(parent); todo.append(parent)
    # Do not infer or expand a building into all units in the map.
    localities = []
    for identifier in sorted(included):
        source = native.get(identifier)
        if source is None:
            issue('locality_ancestor_missing', locality_id=identifier); continue
        kind = source.get('locality_type')
        if kind not in ('building', 'structure', 'area', 'unit_establishment'):
            issue('locality_type_unsupported', locality_id=identifier, value=kind)
        if not isinstance(source.get('name'), str) or not source['name'].strip():
            issue('locality_name_missing', locality_id=identifier)
        state = source.get('operational_status', 'unknown')
        if state not in ('active', 'inactive', 'unknown'):
            issue('locality_status_invalid', locality_id=identifier, value=state)
        if identifier in selected:
            if source.get('review_status') != 'confirmed': issue('selected_locality_unreviewed', locality_id=identifier)
            if state != 'active': issue('selected_locality_not_confirmed_active', locality_id=identifier, value=state)
            if source.get('unit_selection_required') is True: issue('selected_group_requires_units', locality_id=identifier)
        row = {'id': identifier, 'name': source.get('name'), 'type': kind,
            'operational_status': state, 'destination_selection': 'included' if identifier in selected else 'excluded',
            'direct_selection': identifier in selected}
        for field in ('short_name', 'descriptive_name', 'description', 'alternate_names'):
            if field in source:
                row[field] = copy.deepcopy(source[field])
                value = source[field]
                if field == 'alternate_names':
                    valid = isinstance(value,list) and all(isinstance(v,str) and v.strip() for v in value)
                else: valid = isinstance(value,str) and bool(value.strip())
                if not valid: issue('locality_optional_text_invalid', locality_id=identifier, field=field)
        for original, mapped in (('parent_locality_id', 'parent_id'), ('building_locality_id', 'building_id')):
            if len(candidates[identifier][original]) > 1: issue('locality_parent_ambiguous', locality_id=identifier, field=original)
            if links[identifier][original]: row[mapped] = links[identifier][original]
        if row.get('building_id'):
            parent = native.get(row['building_id'])
            if kind != 'unit_establishment' or not parent or parent.get('locality_type') != 'building':
                issue('locality_building_link_invalid', locality_id=identifier)
        localities.append(row)
        lineage.append({'kind': 'locality', 'source_id': identifier, 'source_sha256': digest(source), 'destination_id': identifier})
    for relation in relations:
        if relation.get('from') not in included: continue
        if relation.get('review_status') != 'confirmed':
            issue('hierarchy_relation_unreviewed', relation_id=relation['id']); continue
        lineage.append({'kind':'hierarchy_relation', 'source_id':relation['id'], 'source_sha256':digest(relation),
                        'from':relation.get('from'), 'to':relation.get('to'), 'type':relation.get('type')})
    # Detect cycles without guessing which parent link should win.
    colors = {}
    for identifier in sorted(included & set(native)):
        stack = [(identifier, False)]
        while stack:
            current, exit_node = stack.pop()
            if exit_node: colors[current] = 2; continue
            if colors.get(current) == 1:
                issue('locality_hierarchy_cycle', locality_id=current); continue
            if colors.get(current) == 2: continue
            colors[current] = 1; stack.append((current, True))
            for parent in set().union(*candidates[current].values()):
                if parent in native: stack.append((parent, False))

    mapped_services = []; seen = set(); used_points = set()
    accepted_ids = {p['id']: set(p.get('access_service_ids', [])) for p in points.values()}
    service_scope = set(selected)
    for source in services:
        if source.get('to') in selected and source.get('mode') == 'building_access' and source.get('review_status') == 'confirmed' and source['id'] in accepted_ids.get(source.get('from'), set()):
            service_scope.add(source.get('via_building_id'))
    for source in sorted(services, key=lambda row: row['id']):
        locality = source.get('to'); point = source.get('from')
        if locality not in included or locality not in service_scope: continue
        if source.get('review_status') != 'confirmed':
            if locality in selected: issue('access_service_unreviewed', relation_id=source['id'], locality_id=locality)
            continue
        if point not in points:
            issue('access_service_point_missing', relation_id=source['id']); continue
        # Use the exact service accepted by the Editor extraction, not every
        # relation that happens to connect the same pair of IDs.
        if source['id'] not in accepted_ids[point]:
            issue('access_service_not_accepted_by_snapshot', relation_id=source['id']); continue
        if locality not in points[point].get('served_locality_ids', []) and points[point].get('locality_id') != locality:
            issue('access_service_context_divergent', relation_id=source['id']); continue
        if source.get('mode') not in ('direct', 'own_external_access', 'building_access'):
            issue('access_service_mode_unsupported', relation_id=source['id']); continue
        pair = (locality, point)
        if pair in seen:
            issue('duplicate_access_service', locality_id=locality, poi_id=point); continue
        seen.add(pair); used_points.add(point)
        priority = source.get('priority', 'unknown')
        if priority not in ('primary', 'secondary', 'unknown'): issue('access_priority_invalid', relation_id=source['id'])
        value = {'locality_id': locality, 'poi_id': point, 'priority': priority, 'mode': source['mode']}
        if source['mode'] == 'building_access': value['via_building_id'] = source.get('via_building_id')
        mapped_services.append(value)
        lineage.append({'kind': 'service', 'source_id': source['id'], 'source_sha256': digest(source),
            'locality_id': locality, 'poi_id': point})
    for service in mapped_services:
        if service['mode'] != 'building_access': continue
        parent = service.get('via_building_id'); unit = native[service['locality_id']]
        if links[unit['id']]['building_locality_id'] != parent or not any(s['locality_id'] == parent and s['poi_id'] == service['poi_id'] and s['mode'] != 'building_access' for s in mapped_services):
            issue('building_access_link_invalid', locality_id=service['locality_id'], poi_id=service['poi_id'])
    accesses = []
    for identifier in sorted(used_points):
        point = points[identifier]; active = point.get('active'); availability = point.get('access_availability', 'unknown')
        if type(active) is not bool: issue('access_navigation_unknown', poi_id=identifier)
        if availability not in ('available', 'unavailable', 'unknown'): issue('access_availability_invalid', poi_id=identifier)
        if availability == 'unknown': issue('access_availability_unverified', poi_id=identifier)
        metadata = point.get('source_metadata', {})
        conditions = copy.deepcopy(metadata.get('access_conditions', []))
        if not isinstance(conditions, list) or any(not isinstance(value, str) or not value.strip() for value in conditions):
            issue('access_conditions_invalid', poi_id=identifier)
        accesses.append({'poi_id': identifier, 'availability': availability, 'navigation_enabled': active if type(active) is bool else None,
                         'conditions': conditions})
        lineage.append({'kind': 'access', 'source_id': identifier, 'source_sha256': digest(point), 'destination_id': identifier})
    groups = []
    for identifier in sorted(included & set(native)):
        if native[identifier].get('unit_selection_required') is not True: continue
        units = sorted(i for i in selected & set(native) if native[i].get('locality_type') == 'unit_establishment'
                       and identifier in (links[i]['parent_locality_id'], links[i]['building_locality_id']))
        if any(links[i]['parent_locality_id'] not in (None, identifier) for i in units): issue('unit_group_parent_conflict', locality_id=identifier)
        if any(native.get(i, {}).get('unit_selection_required') is True for i in units): issue('nested_unit_groups_unsupported', locality_id=identifier)
        groups.append({'locality_id': identifier, 'unit_ids': units, 'allow_parent_access': False})
    for identifier in sorted(selected):
        candidates = [s for s in mapped_services if s['locality_id'] == identifier]
        enabled = [a for a in accesses if a['navigation_enabled'] is True and a['availability'] == 'available']
        if not any(s['poi_id'] in {a['poi_id'] for a in enabled} for s in candidates):
            issue('selected_locality_without_verified_access', locality_id=identifier)
    for request in requests:
        for role in ('origin', 'destination'):
            locality = request.get(role+'_locality_id'); point = request[role+'_id']
            if not locality or locality not in selected or (locality, point) not in seen:
                issue('route_locality_context_not_preserved', role=role, locality_id=locality, poi_id=point)
            access = next((a for a in accesses if a['poi_id'] == point), None)
            if not access or access['navigation_enabled'] is not True or access['availability'] != 'available':
                issue('route_access_not_verified', role=role, poi_id=point)
    contract = {'schema_version': 2, 'selection_policy': 'same_list_for_origin_and_destination',
        'localities': localities, 'accesses': accesses, 'services': mapped_services, 'unit_groups': groups}
    return {'status': 'blocked' if issues else 'ready', 'contract': contract, 'issues': issues,
        'lineage': lineage, 'selected_ids': sorted(selected), 'required_features': ['locality-navigation-v1', 'locality-units-v1'],
        'min_app_version': '0.13.0',
        'selection_meaning': 'Somente IDs finais selecionados ficam disponíveis; ancestrais são suporte, sem expansão automática de unidades.'}
