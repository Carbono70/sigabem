"""Versioned evidence transport, not a native locality migration or origin policy."""
import copy

CONTRACT='editor-locality-context-v1'
ROLE_FEATURE='locality-roles-v1'
SELECTION_POLICY='shared-destinations-v1'

def from_records(records):
    # Keep identities/revisions, geometry and explicit relations. Never convert building_id.
    return {'contract_version':CONTRACT,'schema_version':1,'origin_policy_status':SELECTION_POLICY,
            'records':[copy.deepcopy(r) for r in records if r.get('kind') not in ('node','photo','label') and r.get('layer_id') not in ('rotas','ruas')]}

def role_review_required(project):
    return (project.get('source') or {}).get('snapshot',{}).get('locality_context',{}).get('contract_version')==CONTRACT or any('origin_selection' in p for p in (project.get('locality_configuration') or {}).get('localities',[]))

def destination_state(project,poi_id):
    snapshot=project['source']['snapshot'];poi=next(p for p in snapshot['pois'] if p['id']==poi_id)
    if 'selected_locality_ids' in project:
        import locality_selection
        if poi_id not in locality_selection.access_pois(project):return 'excluded'
    if role_review_required(project) and (poi.get('reference') is True or ('selected_locality_ids' not in project and poi.get('destination') is False)):return 'excluded'
    if project.get('locality_configuration') is not None:
        import localities
        c=localities.validate(project,project['locality_configuration'])
        return 'included' if any(a['poi_id']==poi_id for p in c['localities'] for a in localities.eligible(project,c,p['id'],require_node=False)) else 'excluded'
    if role_review_required(project):
        if poi.get('reference') is True:return 'excluded'
        if poi.get('destination') is False:return 'excluded'
        if poi.get('active') is False:return 'unavailable'
        return 'undecided' if poi.get('destination') is not True else 'included'
    return 'included'  # Existing snapshots keep the legacy manual selection contract.

def origin_state(project,poi_id):
    # Confirmed provisional policy. Historical origin_selection is retained, never an exception.
    return destination_state(project,poi_id)

def endpoint_issue(project,poi_id,role):
    if role=='destination':
        state=destination_state(project,poi_id)
        if state in ('excluded','unavailable'):return 'Ponto fora dos destinos ou indisponível; preserve-o como contexto, sem promovê-lo a chegada.'
        if role_review_required(project) and state=='undecided':return 'Curadoria de destino pendente de revisão explícita.'
    else:
        state=origin_state(project,poi_id)
        if state=='undecided':return 'Curadoria da lista compartilhada de origem e destino ainda pendente.'
        if state=='excluded':return 'Ponto fora da lista compartilhada de origem e destino.'
        if state=='unavailable':return 'Origem cadastrada, mas sem acesso habilitado disponível.'
    return None

def issues(project):
    if not role_review_required(project):return []
    result=[{'issue':'shared_origin_destination_list','message':'Regra provisória: mesma lista para origem e destino, sem exceções por papel.'},
            {'issue':'native_locality_review_pending','message':'Metadados e relações transportados como evidência; revisar configuração nativa do Empacotador explicitamente.'}]
    for r in project['source']['snapshot'].get('locality_context',{}).get('records',[]):
        if r.get('kind')=='relation':
            d=r.get('data',{})
            if d.get('review_status')!='confirmed':result.append({'id':r['id'],'issue':'relation_review_pending'})
            if d.get('type')=='landmark_reference':result.append({'id':r['id'],'issue':'landmark_not_access','from':d.get('from'),'to':d.get('to')})
    for poi in project['source']['snapshot']['pois']:
        metadata=poi.get('source_metadata',{})
        if (metadata.get('navigation_link') or {}).get('physical_verification')=='unknown':result.append({'id':poi['id'],'issue':'physical_link_verification_unknown'})
        if not poi.get('source_node_id') and poi.get('reference') is not True:result.append({'id':poi['id'],'issue':'explicit_navigation_node_missing'})
    return result

def summary(project):
    context=project['source']['snapshot'].get('locality_context')
    if context is None:return {'status':'legacy_source_without_locality_context','issues':issues(project)}
    records=context['records']
    return {'contract_version':CONTRACT,'source_revision':project['source']['snapshot']['revision'],'origin_policy_status':SELECTION_POLICY,'record_count':len(records),
            'relations':[copy.deepcopy(r) for r in records if r.get('kind')=='relation'], 'issues':issues(project)}
