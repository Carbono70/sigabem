"""Explicit package-side locality overlay; never migrates the editor or guesses links."""
import copy

VERSION = 'localities-v1'
UNIT_FEATURE = 'locality-units-v1'

def require(ok, message):
    if not ok: raise ValueError(message)

def validate(project, value):
    require(isinstance(value, dict) and value.get('contract_version') == VERSION, 'Contrato de localidades inválido.')
    value = copy.deepcopy(value)
    groups = {}
    for key in ('localities', 'accesses', 'access_services', 'locality_relations'):
        rows = value.get(key, [])
        require(isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get('id'), str) and r['id'].strip() for r in rows), 'IDs inválidos: '+key)
        require(len({r['id'] for r in rows}) == len(rows), 'IDs duplicados: '+key)
        groups[key] = {r['id']: r for r in rows}
        value[key] = rows
    places, accesses = groups['localities'], groups['accesses']
    pois = {p['id']: p for p in project['source']['snapshot']['pois']}
    for place in places.values():
        require(isinstance(place.get('name'), str) and place['name'].strip(), 'Nome de localidade obrigatório.')
        require(place.get('type') in ('building', 'structure', 'area', 'unit_establishment'), 'Tipo de localidade inválido.')
        require(place.get('operational_status') in ('active', 'inactive', 'unknown'), 'Operação inválida.')
        require(place.get('destination_selection') in ('included', 'excluded', 'undecided'), 'Seleção de destino inválida.')
        if 'origin_selection' in place:require(place['origin_selection'] in ('included','excluded','undecided'),'Seleção de origem inválida.')
        for key in ('short_name','descriptive_name','full_name'):
            require(place.get(key) is None or isinstance(place[key],str) and place[key].strip(), 'Identificação inválida: '+key)
        require(not any(key in place for key in ('parent_id','building_id')), 'Configure associações em locality_relations, nunca em campos legados da localidade.')
    for access in accesses.values():
        require(access.get('poi_id') in pois, 'Acesso exige POI explícito da fonte.')
        require(pois[access['poi_id']].get('reference') is not True, 'Ponto cadastrado como referência não pode ser promovido a acesso; revise a fonte explicitamente.')
        require(access['id'] == pois[access['poi_id']].get('source_id', access['poi_id']), 'ID do acesso deve preservar o ID do ponto da fonte.')
        require(access.get('availability') in ('available', 'unavailable', 'unknown'), 'Disponibilidade inválida.')
        require(access.get('navigation_enabled') in ('enabled', 'disabled', 'unknown'), 'Habilitação inválida.')
        require(access.get('priority') in ('primary', 'secondary', 'unspecified'), 'Prioridade inválida.')
        require(isinstance(access.get('conditions',[]),list) and all(isinstance(c,str) and c.strip() for c in access.get('conditions',[])), 'Condições do acesso inválidas.')
    require(len({a['poi_id'] for a in accesses.values()}) == len(accesses), 'POI de acesso duplicado.')
    for service in groups['access_services'].values():
        require(service.get('access_id') in accesses and service.get('locality_id') in places, 'Atendimento referencia entidade inexistente.')
        require(service.get('mode') in ('direct', 'own_external_access', 'building_access', 'unknown'), 'Modo de atendimento inválido.')
        require(service.get('review_status') in ('pending', 'confirmed', 'rejected'), 'Revisão de atendimento inválida.')
        if 'priority' in service: require(service['priority'] in ('primary','secondary','unknown'), 'Prioridade de atendimento inválida.')
    graph = {key: [] for key in places}
    for rel in groups['locality_relations'].values():
        require(rel.get('parent_id') in places and rel.get('child_id') in places, 'Relação de localidades inexistente.')
        require(rel.get('kind') in ('associated_building', 'part_of'), 'Relação inválida.')
        require(rel.get('review_status') in ('pending', 'confirmed', 'rejected'), 'Revisão de relação inválida.')
        if rel['kind'] == 'associated_building': require(places[rel['parent_id']]['type'] == 'building' and places[rel['child_id']]['type']=='unit_establishment', 'Associação exige edificação e unidade.')
        if rel['review_status'] != 'rejected': graph[rel['child_id']].append(rel['parent_id'])
    def visit(key, trail):
        require(key not in trail, 'Ciclo entre localidades.')
        for parent in graph[key]: visit(parent, trail | {key})
    for key in graph: visit(key, set())
    unit_groups=value.setdefault('unit_groups',[])
    require(isinstance(unit_groups,list),'Grupos de unidades inválidos.')
    parent_ids=set()
    for group in unit_groups:
        require(isinstance(group,dict) and group.get('locality_id') in places and isinstance(group.get('unit_ids'),list),'Grupo de unidades inválido.')
        require(group['locality_id'] not in parent_ids,'Grupo de unidades duplicado.')
        parent_ids.add(group['locality_id'])
        require(group.get('allow_parent_access') is False,'Esta implementação exige escolha de unidade, sem chegada genérica ao agrupador.')
        require(bool(group['unit_ids']) and all(isinstance(i,str) for i in group['unit_ids']) and len(set(group['unit_ids']))==len(group['unit_ids']),'Grupo vazio, unidades repetidas ou inválidas.')
        for child in group['unit_ids']:
            require(child in places and child!=group['locality_id'] and places[child]['type']=='unit_establishment','Unidade inexistente ou incompatível.')
            require(any(r['parent_id']==group['locality_id'] and r['child_id']==child and r['review_status']=='confirmed' for r in groups['locality_relations'].values()),'Grupo exige associação explicitamente confirmada.')
    require(not any(child in parent_ids for group in unit_groups for child in group['unit_ids']),'Grupos aninhados não suportados pelo contrato do app.')
    for service in groups['access_services'].values():
        if service['mode'] != 'building_access' or service['review_status'] != 'confirmed': continue
        building = service.get('via_building_id')
        require(any(r['parent_id'] == building and r['child_id'] == service['locality_id'] and r['kind'] == 'associated_building' and r['review_status'] == 'confirmed' for r in groups['locality_relations'].values()), 'Falta associação confirmada à edificação.')
        require(any(r['access_id'] == service['access_id'] and r['locality_id'] == building and r['review_status'] == 'confirmed' for r in groups['access_services'].values()), 'Acesso não atende à edificação indicada.')
    return value

def unit_children(value, locality_id, offered_only=False):
    ids={child for group in value.get('unit_groups',[]) if group['locality_id']==locality_id for child in group['unit_ids']}
    return [p for p in value['localities'] if p['id'] in ids and p['type']=='unit_establishment' and (not offered_only or p['destination_selection']=='included' and p['operational_status']!='inactive')]

def requires_unit_selection(value):
    return bool(value.get('unit_groups'))

def resolve_unit(value, locality_id, unit_id=None, *, role='destination', project=None):
    places={p['id']:p for p in value['localities']}
    require(locality_id in places,'Localidade inexistente.')
    import source_context
    field='destination_selection'
    require(places[locality_id]['operational_status']!='inactive' and (places[locality_id].get(field)=='included' or project is not None and 'selected_locality_ids' in project and locality_id in __import__('locality_selection').selected(project)),'Localidade fora da lista compartilhada de origem e destino.')
    children=unit_children(value,locality_id)
    if not children:
        require(unit_id is None,'Esta localidade não possui a unidade vinculada informada.')
        return locality_id
    require(unit_id is not None,'Escolha explicitamente uma unidade vinculada antes de buscar acessos.')
    require(any(p['id']==unit_id and p['operational_status']!='inactive' and (p.get(field)=='included' or project is not None and 'selected_locality_ids' in project and p['id'] in __import__('locality_selection').effective(project)) for p in unit_children(value,locality_id)),'Unidade não vinculada, inativa ou fora da curadoria.')
    require(not unit_children(value,unit_id),'Selecione também a próxima unidade vinculada; não há chegada automática ao agrupador.')
    return unit_id

def eligible(project, value, locality_id, role='destination', *, require_node=True):
    if 'selected_locality_ids' in project:
        import locality_selection
        if locality_id not in locality_selection.effective(project):return []
    place = next((r for r in value['localities'] if r['id'] == locality_id), None)
    require(place is not None, 'Localidade inexistente.')
    if unit_children(value,locality_id):return []
    import source_context
    field='destination_selection'
    if place['operational_status'] == 'inactive' or ('selected_locality_ids' not in project and place.get(field) != 'included'): return []
    ids = {s['access_id'] for s in value['access_services'] if s['locality_id'] == locality_id and s['review_status'] == 'confirmed'}
    pois = {p['id']: p for p in project['source']['snapshot']['pois']}
    def source_allows(a):
        if not source_context.role_review_required(project):return True
        poi=pois[a['poi_id']]
        return poi.get('active') is not False and poi.get('reference') is not True and ('selected_locality_ids' in project or poi.get('destination') is not False)
    return sorted([a for a in value['accesses'] if a['id'] in ids and a['availability'] != 'unavailable' and a['navigation_enabled'] == 'enabled' and (not require_node or pois[a['poi_id']].get('source_node_id')) and source_allows(a)], key=lambda a: (a['priority'] != 'primary', a['priority'] == 'unspecified', a['id']))

def report(project, value):
    value = validate(project, value)
    issues = []
    for place in value['localities']:
        import source_context
        if place['destination_selection'] == 'undecided': issues.append({'id': place['id'], 'issue': 'destination_undecided'})
        if unit_children(value,place['id']):
            issues.append({'id':place['id'],'issue':'unit_selection_required'})
            if not unit_children(value,place['id'],True):issues.append({'id':place['id'],'issue':'no_curated_unit'})
        elif place['destination_selection'] == 'included' and not eligible(project, value, place['id']): issues.append({'id': place['id'], 'issue': 'no_eligible_access'})
    served = {s['access_id'] for s in value['access_services'] if s['review_status'] == 'confirmed'}
    for a in value['accesses']:
        if a['id'] not in served: issues.append({'id': a['id'], 'issue': 'association_pending'})
        if a['availability'] == 'unknown': issues.append({'id': a['id'], 'issue': 'availability_unknown'})
    linked = {a['poi_id'] for a in value['accesses']}
    for poi in project['source']['snapshot']['pois']:
        if poi['id'] not in linked: issues.append({'id': poi['id'], 'issue': 'legacy_unassociated'})
    return {'configuration': value, 'issues': issues}

def manifest_extension(project):
    value = validate(project, project['locality_configuration'])
    import locality_selection
    selected = set(locality_selection.access_pois(project) if 'selected_locality_ids' in project else project.get('selected_poi_ids', []))
    if 'selected_locality_ids' not in project:require(all(a['poi_id'] in selected for a in value['accesses']), 'Selecione os POIs de todos os acessos configurados antes de exportar.')
    for route in project['routes']:
        for endpoint in ('origin', 'destination'):
            require(route[endpoint] in selected,'Trajeto usa localidade fora da seleção deste pacote.')
            access = next((a for a in value['accesses'] if a['poi_id'] == route[endpoint]), None)
            require(access is not None, 'Trajeto com extremo legado sem associação revisada à localidade.')
            role='origin' if endpoint=='origin' else 'destination'
            require(any(a['poi_id']==route[endpoint] for place in value['localities'] for a in eligible(project,value,place['id'],role)), 'Trajeto usa acesso desabilitado, indisponível ou sem curadoria do papel correspondente.')
            if route.get(endpoint+'_locality_id'):
                if route.get(endpoint+'_parent_locality_id'):
                    require(resolve_unit(value,route[endpoint+'_parent_locality_id'],route[endpoint+'_locality_id'],role=role,project=project)==route[endpoint+'_locality_id'],'Unidade do trajeto inválida.')
                require(any(a['poi_id'] == route[endpoint] for a in eligible(project,value,route[endpoint+'_locality_id'],role)), 'Trajeto com atendimento de localidade inválido.')
    import source_context
    return {**value, 'selection_policy':source_context.SELECTION_POLICY,'issues': report(project, value)['issues']}

def navigation_extension(project):
    """Adapter to the application's locality-navigation-v1, preserving review overlay separately."""
    value = manifest_extension(project)
    places = copy.deepcopy(value['localities'])
    if 'selected_locality_ids' in project:
        import locality_selection
        chosen=set(locality_selection.effective(project))|set(locality_selection.selected(project))
        for place in places:
            place['source_destination_selection']=place['destination_selection']
            place['destination_selection']='included' if place['id'] in chosen else 'excluded'
    for place in places:
        for key in ('short_name','descriptive_name','description','full_name'):
            if place.get(key) is None:place.pop(key,None)
    for rel in value['locality_relations']:
        if rel['review_status'] != 'confirmed': continue
        place = next(p for p in places if p['id'] == rel['child_id'])
        key = 'building_id' if rel['kind'] == 'associated_building' else 'parent_id'
        require(key not in place or place[key] == rel['parent_id'], 'Contrato do app admite apenas um vínculo por tipo; revisar associação.')
        place[key] = rel['parent_id']
    services=[]; access_map={a['id']:a for a in value['accesses']}
    for s in value['access_services']:
        if s['review_status'] != 'confirmed':continue
        require(s['mode'] != 'unknown', 'Atendimento confirmado exige modo definido antes de exportar.')
        a=access_map[s['access_id']]
        item={'id':s['id'],'locality_id':s['locality_id'],'poi_id':a['poi_id'],'priority':s.get('priority',a['priority']),'mode':s['mode']}
        if item['priority']=='unspecified':item['priority']='unknown'
        if s['mode']=='building_access':item['via_building_id']=s['via_building_id']
        require(not any(x['locality_id']==item['locality_id'] and x['poi_id']==item['poi_id'] for x in services),'Atendimento duplicado.')
        services.append(item)
    served={s['poi_id'] for s in services}
    if 'selected_locality_ids' not in project:require(all(a['poi_id'] in served for a in value['accesses']), 'Acessos sem atendimento confirmado: revise antes de exportar.')
    accesses=[{'id':a['id'],'poi_id':a['poi_id'],'availability':a['availability'],'navigation_enabled':a['navigation_enabled']=='enabled','navigation_review':a['navigation_enabled'],'conditions':a.get('conditions',[])} for a in value['accesses'] if 'selected_locality_ids' not in project or a['poi_id'] in served]
    import source_context
    for place in places:place['origin_selection']=place['destination_selection']
    if source_context.role_review_required(project):
        pois={p['id']:p for p in project['source']['snapshot']['pois']}
        for a in accesses:
            poi=pois[a['poi_id']]
            if poi.get('active') is False or poi.get('reference') is True or ('selected_locality_ids' not in project and poi.get('destination') is False):a['navigation_enabled']=False
    # Wire spelling agreed by the native Editor and the application. Internal
    # review policy identifiers remain unchanged in locality_catalog/role_review.
    return {'schema_version':3,'selection_policy':'same_list_for_origin_and_destination','localities':places,'accesses':accesses,'services':services,'unit_groups':copy.deepcopy(value['unit_groups'])}

def ru_proposal(project):
    """D06 reviewed fragment, merged without overwriting prior configuration."""
    value=validate(project,project.get('locality_configuration',{'contract_version':VERSION}))
    places=[{'id':'sigabem:locality:ru','name':'Restaurante Universitário','short_name':'RU','descriptive_name':'Restaurante Universitário do Gragoatá','alternate_names':['Bandejão']},
            {'id':'sigabem:locality:ru:ref1','name':'Refeitório 1','short_name':'Ref1','descriptive_name':'Restaurante Universitário — Refeitório 1'},
            {'id':'sigabem:locality:ru:ref2','name':'Refeitório 2','short_name':'Ref2','descriptive_name':'Restaurante Universitário — Refeitório 2'}]
    def add(group,row):
        require(not any(x['id']==row['id'] for x in value[group]),'Entidade D06 já configurada: preserve e revise '+row['id'])
        value[group].append(row)
    for place in places:add('localities',{**place,'type':'unit_establishment','operational_status':'unknown','destination_selection':'undecided'})
    for number,suffix in [(1,'026'),(2,'027')]:
        identifier='final/GRG-FINAL-POI-GRA-NO-'+suffix
        poi=next((p for p in project['source']['snapshot']['pois'] if p.get('source_id',p['id'])==identifier),None)
        require(poi is not None,'Acesso D06 ausente na fonte: '+identifier)
        require(not any(a['poi_id']==poi['id'] for a in value['accesses']),'Acesso D06 já configurado; associe manualmente sem duplicar: '+identifier)
        add('accesses',{'id':identifier,'poi_id':poi['id'],'availability':'unknown','navigation_enabled':'unknown','priority':'primary'})
        add('access_services',{'id':'d06:ru:ref'+str(number)+':access','access_id':identifier,'locality_id':'sigabem:locality:ru:ref'+str(number),'mode':'direct','review_status':'confirmed'})
        add('locality_relations',{'id':'d06:ru:ref'+str(number),'parent_id':'sigabem:locality:ru','child_id':'sigabem:locality:ru:ref'+str(number),'kind':'part_of','review_status':'confirmed'})
    value['unit_groups'].append({'locality_id':'sigabem:locality:ru','unit_ids':['sigabem:locality:ru:ref1','sigabem:locality:ru:ref2'],'allow_parent_access':False})
    return validate(project,value)

def iacs_proposal(project):
    """D01 explicit IDs only. Caller must preview and save, never automatic."""
    points = project['source']['snapshot']['pois']
    accesses = []
    for suffix, name, priority in [('015','Entrada Principal do IACS','primary'),('016','Entrada da Orla do IACS','secondary')]:
        identifier = 'final/GRG-FINAL-POI-GRA-NO-'+suffix
        poi = next((p for p in points if p.get('source_id',p['id']) == identifier),None)
        require(poi is not None,'Ponto D01 ausente na fonte: '+identifier)
        accesses.append({'id':identifier,'poi_id':poi['id'],'name':name,'priority':priority,'availability':'unknown','navigation_enabled':'enabled'})
    return {'contract_version':VERSION,'localities':[{'id':'sigabem:locality:iacs','name':'IACS','type':'unit_establishment','operational_status':'unknown','destination_selection':'included'}], 'accesses':accesses,'access_services':[{'id':'d01:iacs:'+str(i),'access_id':a['id'],'locality_id':'sigabem:locality:iacs','mode':'direct','review_status':'confirmed'} for i,a in enumerate(accesses)],'locality_relations':[]}
