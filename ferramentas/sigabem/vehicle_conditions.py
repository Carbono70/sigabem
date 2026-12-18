"""Explicit attribute observations, independent of geometry, topology and release."""
from datetime import datetime,timezone
import copy

CONTRACT='sigabem.vehicle-conditions/2'
POLICY_ID='policy/vehicle-conditions'
TYPES={'street','parking_access','other','unknown'}
LABELS={'street':'Rua','parking_access':'Entrada/saída de estacionamento','other':'Outro','unknown':'Não identificado'}

def policy():
    return {'type':'vehicle_conditions_policy','contract_version':CONTRACT,'fields':{'vehicle_crossing':'boolean|null|absent','vehicle_crossing_type':sorted(TYPES)},'deprecated_fields':['parking_access','vehicle_risk'],'presence_applies_when':'type=route and rua!=true','roads':'not_applicable; preserve any historical attributes without requiring resolution','type_applies_when':'rua!=true and vehicle_crossing=true','legacy_preservation':'raw fields and vehicle_conditions_legacy; never infer street from parking_access=false','authorized_by':'Ricardo'}

def snapshot(entity,at):
    fields={k:copy.deepcopy(v) for k,v in entity['data'].items() if k in {'vehicle_crossing','parking_access','vehicle_risk','vehicle_conditions_review','vehicle_crossing_type','vehicle_crossing_type_review','vehicle_crossing_rule'}}
    return {'source_id':entity['id'],'source_revision':entity['rev'],'captured_at':at,'values':fields,'reason':'Simplificação autorizada: preservar cadastro e evidências anteriores.'}

def migrated(entity,at):
    d=copy.deepcopy(entity['data'])
    if d.get('vehicle_conditions_contract')==CONTRACT:return d
    d['vehicle_conditions_contract']=CONTRACT
    if any(k in d for k in ['parking_access','vehicle_risk']):
        d['vehicle_conditions_legacy']=[*d.get('vehicle_conditions_legacy',[]),snapshot(entity,at)]
        if d.get('rua') is not True and d.get('vehicle_crossing') is True and d.get('parking_access') is True and d.get('vehicle_crossing_type') in {None,'unknown'}:
            review=d.get('vehicle_conditions_review',{})
            d['vehicle_crossing_type']='parking_access'
            d['vehicle_crossing_type_review']={'origin':'legacy_parking_access','source_entity_id':entity['id'],'source_entity_revision':entity['rev'],'source_review':copy.deepcopy(review),'review_status':'imported_requires_review' if str(review.get('reviewed_by','')).startswith('Regra automática') else 'inherited_observation'}
    return d

def projection(data):
    value=data.get('vehicle_crossing');typ=data.get('vehicle_crossing_type') or 'unknown';issues=[]
    if data.get('rua') is True:return {'contract_version':data.get('vehicle_conditions_contract'),'applicable':False,'not_applicable_reason':'road_segment','vehicle_crossing':value,'vehicle_crossing_type':typ,'type_applicable':False,'type_label':'Não se aplica: segmento de rua','issues':[]}
    if value is not True and typ!='unknown':issues.append('type_without_confirmed_crossing')
    if data.get('vehicle_crossing_type_review',{}).get('review_status')=='imported_requires_review':issues.append('legacy_type_evidence_requires_review')
    return {'contract_version':data.get('vehicle_conditions_contract'),'applicable':True,'vehicle_crossing':value,'vehicle_crossing_type':typ,'type_applicable':value is True,'type_label':LABELS.get(typ,'Não identificado') if value is True else 'Não se aplica' if value is False else 'Aguardando definição da passagem','issues':issues}

def reconcile_type(data,entity,at):
    if data.get('vehicle_crossing') is not True and data.get('vehicle_crossing_type') not in {None,'unknown'}:
        data['vehicle_conditions_history']=[*data.get('vehicle_conditions_history',[]),snapshot(entity,at)]
        data['vehicle_crossing_type']='unknown';data.pop('vehicle_crossing_type_review',None)

def migration_plan(state,at=None):
    at=at or datetime.now(timezone.utc).isoformat(timespec='milliseconds');changes=[]
    for e in state['entities']:
        if e.get('deleted') or e['kind']!='feature' or e['data'].get('type')!='route' or not any(k in e['data'] for k in ['parking_access','vehicle_risk']):continue
        data=migrated(e,at)
        if data!=e['data']:changes.append({'id':e['id'],'kind':e['kind'],'layer_id':e['layer_id'],'expected_rev':e['rev'],'data':data})
    source=next((e for e in state['entities'] if e['id']==POLICY_ID and not e.get('deleted')),None)
    if not source or source['data']!=policy():changes.append({'id':POLICY_ID,'kind':'source','layer_id':None,'expected_rev':source['rev'] if source else 0,'data':policy()})
    return changes

def prepare(req,state,Problem):
    if req.get('expected_project_revision')!=state['project']['revision']:raise Problem('O mapa mudou. O preenchimento foi mantido; reabra para conferir a revisão atual.',409)
    e=next((e for e in state['entities'] if e['id']==req.get('id') and not e.get('deleted')),None)
    if not e or e['kind']!='feature' or e['data'].get('type')!='route':raise Problem('Segmento inexistente.')
    if e['data'].get('rua') is True:raise Problem('A pergunta sobre passagem de veículos não se aplica a segmentos de rua.')
    if req.get('expected_rev')!=e['rev']:raise Problem('O segmento mudou. Reabra para conferir a revisão atual.',409)
    at=datetime.now(timezone.utc).isoformat(timespec='milliseconds');d=migrated(e,at);value=req.get('vehicle_crossing');typ=req.get('vehicle_crossing_type') or 'unknown'
    if value is not None and type(value) is not bool:raise Problem('Informe sim, não ou não informado.')
    if not isinstance(typ,str) or typ not in TYPES:raise Problem('Tipo de passagem inválido.')
    if value is not True:typ='unknown'
    evidence=req.get('evidence','').strip();author=req.get('reviewed_by','').strip()
    if (value is not None or typ!='unknown') and (not evidence or not author):raise Problem('Informe a evidência e o responsável para salvar.')
    if d.get('vehicle_crossing_type') not in {None,'unknown'} and d.get('vehicle_crossing_type')!=typ:
        d['vehicle_conditions_history']=[*d.get('vehicle_conditions_history',[]),snapshot(e,at)]
    d.update(vehicle_crossing=value,vehicle_crossing_type=typ,vehicle_conditions_review={'scope':'attributes_only','evidence':evidence,'reviewed_by':author,'reviewed_at':at})
    if typ!='unknown':d['vehicle_crossing_type_review']={'origin':'manual_review','evidence':evidence,'reviewed_by':author,'reviewed_at':at,'review_status':'recorded_observation'}
    else:d.pop('vehicle_crossing_type_review',None)
    if d.get('vehicle_crossing_rule'):
        d['vehicle_crossing_rule_history']=[*d.get('vehicle_crossing_rule_history',[]),copy.deepcopy(d.pop('vehicle_crossing_rule'))]
    validate(d,Problem)
    return {'contract_version':CONTRACT,'project_revision':state['project']['revision'],'changes':[{'id':e['id'],'kind':e['kind'],'layer_id':e['layer_id'],'expected_rev':e['rev'],'data':d}]}

def validate_change(before,after,Problem):
    if not before or after.get('deleted') or before['data'].get('vehicle_conditions_contract')!=CONTRACT:return
    for key in ['parking_access','vehicle_risk']:
        old=before['data'];new=after['data']
        if (key in old)!=(key in new) or old.get(key)!=new.get(key):raise Problem('O campo antigo é histórico e foi preservado. Recarregue o Editor e use presença e tipo de passagem.')

def validate(data, Problem):
    version=data.get('vehicle_conditions_contract')
    if version is not None and version!=CONTRACT:raise Problem('Contrato de circulação de veículos desconhecido.')
    typ=data.get('vehicle_crossing_type')
    if typ is not None and (not isinstance(typ,str) or typ not in TYPES):raise Problem('Tipo de passagem de veículos inválido.')
    if typ not in {None,'unknown'} and data.get('vehicle_crossing') is not True:raise Problem('Tipo de passagem exige presença confirmada de veículos.')
    rule=data.get('vehicle_crossing_rule')
    if rule is not None:
        if not isinstance(rule,dict) or rule.get('contract_version')!='sigabem.vehicle-crossing-rules/1' or rule.get('scope')!='vehicle_crossing_only' or rule.get('status') not in {'automatic','supported_existing','conflict','withdrawn','manual_retained'}:
            raise Problem('Proveniência da regra de passagem de veículos inválida.')
        if rule.get('value') is not None and type(rule['value']) is not bool:raise Problem('Valor derivado de passagem de veículos inválido.')
        if not isinstance(rule.get('road_evidence'),list) or not isinstance(rule.get('signature'),str):raise Problem('Evidência da regra de passagem de veículos inválida.')
    for key in ('vehicle_crossing','parking_access'):
        if data.get(key) is not None and type(data[key]) is not bool:
            raise Problem('Informe presente, ausente ou desconhecido: '+key)
    if data.get('vehicle_risk') not in (None,'present','absent','unknown'):
        raise Problem('Classificação de risco de veículos inválida.')
    explicit=(type(data.get('vehicle_crossing')) is bool or typ not in {None,'unknown'}) if version==CONTRACT else any(type(data.get(k)) is bool for k in ('vehicle_crossing','parking_access')) or data.get('vehicle_risk') in ('present','absent')
    review=data.get('vehicle_conditions_review')
    if review is None and not explicit:return
    if not isinstance(review,dict) or review.get('scope')!='attributes_only':
        raise Problem('A classificação de veículos exige evidência de atributos.')
    for key in ('evidence','reviewed_by'):
        if not isinstance(review.get(key,''),str) or (explicit and not review.get(key,'').strip()):
            raise Problem('Informe evidência e responsável pela classificação de veículos.')
    try:
        date=datetime.fromisoformat(review['reviewed_at'].replace('Z','+00:00'))
        if date.tzinfo is None:raise ValueError()
    except (KeyError,TypeError,ValueError,AttributeError):
        raise Problem('Data da classificação de veículos inválida.')
