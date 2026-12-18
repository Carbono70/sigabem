"""Project-authorized crossing rules. Never connects geometry or infers parking risk."""
import copy,hashlib,json,math,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor/partition'))
from pyproj import Transformer
from shapely.geometry import shape,LineString,Point
from shapely import transform

CONTRACT='sigabem.vehicle-crossing-rules/1'
POLICY_ID='policy/vehicle-crossing-rules'
XY=Transformer.from_crs(4326,31983,always_xy=True).transform
LL=Transformer.from_crs(31983,4326,always_xy=True).transform
END_MARGIN=.10
NEAR_MARGIN=.10
MIN_ANGLE=20

def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def utc():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def policy():
    return {'type':'vehicle_crossing_policy','contract_version':CONTRACT,'enabled':True,'authorized_by':'Ricardo',
        'authority':'Convenção expressamente autorizada para este projeto; não é regra universal do ambiente físico.',
        'rules':['piso_tatil=true => false','sem piso tátil e faixa_pedestre=true => true','sem piso tátil e cruzamento transversal inequívoco de rua mapeada => true','demais => revisão individual; nunca false por exclusão'],
        'geometry_parameters':{'metric_crs':'EPSG:31983','endpoint_margin_m':END_MARGIN,'near_margin_m':NEAR_MARGIN,'minimum_crossing_angle_deg':MIN_ANGLE},
        'unchanged_attributes':['piso_tatil','geometry','parking_access','vehicle_risk','accessibility']}

def routes(records):return [e for e in records if not e.get('deleted') and e['kind']=='feature' and e['data'].get('type')=='route']
def projected(e):return transform(shape(e['data']['geometry']),XY,interleaved=False)
def points(g):
    if g.geom_type=='Point':return [g]
    if hasattr(g,'geoms'):return [p for item in g.geoms for p in points(item)]
    return []
def has_line(g):return g.geom_type in {'LineString','MultiLineString'} and g.length>1e-6 or hasattr(g,'geoms') and any(has_line(x) for x in g.geoms)
def vector(line,s):
    delta=min(.05,s/2,(line.length-s)/2)
    if delta<=1e-7:return None
    a=line.interpolate(s-delta);b=line.interpolate(s+delta)
    return (b.x-a.x,b.y-a.y)

def relation(line,road):
    """Positive only at interior/interior transverse crossings; all else is evidence."""
    distance=line.distance(road)
    if distance>NEAR_MARGIN:return []
    inter=line.intersection(road)
    if inter.is_empty:return [{'kind':'near_only','distance_m':round(distance,4)}]
    result=[]
    if has_line(inter):result.append({'kind':'longitudinal_overlap','overlap_m':round(inter.length,4)})
    for p in points(inter):
        s=line.project(p);t=road.project(p);kind='endpoint_touch';angle=None
        if min(s,line.length-s,t,road.length-t)>END_MARGIN:
            v=vector(line,s);w=vector(road,t)
            if v and w:
                cosine=max(-1,min(1,abs(v[0]*w[0]+v[1]*w[1])/(math.hypot(*v)*math.hypot(*w))))
                angle=math.degrees(math.acos(cosine))
                # Both paths must actually pass to opposite sides (not touch and turn).
                before=line.interpolate(s-.05);after=line.interpolate(s+.05)
                rb=road.interpolate(t-.05);ra=road.interpolate(t+.05)
                cross=lambda u,x,y:u[0]*(y-p.y)-u[1]*(x-p.x)
                opposite=cross(w,before.x,before.y)*cross(w,after.x,after.y)<-1e-16 and cross(v,rb.x,rb.y)*cross(v,ra.x,ra.y)<-1e-16
                kind='transverse_crossing' if angle>=MIN_ANGLE and opposite else 'oblique_or_tangential_touch'
        result.append({'kind':kind,'coordinate':list(LL(p.x,p.y)),'angle_deg':None if angle is None else round(angle,3),'route_distance_m':round(s,4),'road_distance_m':round(t,4)})
    return result

def decisions(records):
    rs=routes(records);lines={e['id']:projected(e) for e in rs};roads=[e for e in rs if e['data'].get('rua') is True];result=[]
    for e in rs:
        d=e['data'];line=lines[e['id']];evidence=[]
        for road in roads:
            if road['id']==e['id']:continue
            rg=lines[road['id']]
            if line.bounds[0]>rg.bounds[2]+NEAR_MARGIN or rg.bounds[0]>line.bounds[2]+NEAR_MARGIN or line.bounds[1]>rg.bounds[3]+NEAR_MARGIN or rg.bounds[1]>line.bounds[3]+NEAR_MARGIN:continue
            for hit in relation(line,rg):
                # Explicit level/bridge information takes precedence over 2D geometry.
                rd=road['data'];different_level=d.get('level') is not None and rd.get('level') is not None and d['level']!=rd['level']
                if hit['kind']=='transverse_crossing' and (different_level or d.get('bridge') or d.get('tunnel') or rd.get('bridge') or rd.get('tunnel')):hit['kind']='grade_separation_requires_review'
                evidence.append({**hit,'road_id':road['id'],'road_revision':road['rev'],'road_number':rd.get('number'),'road_namespace':rd.get('number_namespace','route'),'road_geometry_sha256':digest(rd['geometry'])})
        crossings=[h for h in evidence if h['kind']=='transverse_crossing']
        tactile=d.get('piso_tatil') is True;crosswalk=d.get('faixa_pedestre') is True
        no_tactile=d.get('piso_tatil') is False
        rule='tactile_project_convention' if tactile else 'marked_crosswalk' if no_tactile and crosswalk else 'mapped_road_transverse_crossing' if no_tactile and crossings else None
        if d.get('rua') is True:rule=None
        value=False if tactile and d.get('rua') is not True else True if rule else None
        issues=[]
        if not tactile and not no_tactile:issues.append('piso_tatil_nao_informado')
        if tactile and crosswalk:issues.append('piso_tatil_e_faixa_pedestre')
        if tactile and crossings:issues.append('piso_tatil_cruza_rua_mapeada')
        if d.get('rua') is True:issues=[]
        current=d.get('vehicle_crossing');old_rule=d.get('vehicle_crossing_rule',{})
        managed=old_rule.get('status')=='automatic' and type(current) is bool and current==old_rule.get('value')
        conflict=rule is not None and type(current) is bool and current!=value and not managed
        if conflict:issues.append('resposta_existente_conflita_com_regra')
        signature=digest({'contract':CONTRACT,'rule':rule,'value':value,'piso_tatil':d.get('piso_tatil'),'faixa_pedestre':d.get('faixa_pedestre'),'geometry':d['geometry'],'road_evidence':[{k:v for k,v in h.items() if k!='road_revision'} for h in evidence]})
        result.append({'id':e['id'],'number':d.get('number'),'namespace':d.get('number_namespace','route'),'revision':e['rev'],'current_value':current,'rule':rule,'value':value,'conflict':conflict,'managed':managed,'issues':issues,'road_evidence':evidence,'signature':signature})
    return result

def proposed_data(entity,decision,at):
    d=copy.deepcopy(entity['data']);old=d.get('vehicle_crossing_rule',{});rule=decision['rule']
    if d.get('rua') is True:return d
    if not rule and not old:return d
    status='conflict' if decision['conflict'] else 'automatic' if rule and (d.get('vehicle_crossing') is None or decision['managed']) else 'supported_existing' if rule else 'withdrawn' if decision['managed'] else 'manual_retained'
    marker={'contract_version':CONTRACT,'rule':rule,'value':decision['value'],'status':status,'signature':decision['signature'],'issues':decision['issues'],'road_evidence':decision['road_evidence'],
        'authority':'Convenção do projeto autorizada por Ricardo','scope':'vehicle_crossing_only'}
    # Stable on repeated calculations; a source revision change still updates evidence.
    if {k:v for k,v in old.items() if k not in {'applied_at','previous_value'}}==marker:return d
    marker.update(applied_at=at,previous_value=d.get('vehicle_crossing'))
    if status=='automatic':d['vehicle_crossing']=decision['value']
    elif status=='withdrawn':d.pop('vehicle_crossing',None)
    review=d.get('vehicle_conditions_review',{})
    generated_review=str(review.get('reviewed_by','')).startswith('Regra automática do projeto /')
    if status=='automatic' and (not review or generated_review):
        d['vehicle_conditions_review']={'scope':'attributes_only','evidence':'Regra do projeto autorizada por Ricardo: '+rule+'. Evidência detalhada em vehicle_crossing_rule; não é levantamento físico.',
            'reviewed_by':'Regra automática do projeto / autorização de Ricardo','reviewed_at':at}
    elif status=='withdrawn' and generated_review:
        d['vehicle_conditions_review']={**review,'evidence':'A base da classificação automática anterior deixou de se aplicar. Condição desconhecida; exige revisão. Originais preservados no histórico.','reviewed_at':at}
    from vehicle_conditions import reconcile_type
    reconcile_type(d,entity,at)
    d['vehicle_crossing_rule']=marker
    return d

def plan(state,at=None):
    at=at or utc();records=state['entities'];byid={e['id']:e for e in records};items=decisions(records);changes=[]
    for item in items:
        e=byid[item['id']];data=proposed_data(e,item,at)
        if data!=e['data']:changes.append({'id':e['id'],'kind':e['kind'],'layer_id':e['layer_id'],'expected_rev':e['rev'],'data':data})
    return {'contract_version':CONTRACT,'project_revision':state['project']['revision'],'decisions':items,'changes':changes}

def enabled(entities):
    e=entities.get(POLICY_ID)
    return bool(e and not e.get('deleted') and e['data'].get('enabled') is True and e['data'].get('contract_version')==CONTRACT)

def expand_log(log,current,merged,revision,at):
    if not enabled(merged):return
    relevant={'piso_tatil','faixa_pedestre','rua','geometry','vehicle_crossing','vehicle_crossing_rule','vehicle_conditions_review','level','bridge','tunnel'}
    def changed(item):
        a=item['before'];b=item['after']
        if b['id']==POLICY_ID:return True
        if b['data'].get('type')!='route' and (a or {}).get('data',{}).get('type')!='route':return False
        return not a or a['deleted']!=b['deleted'] or any(a['data'].get(k)!=b['data'].get(k) for k in relevant)
    if not any(changed(item) for item in log):return
    result=plan({'project':{'revision':revision},'entities':list(merged.values())},at)
    logged={i['after']['id']:i for i in log}
    for c in result['changes']:
        id=c['id'];e=merged[id]
        if id not in logged:
            before=current[id];e=copy.deepcopy(e);e.update(rev=before['rev']+1,updated=at);merged[id]=e
            item={'before':before,'after':e};log.append(item);logged[id]=item
        e['data']=c['data']

def apply(store,expected_revision,fail):
    state=store.state()
    if state['project']['revision']!=expected_revision:raise fail('O mapa mudou. Atualize a análise.',409)
    p=plan(state);policy_record=next((e for e in state['entities'] if e['id']==POLICY_ID),None)
    changes=p['changes']
    if not policy_record:changes.insert(0,{'id':POLICY_ID,'kind':'source','layer_id':None,'expected_rev':0,'data':policy()})
    if not changes:return {'ok':True,'unchanged':True,'revision':expected_revision,'changed':0}
    checkpoint=store.backup('antes de aplicar regras vehicle_crossing autorizadas por Ricardo')
    result=store.operate({'id':__import__('uuid').uuid4().hex,'actor':'Ricardo / regras do projeto','session':'vehicle-crossing-rules','description':'Aplicar convenção de passagem de veículos; preservar ambiguidades e evidências','expected_project_revision':expected_revision,'ack_validated':True,'changes':changes})
    return {**result,'checkpoint':checkpoint,'changed':sum(e['kind']=='feature' for e in result['entities'])}

def inventory(state,base_url='http://127.0.0.1:8765'):
    records=state['entities'];byid={e['id']:e for e in records};rs=routes(records);dec=decisions(records);named=[];parkings=[];links={}
    for e in records:
        if e.get('deleted'):continue
        d=e['data']
        if e['kind']=='source' and d.get('type')=='locality_record':
            for id in d.get('representation_ids',[]):links[id]=d.get('name')
    for e in records:
        if e.get('deleted') or not e['data'].get('geometry'):continue
        d=e['data'];layer=byid.get(e.get('layer_id'),{}).get('data',{});name=links.get(e['id']) or d.get('display_name') or d.get('name') or d.get('text')
        meaningful=name and not str(name).lower().startswith('campus') and d.get('symbol')!='tactile_alert' and name not in {'Ponto de interesse','Rebaixamento de calçada'}
        if meaningful and e['kind'] in {'feature','label'} and d.get('type')!='route' and (e['id'] in links or d.get('type')=='point' or e['kind']=='label' and e.get('layer_id') not in {'particionamento'}):
            named.append((e,name,projected(e)))
        if e['kind']=='feature' and (layer.get('purpose')=='parking' or e['id'] in links and 'estacionamento' in links[e['id']].lower()):parkings.append((e,name or 'Estacionamento sem nome',projected(e)))
    out=[]
    for item in dec:
        e=byid[item['id']];d=e['data'];g=projected(e);mid=g.interpolate(.5,normalized=True)
        near=[];seen=set()
        for distance,ref,name in sorted([(g.distance(geom),ref,name) for ref,name,geom in named],key=lambda x:x[0]):
            if name in seen:continue
            seen.add(name);near.append((distance,ref,name))
            if len(near)==3:break
        parking=[]
        conditions=__import__('vehicle_conditions').projection(d)
        if d.get('vehicle_conditions_contract')==__import__('vehicle_conditions').CONTRACT:
            if d.get('vehicle_crossing') is True and d.get('vehicle_crossing_type')=='parking_access':parking.append({'kind':'explicit_type','value':True,'type_review':d.get('vehicle_crossing_type_review',{})})
        elif d.get('parking_access') is not None:parking.append({'kind':'explicit_attribute','value':d['parking_access']})
        for ref,name,geom in parkings:
            distance=g.distance(geom)
            if distance<=15:parking.append({'kind':'near_mapped_parking_only','id':ref['id'],'name':name,'distance_m':round(distance,2),'intersects':g.intersects(geom),'note':'Indício de localização; não confirma entrada/saída de veículos.'})
        text=' '.join(str(d.get(k,'')) for k in ['name','observacoes','description'])
        if 'estacion' in text.lower():parking.append({'kind':'registered_text','text':text.strip()})
        out.append({**item,'current_value':d.get('vehicle_crossing'),'needs_resolution':d.get('rua') is not True and (d.get('vehicle_crossing') is None or item['conflict'] or bool(item['issues'])),'road_segment':d.get('rua') is True,'select_url':base_url.rstrip('/')+'/?select='+__import__('urllib.parse',fromlist=['quote']).quote(e['id'],safe=''),
            'search':('R' if d.get('number_namespace')=='road' else 'Segmento ')+str(d.get('number')),'midpoint':list(LL(mid.x,mid.y)),
            'references':[{'id':ref['id'],'name':name,'distance_m':round(distance,2)} for distance,ref,name in near],
            'parking_indications':parking,'vehicle_conditions':conditions,'needs_type_review':bool(conditions['issues']),'registered_observations':d.get('observacoes','')})
    out.sort(key=lambda x:(x['namespace']=='road',x['number'] if isinstance(x['number'],(int,float)) else 999999,x['id']))
    return {'contract_version':CONTRACT,'project_revision':state['project']['revision'],'policy_enabled':enabled(byid),'total_segments':len(rs),'counts':{'true':sum(x['current_value'] is True for x in out),'false':sum(x['current_value'] is False for x in out),'unknown':sum(x['current_value'] is None for x in out),'unknown_walk_segments':sum(x['current_value'] is None and not x['road_segment'] for x in out),'unknown_road_segments':sum(x['current_value'] is None and x['road_segment'] for x in out),'types_requiring_evidence_review':sum(x['needs_type_review'] for x in out),'not_applicable_roads':sum(x['road_segment'] for x in out),'unknown_applicable':sum(x['current_value'] is None and not x['road_segment'] for x in out),'present_with_unidentified_type':sum(not x['road_segment'] and x['current_value'] is True and x['vehicle_conditions']['vehicle_crossing_type']=='unknown' for x in out),'conflicts':sum(x['conflict'] for x in out),'inconsistencies':sum(bool(x['issues']) for x in out),'ambiguous_geometry':sum(any(h['kind']!='transverse_crossing' for h in x['road_evidence']) for x in out)},'items':out}
