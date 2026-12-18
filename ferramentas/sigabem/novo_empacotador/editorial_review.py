"""Human editorial decisions over exact immutable instruction/phase content."""
import copy
import re
from collections import Counter
from datetime import datetime
from .config import ConfigurationError,digest

FORMAT='sigabem.editorial-review/1'
CHECKS=('language','sequence','factual_context')
STATUSES=('pending','needs_change','approved')


def inventory(adaptation):
    fields=adaptation['manifest_fields'];items=[]
    routes={iid:r['id'] for r in fields['routes'] for iid in r['instruction_ids']}
    for kind,values in (('instruction',fields['instructions']),('navigation_text',fields['navigation_texts']['entries'])):
        for value in values:
            items.append({'id':value['id'],'kind':kind,'route_id':value.get('target_id') if kind=='navigation_text' else routes[value['id']],
                'section_id':value.get('section_id'),'purpose':value.get('purpose',value.get('source_event_kind')),
                'text':value['text'],'source_sha256':digest(value)})
    return items


def required_text(value,name,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ConfigurationError(f'{name}: informe texto de até {limit} caracteres')
    return value.strip()


def normalize(items,change):
    if not isinstance(change,dict) or set(change)!={'item_id','status','note','evidence','checks'}:raise ConfigurationError('Revisão editorial exige item, estado, nota, evidências e verificações')
    item=items.get(change['item_id']) if isinstance(change['item_id'],str) else None
    if item is None:raise ConfigurationError('Item editorial não pertence à adaptação')
    if not isinstance(change['status'],str) or change['status'] not in STATUSES:raise ConfigurationError('Estado editorial: pending, needs_change ou approved')
    checks=change['checks']
    if not isinstance(checks,dict) or set(checks)!=set(CHECKS) or any(type(v) is not bool for v in checks.values()):raise ConfigurationError('Informe verificações explícitas de linguagem, sequência e contexto factual')
    evidence=change['evidence']
    if not isinstance(evidence,list) or len(evidence)>20:raise ConfigurationError('Informe até 20 referências de evidência')
    evidence=[required_text(v,'Evidência',2000) for v in evidence]
    if len(set(evidence))!=len(evidence):raise ConfigurationError('Evidências duplicadas')
    if change['status']=='approved':
        content=item['text']
        if not isinstance(content,str) or not content.strip() or re.search(r'\bXX\b|\bBloco X\b|\bN metros\b|\bmais de N\b',content):raise ConfigurationError('Texto ausente ou com marcador não resolvido não pode receber aprovação editorial')
        if not all(checks.values()) or not evidence:raise ConfigurationError('Aprovação editorial exige as três verificações e evidências')
    return {'item_id':item['id'],'source_sha256':item['source_sha256'],'status':change['status'],'note':required_text(change['note'],'Nota editorial',4000),'evidence':evidence,'checks':copy.deepcopy(checks)}


def summary(items,decisions):
    states=Counter(decisions.get(item['id'],{}).get('status','pending') for item in items)
    return {'total':len(items),'by_status':dict(states),'missing_text':sum(not isinstance(i['text'],str) or not i['text'].strip() for i in items),
        'editorial_complete':bool(items) and states['approved']==len(items),'physical_approval_granted':False,'package_approval_granted':False}


def compose(record,previous,changes,actor,reason,created_at):
    actor=required_text(actor,'Responsável',120);reason=required_text(reason,'Motivo',2000)
    try:
        if not isinstance(created_at,str) or datetime.fromisoformat(created_at).tzinfo is None:raise ValueError()
    except ValueError as error:raise ConfigurationError('Data editorial exige fuso horário') from error
    items=inventory(record['adaptation']);lookup={i['id']:i for i in items}
    if not isinstance(changes,list) or not 1<=len(changes)<=100:raise ConfigurationError('Envie entre 1 e 100 decisões editoriais')
    normalized=[normalize(lookup,c) for c in changes]
    if len({c['item_id'] for c in normalized})!=len(normalized):raise ConfigurationError('Item editorial repetido na mesma gravação')
    if previous and (previous['review']['adaptation_key']!=record['key'] or previous['review']['adaptation_sha256']!=record['sha256']):raise ConfigurationError('Histórico editorial pertence a outras fontes')
    revision=previous['revision']+1 if previous else 1
    decisions={row['item_id']:copy.deepcopy(row) for row in previous['review']['decisions']} if previous else {}
    for change in normalized:decisions[change['item_id']]={**change,'actor':actor,'reason':reason,'created_at':created_at,'introduced_revision':revision}
    body={'format':FORMAT,'method_version':'editorial-review/1','adaptation_key':record['key'],'adaptation_sha256':record['sha256'],'inventory_sha256':digest(items),
        'revision':revision,'parent_sha256':previous['sha256'] if previous else None,'actor':actor,'reason':reason,'created_at':created_at,'changes':normalized,
        'decisions':[decisions[k] for k in sorted(decisions)],'summary':summary(items,decisions),'operational':False,'approval_granted':False,'publication_performed':False,
        'meaning':'Aprovação editorial do conteúdo exato; não confirma passagem física, não resolve exigências do mapa nem aprova o pacote.'}
    key=digest(record['key'])+'-r'+str(revision)
    return {'key':key,'revision':revision,'sha256':digest(body),'review':body}


def project(record,review):
    if review['sha256']!=digest(review['review']) or review['review']['adaptation_key']!=record['key'] or review['review']['adaptation_sha256']!=record['sha256']:raise ConfigurationError('Revisão editorial pertence a outra adaptação')
    items=inventory(record['adaptation'])
    if review['review']['inventory_sha256']!=digest(items):raise ConfigurationError('Conteúdo editorial difere da fonte aprovada')
    decisions={d['item_id']:d for d in review['review']['decisions']};fields=copy.deepcopy(record['adaptation']['manifest_fields'])
    for value in fields['instructions']:
        decision=decisions.get(value['id'])
        value['editorial_review']={'status':decision['status'] if decision else 'pending','review_key':review['key'],'source_sha256':digest(value)}
        if decision:value['editorial_review']['decision']=copy.deepcopy(decision)
    for value in fields['navigation_texts']['entries']:
        decision=decisions.get(value['id']);approved=decision and decision['status']=='approved'
        value.update(orientation_basis=decision['note'] if approved else 'Eventos e contexto do trajeto congelados; revisão editorial pendente.',conditions=[],evidence_refs=copy.deepcopy(decision['evidence']) if approved else [],review_notes=[decision['note']] if decision else [])
        if approved:value.update(review_status='approved',reviewed_by=decision['actor'],reviewed_at=decision['created_at'])
    # Phase associations remain inert until all independent operational gates
    # are met. Editorial approval does not create a runnable association.
    fields['navigation_texts']['bindings']=[]
    return fields
