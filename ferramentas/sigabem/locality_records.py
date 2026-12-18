"""Editor locality contract. No geometry inference, migration or network calls."""
import copy

CONTRACT = 'sigabem.editor-localities/1'
TYPES = {'building', 'structure', 'area', 'unit_establishment'}
RELATIONS = {'associated_building', 'part_of', 'access_service', 'locality_representation'}

def is_locality(e):
    return bool(e and not e.get('deleted') and e.get('kind') == 'source' and e['data'].get('type') == 'locality_record')

def validate_state(entities, Problem):
    """Validate the final transactional state, including references of untouched rows."""
    live = {k: e for k, e in entities.items() if not e.get('deleted')}
    places = {k: e for k, e in live.items() if is_locality(e)}
    def require(ok, message):
        if not ok: raise Problem(message)
    def target(id):
        require(id in live, 'Referência de localidade inexistente ou removida: '+str(id))
        return live[id]
    graph = {k: set() for k in places}
    services = [e['data'] for e in live.values() if e['kind']=='relation' and e['data'].get('type')=='access_service']
    for id, e in places.items():
        d = e['data']
        require(d.get('schema_version') == 1, 'Versão de localidade incompatível.')
        require(isinstance(d.get('name'), str) and 0 < len(d['name'].strip()) <= 300, 'Nome da localidade obrigatório (até 300 caracteres).')
        require(d.get('locality_type') in TYPES, 'Tipo de localidade inválido.')
        require(d.get('operational_status') in {'active','inactive','unknown'}, 'Situação operacional inválida.')
        require(d.get('destination_selection') in {'included','excluded','undecided'}, 'Seleção de origem/destino inválida.')
        for k, limit in [('short_name',300),('full_name',600),('description',6000)]:
            require(d.get(k) is None or isinstance(d[k],str) and len(d[k]) <= limit, 'Texto de localidade inválido: '+k)
        aliases = d.get('alternate_names', [])
        require(isinstance(aliases,list) and all(isinstance(x,str) and 0 < len(x.strip()) <= 300 for x in aliases), 'Nomes alternativos inválidos.')
        reps = d.get('representation_ids', [])
        require(isinstance(reps,list) and all(isinstance(x,str) for x in reps) and len(set(reps)) == len(reps), 'Representações inválidas ou repetidas.')
        for rep in reps:
            t = target(rep)
            require(t['kind']=='feature' and t['data'].get('geometry'), 'Representação exige objeto geométrico existente.')
            require(t['data'].get('generated_by') != 'outdoor-partition-v1', 'Região derivada não substitui representação física de localidade.')
        for k in ['building_locality_id','parent_locality_id']:
            if not d.get(k): continue
            require(d[k] in places and d[k] != id, 'Localidade associada inexistente ou autorreferente.')
            if k == 'building_locality_id':
                require(places[d[k]]['data']['locality_type']=='building', 'Associação à edificação exige uma edificação.')
            graph[id].add(d[k])
        require(d.get('physical_condition') in {None,'unknown','intact','damaged','in_ruins','removed'}, 'Condição física inválida.')
    for e in live.values():
        if e['kind'] != 'relation': continue
        d = e['data']; typ = d.get('type'); src = d.get('from'); dst = d.get('to')
        # Legacy physical-object relations remain supported without changing meaning.
        if typ not in RELATIONS or not (src in places or dst in places): continue
        a, b = target(src), target(dst)
        if typ in {'associated_building','part_of'}:
            require(src in places and dst in places and src != dst, 'Associação exige duas localidades distintas.')
            if typ == 'associated_building':
                require(places[dst]['data']['locality_type']=='building', 'Alvo da associação deve ser edificação.')
            if d.get('review_status') != 'rejected': graph[src].add(dst)
        elif typ == 'locality_representation':
            require(dst in places and a['kind']=='feature' and a['data'].get('geometry'), 'Relação de representação inválida.')
            require(a['data'].get('generated_by') != 'outdoor-partition-v1', 'Não vincule região derivada como contorno físico.')
        elif typ == 'access_service':
            require(dst in places and a['kind']=='feature' and a['data'].get('geometry',{}).get('type')=='Point', 'Atendimento exige ponto de acesso e localidade.')
            require(d.get('mode','unknown') in {'direct','own_external_access','building_access','unknown'}, 'Modo de atendimento inválido.')
            if d.get('via_building_id'):
                require(d['via_building_id'] in places and places[d['via_building_id']]['data']['locality_type']=='building', 'Edificação intermediária inválida.')
            if d.get('mode') == 'building_access' and d.get('review_status') == 'confirmed':
                parent = d.get('via_building_id')
                require(parent in places and (places[dst]['data'].get('building_locality_id') == parent or any(
                    r['kind']=='relation' and r['data'].get('type')=='associated_building' and r['data'].get('from')==dst and r['data'].get('to')==parent and r['data'].get('review_status')=='confirmed' for r in live.values())), 'Atendimento pela edificação exige associação confirmada.')
                require(any(r.get('from')==src and r.get('to')==parent and r.get('review_status')=='confirmed' for r in services), 'A porta não atende à edificação intermediária.')
        require(d.get('review_status','pending') in {'pending','confirmed','rejected'}, 'Revisão da relação inválida.')
    visited = set()
    def visit(id, trail):
        require(id not in trail, 'Ciclo nas relações entre localidades.')
        if id in visited: return
        for parent in graph[id]: visit(parent, trail | {id})
        visited.add(id)
    for id in graph: visit(id,set())
    # Access state is independent of locality operation and publication.
    for e in live.values():
        d = e['data']
        if 'access_suitability' in d:
            require(e['kind']=='feature' and d.get('geometry',{}).get('type')=='Point','Adequação de acesso pertence a um ponto nativo.')
            from access_profile import validate
            validate(d['access_suitability'],Problem)
        if d.get('type') == 'map_metadata':
            require(e['kind']=='source' and d.get('schema_version')==1, 'Descrição de mapa incompatível.')
            require(isinstance(d.get('name'),str) and bool(d['name'].strip()) and len(d['name'])<=300, 'Nome de apresentação obrigatório.')
            for key,limit in [('description',6000),('location',300),('description_template',6000),('locality',300),('responsible',300),('sources',1500)]:
                require(d.get(key) is None or isinstance(d[key],str) and len(d[key])<=limit, 'Descrição de mapa inválida: '+key)
            require(d.get('description_mode','custom') in {'template','custom'}, 'Modo da descrição inválido.')
            if d.get('cover_photo_id'):require(target(d['cover_photo_id'])['kind']=='photo', 'Foto de apresentação inexistente.')
        if d.get('access_availability') is not None:
            require(d['access_availability'] in {'available','unavailable','unknown'}, 'Disponibilidade do acesso inválida.')
        if d.get('navigation_enabled') is not None:
            require(d['navigation_enabled'] in {'enabled','disabled','unknown'}, 'Habilitação de acesso inválida.')
        if d.get('access_priority') is not None:
            require(d['access_priority'] in {'primary','secondary','unspecified'}, 'Prioridade de acesso inválida.')

def export_state(state):
    """Authoritative, versioned editor view; no access chosen or eligibility guessed."""
    es = {e['id']:e for e in state['entities'] if not e.get('deleted')}
    places = [copy.deepcopy(e) for e in es.values() if is_locality(e)]
    ids = {e['id'] for e in places}
    rels = [copy.deepcopy(e) for e in es.values() if e['kind']=='relation' and (e['data'].get('from') in ids or e['data'].get('to') in ids)]
    access_ids = {e['data']['from'] for e in rels if e['data'].get('type')=='access_service'}
    return {'contract_version':CONTRACT,'project':state['project'],'map_metadata':[copy.deepcopy(e) for e in es.values() if e['kind']=='source' and e['data'].get('type')=='map_metadata'],'selection_policy':'same_list_for_origin_and_destination',
            'localities':places,'relations':rels,'accesses':[copy.deepcopy(es[id]) for id in sorted(access_ids) if id in es]}
