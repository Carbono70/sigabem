"""Reviewable adaptation of the Editor's explicit locality records; no geometry/name matching."""
import copy
import localities

def proposal(project):
    snapshot=project['source']['snapshot'];records=snapshot.get('locality_context',{}).get('records',[])
    native={r['id']:r for r in records if r.get('kind')=='source' and r.get('data',{}).get('type')=='locality_record'}
    localities.require(bool(native),'A fonte não contém o cadastro nativo de localidades. Importe uma revisão atual do Editor.')
    config={'contract_version':localities.VERSION,'localities':[],'accesses':[],'access_services':[],'locality_relations':[],'unit_groups':[]}
    issues=[];pois={p.get('source_id',p['id']):p for p in snapshot['pois']};accesses={};relations={}
    for identifier,r in native.items():
        d=r['data'];localities.require(d.get('schema_version')==1,'Versão de cadastro nativo ainda não suportada: '+identifier)
        item={'id':identifier,'name':d.get('name',''),'type':d.get('locality_type'),'operational_status':d.get('operational_status','unknown'),'destination_selection':d.get('destination_selection','undecided'),'representation_ids':copy.deepcopy(d.get('representation_ids',[])),'native_revision':r.get('rev'),'evidence':copy.deepcopy(d.get('evidence',{})),'description_review':d.get('description_review','unverified')}
        for key in ('short_name','description','alternate_names'):
            if d.get(key):item[key]=copy.deepcopy(d[key])
        if d.get('full_name'):item['descriptive_name']=d['full_name']
        if d.get('review_status')!='confirmed':
            if item['destination_selection']=='included':item['destination_selection']='undecided'
            issues.append({'id':identifier,'issue':'native_locality_review_pending'})
        config['localities'].append(item)
        # These are typed native fields, never the unrelated legacy building_id of a POI.
        for key,kind in [('building_locality_id','associated_building'),('parent_locality_id','part_of')]:
            parent=d.get(key)
            if parent:
                if parent not in native:issues.append({'id':identifier,'issue':'native_parent_missing','parent_id':parent});continue
                relations[(identifier,parent,kind)]={'id':identifier+':'+kind,'parent_id':parent,'child_id':identifier,'kind':kind,'review_status':'confirmed' if d.get('review_status')=='confirmed' else 'pending'}
    seen_services=set()
    for r in records:
        d=r.get('data',{})
        if r.get('kind')!='relation':continue
        if d.get('type') in ('associated_building','part_of') and d.get('from') in native and d.get('to') in native:
            kind='associated_building' if d['type']=='associated_building' else 'part_of'
            relations[(d['from'],d['to'],kind)]={'id':r['id'],'child_id':d['from'],'parent_id':d['to'],'kind':kind,'review_status':d.get('review_status','pending'),'evidence':copy.deepcopy(d.get('evidence',{}))}
        if d.get('type')!='access_service':continue
        if d.get('to') not in native:
            issues.append({'id':r['id'],'issue':'legacy_service_retained_as_context'});continue
        point=pois.get(d.get('from'))
        if not point or point.get('reference') is True:
            issues.append({'id':r['id'],'issue':'access_point_missing_or_reference','source_id':d.get('from')});continue
        source_id=point.get('source_id',point['id']);metadata=point.get('source_metadata',{})
        explicit=metadata.get('navigation_enabled')
        enabled='enabled' if explicit is True or explicit=='enabled' else 'disabled' if explicit is False or explicit=='disabled' else 'unknown' if explicit is not None else 'enabled' if point.get('active') is True else 'disabled' if point.get('active') is False else 'unknown'
        physical=metadata.get('access_availability',metadata.get('physical_availability',metadata.get('availability','unknown')))
        if physical not in ('available','unavailable','unknown'):physical='unknown'
        priority=d.get('priority',metadata.get('access_priority','unspecified'))
        if priority not in ('primary','secondary','unspecified'):priority='unspecified'
        if source_id=='final/GRG-FINAL-POI-GRA-NO-015':priority='primary'
        if source_id=='final/GRG-FINAL-POI-GRA-NO-016':priority='secondary'
        accesses[source_id]={'id':source_id,'poi_id':point['id'],'name':point['name'],'availability':physical,'navigation_enabled':enabled,'navigation_evidence':'native_navigation_enabled' if explicit is not None else 'legacy_poi_active','priority':priority,'source_metadata':copy.deepcopy(metadata),'evidence_refs':[{'relation_id':r['id'],'map_revision':snapshot['revision']}]}
        key=(source_id,d['to'])
        if key in seen_services:
            issues.append({'id':r['id'],'issue':'duplicate_explicit_service'});continue
        seen_services.add(key)
        mode=d.get('mode','unknown');mode=mode if mode in ('direct','own_external_access','building_access') else 'unknown'
        service={'id':r['id'],'access_id':source_id,'locality_id':d['to'],'mode':mode,'review_status':d.get('review_status','pending'),'evidence':copy.deepcopy(d.get('evidence',{}))}
        if mode=='building_access':service['via_building_id']=d.get('via_building_id') or native[d['to']]['data'].get('building_locality_id')
        if mode=='unknown' and service['review_status']=='confirmed':
            service['review_status']='pending';issues.append({'id':r['id'],'issue':'access_mode_pending'})
        config['access_services'].append(service)
    config['accesses']=list(accesses.values());config['locality_relations']=list(relations.values())
    # D06 identifies the two units by explicit access IDs and their registered parent, not names.
    ru_units=[];parents=[]
    for suffix in ('026','027'):
        access='final/GRG-FINAL-POI-GRA-NO-'+suffix
        candidates=[s['locality_id'] for s in config['access_services'] if s['access_id']==access and s['review_status']=='confirmed']
        if len(candidates)!=1:continue
        unit=candidates[0];parent=native[unit]['data'].get('parent_locality_id') or native[unit]['data'].get('building_locality_id')
        if parent:ru_units.append(unit);parents.append(parent)
    if len(ru_units)==2 and parents[0]==parents[1]:config['unit_groups'].append({'locality_id':parents[0],'unit_ids':ru_units,'allow_parent_access':False})
    else:issues.append({'issue':'ru_unit_group_pending','message':'Correspondência explícita RU/refeitórios/acessos incompleta; não inferida.'})
    for parent,r in native.items():
        if r['data'].get('unit_selection_required') is True and not any(g['locality_id']==parent for g in config['unit_groups']):
            children=[p['id'] for p in config['localities'] if p['type']=='unit_establishment' and any(rel['parent_id']==parent and rel['child_id']==p['id'] and rel['review_status']=='confirmed' for rel in config['locality_relations'])]
            if children:config['unit_groups'].append({'locality_id':parent,'unit_ids':children,'allow_parent_access':False})
            else:issues.append({'id':parent,'issue':'required_units_not_registered'})
    config=localities.validate(project,config)
    metadata=[copy.deepcopy(r) for r in records if r.get('kind')=='source' and r.get('data',{}).get('type')=='map_metadata']
    return {'source_revision':snapshot['revision'],'source_sha256':project['source'].get('sha256'),'configuration':config,'map_metadata':metadata,'issues':issues+localities.report(project,config)['issues'],'has_existing_configuration':project.get('locality_configuration') is not None}
