"""Reviewable operational anchors. Never snaps, joins or changes physical geometry."""
import copy,hashlib,json,math,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor/partition'))
from pyproj import Transformer

CONTRACT='sigabem.orientation-transition/1'
MODES={'tactile_follow','metric_guidance'}
XY=Transformer.from_crs(4326,31983,always_xy=True).transform
LL=Transformer.from_crs(31983,4326,always_xy=True).transform

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()

def segment_hash(entity):
    return digest({k:entity[k] for k in ['id','rev','data']})

def segments(entities):
    return {k:e for k,e in entities.items() if not e.get('deleted') and e['kind']=='feature' and e['data'].get('type')=='route'}

def length(entity):
    ps=[XY(*p) for p in entity['data']['geometry']['coordinates']]
    return sum(math.dist(a,b) for a,b in zip(ps,ps[1:]))

def point(entity,fraction):
    ps=entity['data']['geometry']['coordinates'];metric=[XY(*p) for p in ps];total=sum(math.dist(a,b) for a,b in zip(metric,metric[1:]));remaining=total*fraction
    if fraction==0:return copy.deepcopy(ps[0])
    if fraction==1:return copy.deepcopy(ps[-1])
    for i,(a,b) in enumerate(zip(metric,metric[1:])):
        size=math.dist(a,b)
        if remaining<=size or i==len(metric)-2:
            t=remaining/size if size else 0
            return list(LL(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
        remaining-=size
    return ps[-1]

def make_anchor(entity,fraction,direction):
    return {'segment_id':entity['id'],'segment_revision':entity['rev'],
            'geometry_sha256':digest(entity['data']['geometry']),'segment_sha256':segment_hash(entity),
            'fraction':float(fraction),'direction':direction}

def validate(data,entities,Problem):
    def require(ok,msg):
        if not ok:raise Problem(msg)
    require(data.get('schema_version')==1 and data.get('contract_version')==CONTRACT,'Contrato de transição incompatível.')
    require(isinstance(data.get('name'),str) and 0<len(data['name'].strip())<=300,'Nome de transição obrigatório.')
    require(data.get('transition_kind') in {'mode_change','logical_junction'},'Tipo de transição inválido.')
    require(data.get('from_mode') in MODES and data.get('to_mode') in MODES,'Modo de orientação inválido.')
    require(data.get('review_status') in {'draft','in_review','approved','rejected'},'Estado de revisão inválido.')
    require(data.get('reference_kind') in {'operational','physical_landmark','tactile_physical'},'Referência de transição inválida.')
    require(isinstance(data.get('reference_description'),str) and len(data['reference_description'])<=3000,'Descrição da referência inválida.')
    require(data.get('connection_review_status') in {'pending','confirmed'},'Revisão da ligação inválida.')
    require(type(data.get('physical_passage_confirmed')) is bool,'Confirmação de passagem deve ser explícita.')
    require(data.get('vehicle_risk') in {'unknown','present','absent'},'Risco de veículos inválido.')
    for k in ['risks','evidence','pending_notes']:
        require(isinstance(data.get(k),list) and all(isinstance(x,str) and len(x)<=3000 for x in data[k]),'Lista inválida: '+k)
    require(data.get('surface') is None or isinstance(data['surface'],str),'Superfície inválida.')
    anchors=data.get('anchors');require(isinstance(anchors,dict),'Âncoras obrigatórias.')
    for key in ['from','to']:
        a=anchors.get(key);require(isinstance(a,dict),'Âncora ausente: '+key)
        require(isinstance(a.get('segment_id'),str) and type(a.get('segment_revision')) is int and a['segment_revision']>0,'Identidade/revisão da âncora inválida.')
        f=a.get('fraction');require(type(f) in (int,float) and math.isfinite(f) and 0<=f<=1,'Fração deve estar entre 0 e 1.')
        require(a.get('direction') in {'forward','reverse'},'Sentido de âncora inválido.')
        for h in ['geometry_sha256','segment_sha256']:require(isinstance(a.get(h),str) and len(a[h])==64 and all(c in '0123456789abcdef' for c in a[h]),'Hash inválido: '+h)
    d=data.get('distance');require(isinstance(d,dict),'Metadados de distância obrigatórios.')
    require(d.get('source') in {'map','field','unknown'},'Fonte da distância inválida.')
    for k in ['value_m','uncertainty_m']:
        v=d.get(k);require(v is None or type(v) in (int,float) and math.isfinite(v) and v>=0,'Distância/incerteza inválida.')
    require(d.get('review_status') in {'draft','reviewed'},'Revisão da distância inválida.')
    if data['review_status']=='approved':
        require(bool(data.get('reviewed_by')) and bool(data.get('reviewed_at')),'Aprovação exige revisor e data.')
        if data.get('approval_scope')=='topology_and_route_logic':
            require(data['connection_review_status']=='confirmed','Aprovação editorial exige conexão confirmada.')
            require(bool(data.get('evidence')) and bool(data.get('reference_description','').strip()),'Aprovação editorial exige evidência e referência.')
            return
        require(data['connection_review_status']=='confirmed' and data['physical_passage_confirmed'],'Aprovação exige ligação e passagem física confirmadas.')
        require(bool(data['evidence']) and bool(data['reference_description'].strip()) and not data['pending_notes'],'Resolva pendências e registre referência/evidência antes de aprovar.')
        require(data['distance']['review_status']=='reviewed','Revisar distância antes de aprovar.')
        require(data['distance'].get('value_m') is not None and data['distance']['value_m']>0 and data['distance'].get('uncertainty_m') is not None and data['distance']['source']!='unknown','Aprovação exige distância positiva, fonte e incerteza explícitas.')
        require(bool(data.get('surface')),'Informe a superfície antes de aprovar.')

def evaluate(data,entities):
    routes=segments(entities);diagnostics=[];coords={}
    for end,a in data['anchors'].items():
        e=routes.get(a['segment_id'])
        if not e:diagnostics.append({'issue':'missing_segment','anchor':end});continue
        if a['segment_revision']!=e['rev'] or a['geometry_sha256']!=digest(e['data']['geometry']) or a['segment_sha256']!=segment_hash(e):diagnostics.append({'issue':'stale_anchor','anchor':end})
        coords[end]=point(e,a['fraction'])
        mode=data['from_mode'] if end=='from' else data['to_mode']
        if mode=='tactile_follow' and e['data'].get('piso_tatil') is not True:diagnostics.append({'issue':'tactile_mode_without_tactile_attribute','anchor':end})
    gap=math.dist(XY(*coords['from']),XY(*coords['to'])) if len(coords)==2 else None
    stale=any(x['issue'] in {'missing_segment','stale_anchor'} for x in diagnostics)
    status=data['review_status']
    if stale and status!='rejected':status='stale'
    return {'effective_status':status,'approval_scope':data.get('approval_scope','physical_guidance'),'operational':status=='approved' and data.get('approval_scope')!='topology_and_route_logic' and not diagnostics,'diagnostics':diagnostics,'anchor_coordinates':coords,'anchor_gap_m':gap,'manual_confirmation_required':True}

def validate_changes(log,entities,Problem):
    for item in log:
        e=item['after'];d=e['data']
        if e.get('deleted') or d.get('type')!='orientation_transition':continue
        validate(d,entities,Problem)
        if d.get('review_status')=='approved':
            assessment=evaluate(d,entities)
            if assessment['diagnostics']:raise Problem('Transição obsoleta/incompatível; atualize as âncoras e revise antes de aprovar.')
            old=item.get('before')
            if old and old['data'].get('review_status')=='approved' and old['data']!=d:raise Problem('Alteração de transição aprovada deve voltar a rascunho antes de nova aprovação.')

def export_state(state):
    entities={e['id']:e for e in state['entities']};records=[]
    for e in entities.values():
        if not e.get('deleted') and e['kind']=='source' and e['data'].get('type')=='orientation_transition':records.append({**copy.deepcopy(e),'runtime_status':evaluate(e['data'],entities)})
    catalog=[{'id':e['id'],'rev':e['rev'],'number':e['data'].get('number'),'number_namespace':e['data'].get('number_namespace','route'),'geometry_sha256':digest(e['data']['geometry']),'segment_sha256':segment_hash(e),'length_m':length(e)} for e in segments(entities).values()]
    return {'contract_version':CONTRACT,'schema_version':1,'project_revision':state['project']['revision'],'records':records,'segments':catalog}

def preview(req,state,Problem):
    entities={e['id']:e for e in state['entities']};routes=segments(entities)
    result={}
    for end in ['from','to']:
        a=req['anchors'][end];e=routes.get(a.get('segment_id'))
        if not e:raise Problem('Segmento de âncora inexistente.')
        f=a.get('fraction');direction=a.get('direction')
        if type(f) not in (int,float) or not math.isfinite(f) or not 0<=f<=1 or direction not in {'forward','reverse'}:raise Problem('Fração/sentido inválidos.')
        result[end]=make_anchor(e,f,direction)
    return {'anchors':result,'source_revision':state['project']['revision']}
