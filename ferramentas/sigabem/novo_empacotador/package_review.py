"""Human decisions over the exact non-audio prerequisites of one preparation."""
import copy
from .config import ConfigurationError,digest
from .assessment import compose as compose_assessments

FORMAT='sigabem.package-review/1'


def inventory(preparation,inspection):
    body=preparation['preparation']
    if preparation['sha256']!=digest(body):raise ConfigurationError('Preparação divergente')
    if inspection['sha256']!=digest(inspection['report']) or inspection['report']['candidate_sha256']!=body['manifest_draft']['source_info']['candidate_sha256']:
        raise ConfigurationError('Inspeção não pertence ao candidato da preparação')
    rows=[]
    def add(kind,source,level,title,target):
        if level not in ('report_only','require_review','require_resolution'):raise ConfigurationError('Política não suportada na preparação')
        row={'kind':kind,'source_id':source['id'],'source_sha256':digest(source),'level':level,'title':title,'target':target,'evidence':copy.deepcopy(source)}
        row['id']='package-finding-'+digest([preparation['sha256'],row])[:24];rows.append(row)
    for finding in body.get('missing_information_report',{}).get('findings',[]):
        add('map_information',finding,finding['policy'],'Informação do mapa: '+finding.get('parameter',finding['code']),{'segment_id':finding.get('segment_id')})
    for finding in body.get('access_suitability_report',{}).get('findings',[]):
        add('access_suitability',finding,finding['policy'],'Adequação do acesso: '+finding.get('name',finding['code']),{'poi_id':finding.get('poi_id')})
    for finding in inspection['report']['findings']:
        add('inspection',finding,finding['level'],finding['title'],copy.deepcopy(finding['target']))
    for route in body['manifest_draft']['routes']:
        add('route_field_review',{'id':route['id'],'route_sha256':digest(route)},'require_review',
            'Conferência de campo do trajeto: '+route['title'],{'route_id':route['id']})
    return {'format':'sigabem.package-review-inventory/1','preparation_key':preparation['key'],'preparation_sha256':preparation['sha256'],
        'inspection_key':inspection['key'],'inspection_sha256':inspection['sha256'],'items':rows}


def compose(preparation,inspection,previous,changes,actor,reason,created_at):
    inv=inventory(preparation,inspection);lookup={row['id']:row for row in inv['items']}
    for change in changes if isinstance(changes,list) else []:
        item=lookup.get(change.get('finding_id')) if isinstance(change,dict) else None
        if item and item['kind']=='route_field_review' and change.get('status')=='accepted_exception':
            raise ConfigurationError('Conferência de campo do trajeto exige análise com evidências; não admite exceção genérica')
    proxy={'findings':inv['items']}
    old=None
    if previous:
        value=previous['review']
        if value['preparation_sha256']!=preparation['sha256'] or value['inventory_sha256']!=digest(inv):raise ConfigurationError('Revisão pertence a outra preparação ou inventário')
        old=copy.deepcopy(previous);old['review']={k:v for k,v in value.items() if k not in ('preparation_sha256','preparation_key','inventory_sha256','method_version','parent_record_sha256')}
        old['review']['format']='sigabem.inspection-assessment/1'
        # The underlying assessment history hashes are kept separately to preserve
        # exact compose semantics without granting any package-level approval.
        old['sha256']=value['assessment_body_sha256'];old['review'].pop('assessment_body_sha256',None)
    inner=compose_assessments(preparation['key'],proxy,old,changes,actor,reason,created_at)
    value={**inner['review'],'format':FORMAT,'method_version':'package-review/1','preparation_sha256':preparation['sha256'],'preparation_key':preparation['key'],'parent_record_sha256':previous['sha256'] if previous else None,
        'inventory_sha256':digest(inv),'assessment_body_sha256':inner['sha256']}
    return {'key':inner['key'],'revision':inner['revision'],'sha256':digest(value),'review':value}


def decisions_for(preparation,inspection,review):
    inv=inventory(preparation,inspection)
    if review is None:return inv,{}
    value=review['review']
    if review['sha256']!=digest(value) or value['preparation_sha256']!=preparation['sha256'] or value['inventory_sha256']!=digest(inv):raise ConfigurationError('Decisões não pertencem às fontes exatas da preparação')
    return inv,{d['finding_id']:d for d in value['assessments']}


def handled(item,decision):
    status=decision.get('status') if decision else None
    if status=='needs_change':return False
    if item['level']=='report_only':return True
    if item['level']=='require_resolution':return False
    if item['kind']=='route_field_review':return status=='reviewed'
    return status in ('reviewed','accepted_exception')
