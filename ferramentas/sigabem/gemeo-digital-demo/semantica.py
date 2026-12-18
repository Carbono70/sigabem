"""Recorte semântico somente leitura: IDs, associações e evidências existentes."""
import copy

STARTS = ['final/GRG-FINAL-POI-GRA-NO-001', 'final/GRG-FINAL-POI-GRA-NO-040']
DESTINATION = 'final/GRG-FINAL-POI-GRA-NO-003'
BUILDING = 'final/GRG-FINAL-REF-GRG-PMN-492986'
RELATIONS = {'access_service', 'locality_representation', 'associated_building', 'part_of'}


def build(records, revision):
    entities = {i: dict(id=i, kind=k, layer_id=l, rev=r, data=d) for i, k, l, r, d in records}
    selected = set(STARTS + [DESTINATION, BUILDING])
    relations = []
    pending = [e for e in entities.values() if e['kind'] == 'relation' and e['data'].get('type') in RELATIONS]
    # Segue somente relações já armazenadas e no sentido declarado.
    while True:
        additions = [e for e in pending if e['data'].get('from') in selected]
        if not additions:
            break
        for e in additions:
            relations.append(copy.deepcopy(e))
            selected.add(e['data'].get('to'))
            if e['data'].get('via_building_id'):
                selected.add(e['data']['via_building_id'])
            pending.remove(e)
    entrances, issues = [], []
    entrance_fields = ['name', 'geometry', 'navigation_node_id', 'navigation_link', 'poi_active',
                       'access_availability', 'availability_review', 'navigation_enabled',
                       'access_suitability', 'access_priority', 'observacoes', 'rampa', 'escada', 'acessivel',
                       'cartographic_position_review']
    for id in STARTS + [DESTINATION]:
        e = entities.get(id)
        if not e or e['kind'] != 'feature' or e['data'].get('geometry', {}).get('type') != 'Point':
            issues.append(dict(id=id, issue='Entrada do piloto ausente ou sem geometria pontual.'))
            continue
        entrance = dict(id=id, rev=e['rev'], layer_id=e['layer_id'],
                        properties={k: copy.deepcopy(e['data'][k]) for k in entrance_fields if k in e['data']})
        entrance['evidence_photos'] = [dict(id=p['id'], rev=p['rev'],
                                          caption=p['data'].get('caption') or p['data'].get('comment'),
                                          captured_at=p['data'].get('captured_at'))
                                      for p in entities.values() if p['kind'] == 'photo' and p['data'].get('feature_id') == id]
        entrances.append(entrance)
        node = e['data'].get('navigation_node_id')
        if not node or node not in entities or entities[node]['kind'] != 'node':
            issues.append(dict(id=id, issue='Nó de navegação ausente ou inválido; conexão não inferida.'))
    place_fields = ['name', 'full_name', 'short_name', 'type', 'locality_type', 'representation_ids',
                    'pending_representation_ids', 'building_locality_id', 'parent_locality_id',
                    'review_status', 'review_notes', 'evidence', 'operational_status', 'destination_selection']
    places = [dict(id=id, rev=entities[id]['rev'], properties={k: copy.deepcopy(v) for k, v in entities[id]['data'].items() if k in place_fields})
              for id in sorted(x for x in selected if x in entities)
              if entities[id]['kind'] == 'source']
    return dict(schema='sigabem-semantic-pilot-v1', source_revision=revision,
                pilot=dict(name='Entrada principal → Bloco A', start_ids=STARTS,
                           destination_id=DESTINATION, building_id=BUILDING),
                entrances=entrances, localities=places, relations=relations, issues=issues,
                note='Relações cadastrais e nós explícitos. Sem novos conectores. Disponibilidade, revisão cadastral e verificação física são estados distintos. Fotos referenciadas, sem nova validação de campo.')
