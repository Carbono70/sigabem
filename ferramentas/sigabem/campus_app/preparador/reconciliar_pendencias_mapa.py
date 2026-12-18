"""Only explicit D01/D02 omissions after Editor work completes. Preview by default."""
import copy,json,uuid
from urllib.request import urlopen
from pathlib import Path
import incorporar_navigation_texts as transport

def plan(state):
    original={e['id']:e for e in state['entities']};work=copy.deepcopy(original);conflicts=[]
    def live(e):return not e.get('deleted')
    def native(e):return live(e) and e['kind']=='source' and e['data'].get('type')=='locality_record'
    def identifier(key):return 'locality/'+str(uuid.uuid5(uuid.NAMESPACE_URL,'sigabem:confirmed-decision:'+key))
    def place(key,name,kind,rep=None):
        candidates=[e for e in work.values() if native(e) and rep and rep in e['data'].get('representation_ids',[])]
        if not candidates:candidates=[e for e in work.values() if native(e) and e['data'].get('name')==name]
        if len(candidates)>1:conflicts.append({'issue':'ambiguous_locality','name':name});return None
        if candidates:return candidates[0]['id']
        id=identifier(key);work[id]={'id':id,'kind':'source','layer_id':None,'rev':0,'deleted':False,'data':{'type':'locality_record','schema_version':1,'name':name,'locality_type':kind,'operational_status':'unknown','destination_selection':'undecided','representation_ids':[rep] if rep else [],'review_status':'confirmed','evidence':{'source':'user_confirmation','date':'2026-11-14','decisions':['D01','D02']},'review_notes':'Cadastro da decisão confirmada; não cria ou desloca geometria.'}};return id
    def assign(id,key,value):
        if id is None:return
        d=work[id]['data'];old=d.get(key)
        if old==value:return
        if key=='destination_selection' and old not in (None,'undecided') or key=='operational_status' and old not in (None,'unknown'):
            conflicts.append({'id':id,'issue':'explicit_state_conflict','field':key,'current':old,'decision':value});return
        d[key]=value
    def relation(typ,src,dst,**fields):
        if not src or not dst:return
        if src not in work or dst not in work or not live(work[src]) or not live(work[dst]):conflicts.append({'issue':'missing_explicit_relation_target','from':src,'to':dst});return
        same=[e for e in work.values() if live(e) and e['kind']=='relation' and all(e['data'].get(k)==v for k,v in {'type':typ,'from':src,'to':dst}.items())]
        if any(e['data'].get('review_status')=='rejected' for e in same):conflicts.append({'issue':'rejected_relation_preserved','from':src,'to':dst});return
        if same:return
        id='locality-relation/'+str(uuid.uuid5(uuid.NAMESPACE_URL,'sigabem:confirmed:'+typ+':'+src+':'+dst))
        work[id]={'id':id,'kind':'relation','layer_id':None,'rev':0,'deleted':False,'data':{'type':typ,'from':src,'to':dst,'review_status':'confirmed','evidence':{'source':'user_confirmation','date':'2026-11-14','decisions':['D01','D02']},**fields}}
    gallery_rep='final/GRG-FINAL-REF-GRG-PMN-493024'
    gallery=place('gallery','Galeria de Arte','building',gallery_rep)
    assign(gallery,'operational_status','inactive');assign(gallery,'destination_selection','excluded');relation('locality_representation',gallery_rep,gallery)
    for access in ['final/GRG-FINAL-POI-GRA-NO-021','3043a626-7b19-47f1-9566-8d0180d75857','3d225517-7aba-45f7-b8e6-7321b4252edc']:relation('access_service',access,gallery,mode='direct')
    iacs=place('iacs','IACS','building','final/GRG-FINAL-REF-GRG-PMN-493023');assign(iacs,'destination_selection','included')
    # Shared Maia door explicitly serves Colmeia, Maia and EdUFF (D02). No language-centre inheritance.
    colmeia=place('colmeia','Colmeia','building','final/GRG-FINAL-REF-GRG-PMN-493025')
    maia=place('maia','Restaurante Maia','unit_establishment');eduff=place('eduff','Livraria da EdUFF','unit_establishment');assign(eduff,'destination_selection','excluded')
    door='6de8b254-3f40-4588-867c-d40bc6e773e5'
    for unit in (maia,eduff):
        if unit:
            current=work[unit]['data'].get('building_locality_id')
            if current not in (None,colmeia):conflicts.append({'id':unit,'issue':'explicit_building_conflict','current':current})
            else:work[unit]['data']['building_locality_id']=colmeia
        relation('associated_building',unit,colmeia)
    relation('access_service',door,colmeia,mode='direct');relation('access_service',door,maia,mode='direct');relation('access_service',door,eduff,mode='building_access',via_building_id=colmeia)
    changes=[]
    for id,e in work.items():
        before=original.get(id)
        if before is None or before['data']!=e['data']:changes.append({'id':id,'kind':e['kind'],'layer_id':e.get('layer_id'),'expected_rev':before['rev'] if before else 0,'data':e['data']})
    return {'base_revision':state['project']['revision'],'changes':changes,'conflicts':conflicts,'decisions':['D01 Galeria/IACS','D02 atendimento compartilhado Colmeia/Maia/EdUFF']}
def run(apply=False):
    with urlopen('http://127.0.0.1:8765/api/state',timeout=30) as response:state=json.load(response)
    proposal=plan(state)
    report=transport.ROOT/'dados/empacotador/map-conciliation-report.json'
    if apply and proposal['changes'] and not proposal['conflicts']:
        backup=transport.post('/api/backup',{});assert backup['status']=='verificado' and backup['revision']==proposal['base_revision']
        result=transport.post('/api/operations',{'id':str(uuid.uuid4()),'expected_project_revision':proposal['base_revision'],'actor':'Ricardo / conciliação autorizada','session':'empacotador-map-reconciliation','description':'Completar decisões D01/D02 no cadastro nativo, sem alterar geometrias ou conexões','changes':proposal['changes']})
        proposal.update(applied=True,after_revision=result['revision'],backup=backup,operation_id=result['operation_id'])
        with urlopen('http://127.0.0.1:8765/api/state',timeout=30) as response:after=json.load(response)
        # These operations may change only source/relationship metadata.
        protected=lambda s:{e['id']:e for e in s['entities'] if e['kind'] not in ('source','relation')}
        assert protected(state)==protected(after),'Entidades físicas mudaram; conferir histórico antes de continuar.'
        remaining=plan(after)
        assert not remaining['changes'] and not remaining['conflicts'],'Conciliação exige nova conferência.'
        proposal['physical_entities_unchanged']=True
        proposal['idempotent']=True
    else:proposal['applied']=False
    if apply:report.write_text(json.dumps(proposal,ensure_ascii=False,indent=2),encoding='utf-8')
    return proposal
if __name__=='__main__':
    import sys
    result=run('--apply' in sys.argv);print(json.dumps({**{k:v for k,v in result.items() if k not in ('changes','backup')},'change_count':len(result['changes']),'change_ids':[c['id'] for c in result['changes']]},ensure_ascii=True))
