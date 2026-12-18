"""Versioned editorial transitions. No snap, graph mutation or field approval."""
import copy,hashlib,json,math,sys
from datetime import datetime
from pathlib import Path

CONTRACT='guidance-transitions-v1'
MIN_APP_VERSION='0.17.0'
MODES=('tactile_follow','metric_guidance')
DEFAULTS={'prefer_f_e_single_step':False,'allow_metric_guidance':True,'require_reviewed_transitions':True,
          'vehicle_warning_before_zone':True,'manual_confirmation_required':True}

def require(ok,message):
    if not ok:raise ValueError(message)
def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def sha(value):return hashlib.sha256(encoded(value)).hexdigest()
def operational_scope(record):return 'approval_scope' not in record or record['approval_scope']=='physical_guidance'
def settings(p,changes=None):
    cfg={**DEFAULTS,**p.get('guidance_configuration',{}),**(changes or {})}
    require(set(cfg)==set(DEFAULTS) and all(type(v) is bool for v in cfg.values()),'Configuração de orientação inválida.')
    require(all(cfg[k] for k in ('require_reviewed_transitions','vehicle_warning_before_zone','manual_confirmation_required')),'Revisão, aviso prévio e confirmação manual são obrigatórios.')
    return cfg
def _transformer():
    # Same bundled UTM dependency used by the Editor; no network installation.
    return _projection()
from functools import lru_cache
@lru_cache(maxsize=1)
def _projection():
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'vendor/partition'))
    from pyproj import Transformer
    return Transformer.from_crs(4326,31983,always_xy=True)
def polyline(segment):
    g=segment.get('geometry',{});coords=g.get('coordinates',[])
    require(g.get('type')=='LineString' and len(coords)>=2,'Segmento sem polilinha válida.')
    xy=[_transformer().transform(*p) for p in coords];lengths=[math.dist(a,b) for a,b in zip(xy,xy[1:])]
    require(sum(lengths)>0,'Polilinha sem comprimento.')
    return xy,lengths
def point_tangent(segment,fraction,direction,*,incoming=False):
    require(type(fraction) in (int,float) and math.isfinite(fraction) and 0<=fraction<=1,'Fração deve ficar entre 0 e 1.')
    require(direction in ('forward','reverse'),'Sentido deve ser explícito.')
    xy,lengths=polyline(segment);at=fraction*sum(lengths);walk=0
    for i,length in enumerate(lengths):
        if length and (walk+length>=at or i==len(lengths)-1):
            if abs(walk+length-at)<1e-8 and i+1<len(lengths) and lengths[i+1] and ((direction=='forward' and not incoming) or (direction=='reverse' and incoming)):
                walk+=length;i+=1;length=lengths[i]
            t=max(0,min(1,(at-walk)/length));a,b=xy[i:i+2];sign=1 if direction=='forward' else -1
            return [a[j]+t*(b[j]-a[j]) for j in (0,1)],[(b[j]-a[j])*sign for j in (0,1)]
        walk+=length
    raise ValueError('Não foi possível posicionar a âncora.')
def turn(snapshot,from_anchor,to_anchor):
    segments={s['id']:s for s in snapshot['segments']}
    a,v=point_tangent(segments[from_anchor['segment_id']],from_anchor['fraction'],from_anchor['direction'],incoming=True)
    b,w=point_tangent(segments[to_anchor['segment_id']],to_anchor['fraction'],to_anchor['direction'])
    angle=math.degrees(math.atan2(v[0]*w[1]-v[1]*w[0],v[0]*w[0]+v[1]*w[1]))
    return {'angle_degrees':round(angle,1),'side':'left' if angle>15 else 'right' if angle<-15 else 'straight',
            'gap_m':round(math.dist(a,b),3),'method':'map_geometry_UTM23S','physical_connection_inferred':False}
def native_records(p):
    return [copy.deepcopy(r) for r in p['source']['snapshot'].get('locality_context',{}).get('records',[])
            if r.get('kind')=='source' and r.get('data',{}).get('type')=='orientation_transition']
def native_preview(p):
    s=p['source']['snapshot'];segments={x['id']:x for x in s['segments']};revisions=s.get('segment_revisions',{});rows=[]
    for r in native_records(p):
        d=r['data'];issues=[];anchors=d.get('anchors',{});computed=None
        if d.get('contract_version')!='sigabem.orientation-transition/1' or d.get('schema_version')!=1:issues.append('native_contract_unsupported')
        for key in ('from','to'):
            a=anchors.get(key,{});seg=segments.get(a.get('segment_id'))
            if not seg:issues.append(key+':segment_missing');continue
            rev=revisions.get(seg['id'])
            if rev is None or rev!=a.get('segment_revision'):issues.append(key+':segment_revision_stale_or_missing')
            if a.get('geometry_sha256')!=sha(seg['geometry']):issues.append(key+':geometry_stale')
            if d.get('from_mode' if key=='from' else 'to_mode')=='tactile_follow' and seg.get('piso_tatil') is not True:issues.append(key+':tactile_attribute_missing')
            expected=s.get('segment_native_sha256',{}).get(seg['id'])
            if expected is None or a.get('segment_sha256')!=expected:issues.append(key+':segment_record_stale_or_missing')
        try:computed=turn(s,anchors['from'],anchors['to'])
        except (ValueError,KeyError,TypeError):issues.append('anchor_incomplete')
        scope=d.get('approval_scope')
        source_issues=list(issues)
        def node_for(a):
            segment=segments.get(a.get('segment_id'),{})
            return segment.get('nodeA') if a.get('fraction')==0 else segment.get('nodeB') if a.get('fraction')==1 else None
        explicit_from=node_for(anchors.get('from',{}));explicit_to=node_for(anchors.get('to',{}))
        logic_approved=(not source_issues and d.get('review_status')=='approved' and scope=='topology_and_route_logic'
                        and bool(explicit_from) and explicit_from==explicit_to and explicit_from in s['nodes']
                        and bool(d.get('reviewed_by')) and bool(d.get('reviewed_at')) and bool(d.get('evidence')))
        if not operational_scope(d):issues.append('editorial_approval_only' if scope=='topology_and_route_logic' else 'approval_scope_unsupported')
        if d.get('review_status')!='approved':issues.append('native_review_pending')
        if d.get('physical_passage_confirmed') is not True or d.get('connection_review_status')!='confirmed':issues.append('physical_connection_pending')
        distance=d.get('distance',{})
        if type(distance.get('uncertainty_m')) not in (int,float) or not math.isfinite(distance['uncertainty_m']) or distance['uncertainty_m']<0:issues.append('distance_uncertainty_pending')
        if type(distance.get('value_m')) not in (int,float) or not math.isfinite(distance['value_m']) or distance['value_m']<=0:issues.append('distance_pending')
        if distance.get('source') not in ('map','field'):issues.append('distance_source_pending')
        if distance.get('review_status')!='reviewed':issues.append('distance_review_pending')
        if d.get('pending_notes'):issues.append('native_pending_notes')
        if not d.get('reference_description'):issues.append('landmark_pending')
        if not d.get('evidence'):issues.append('evidence_pending')
        if not d.get('surface'):issues.append('surface_pending')
        if not d.get('reviewed_by') or not d.get('reviewed_at'):issues.append('reviewer_pending')
        if d.get('review_status')=='rejected':issues.append('native_rejected')
        rows.append({'id':r['id'],'name':d.get('name',r['id']),'record':d,'calculation':computed,'issues':issues,
                     'approval_scope':scope,'logic_approved_current':logic_approved,
                     'eligible_for_binding':not issues,'effective_status':'stale' if any('stale' in i for i in issues) else d.get('review_status','draft'),
                     'creates_graph_connection':False})
    return rows
def _mode(segment):
    if segment.get('piso_tatil') is True and segment.get('tatil_interrupcoes') is not True:return 'tactile_follow'
    return 'metric_guidance' if segment.get('piso_tatil') is False else None
def preview(p,route_id=None):
    require(p.get('source'),'Importe uma fonte antes de avaliar transições.')
    s=p['source']['snapshot'];segments={x['id']:x for x in s['segments']};rows=[]
    for r in p['routes']:
        if route_id and r['id']!=route_id:continue
        events=[];spans=[]
        for i,path in enumerate(r['path']):
            seg=segments[path['id']];mode=_mode(seg);forward=path['forward'];length=sum(polyline(seg)[1])
            span={'segment_id':seg['id'],'number':seg.get('number'),'from_fraction':0 if forward else 1,'to_fraction':1 if forward else 0,
                  'method':mode,'distance':{'meters':round(length,2),'method':'map_geometry','source':'source_snapshot_UTM23S','uncertainty_m':None},
                  'surface':seg.get('piso'),'accessible':seg.get('acessivel'),'review_status':'draft'};spans.append(span)
            previous=_mode(segments[r['path'][i-1]['id']]) if i else None
            if (i>0 and mode!=previous) or (i==0 and mode!='tactile_follow') or seg.get('rua') is True or seg.get('vehicle_risk')=='present':
                event_type='before_vehicle_zone' if seg.get('rua') is True or seg.get('vehicle_risk')=='present' else 'resume_tactile' if mode=='tactile_follow' else 'leave_tactile'
                issues=['review_required','landmark_pending','distance_uncertainty_pending','physical_passage_pending','instruction_binding_pending']
                if mode is None or (i and previous is None):issues.append('guidance_method_unknown')
                events.append({'id':'guidance-draft:'+sha([p['source']['sha256'],r['id'],seg['id'],i])[:24],
                  'event_type':event_type,'route_id':r['id'],'anchor':{'segment_id':seg['id'],'fraction':span['from_fraction'],'direction':'forward' if forward else 'reverse',
                     'segment_revision':s.get('segment_revisions',{}).get(seg['id']),'segment_sha256':sha(seg)},
                  'from_method':previous,'to_method':mode,'distance':span['distance'],'surface':seg.get('piso'),
                  'vehicle_risk':'present' if event_type=='before_vehicle_zone' else 'unknown','review_status':'draft','fact_check_status':'unverified',
                  'manual_confirmation_required':True,'issues':issues,'operational':False})
        rows.append({'route_id':r['id'],'title':r['title'],'spans':spans,'events':events})
    return {'contract_version':CONTRACT,'schema_version':1,'source_revision':s['revision'],'source_sha256':p['source']['sha256'],
            'settings':settings(p),'routes':rows,'native_transitions':native_preview(p),'creates_graph_connections':False,
            'limitations':['Metros estimados pela geometria; incerteza e marcos exigem revisão.','Uma transição operacional não é um bloco tátil nem confirma passagem física.','Ida e volta exigem revisão própria; áudio não confirma deslocamento.']}
def save_drafts(p,report):
    expected=preview(p)
    require(report==expected,'Prévia mudou; gere novamente antes de guardar.')
    p.setdefault('guidance_review_history',[])
    if p.get('guidance_review'):p['guidance_review_history'].append(p['guidance_review'])
    p['guidance_review']=copy.deepcopy(report)
def binding_proposals(p,native_id,route_id):
    row=next((x for x in native_preview(p) if x['id']==native_id),None)
    require(row and row['eligible_for_binding'],'Conclua a revisão física e documental no Editor antes de associar.')
    r=next((x for x in p['routes'] if x['id']==route_id),None);require(r is not None,'Trajeto inexistente.')
    d=row['record'];snapshot=p['source']['snapshot'];segments={s['id']:s for s in snapshot['segments']};result=[]
    if d['from_mode']==d['to_mode'] and d.get('vehicle_risk')!='present':
        return {'native_id':native_id,'route_id':route_id,'candidates':[],'reason_if_empty':'Ligação no mesmo modo: não cria aviso ou checkpoint por si só. A manobra ou continuidade é tratada pelo roteiro do trajeto.'}
    for label,a in [('to',d['anchors']['to'])]:
        item=next((x for x in r['path'] if x['id']==a['segment_id'] and x['forward']==(a['direction']=='forward')),None)
        if not item or a['fraction']!=(0 if item['forward'] else 1):continue
        sec=next((s for s in r['sections'] if a['segment_id'] in s['segment_ids']),None)
        if not sec:continue
        iid=r['id']+'-'+a['segment_id'];distance=d.get('distance',{})
        e={'id':'guidance:'+sha([native_id,r['id'],label,a])[:24],'event_type':'before_vehicle_zone' if d.get('vehicle_risk')=='present' else 'resume_tactile' if d['to_mode']=='tactile_follow' else 'leave_tactile',
           'route_id':r['id'],'section_id':sec['id'],'at_instruction_id':iid,'instruction_id':iid,
           'anchor':{'segment_id':a['segment_id'],'fraction':a['fraction'],'direction':a['direction'],'segment_revision':a['segment_revision'],'segment_sha256':sha(segments[a['segment_id']])},
           'source_revision':snapshot['revision'],'source_sha256':p['source']['sha256'],
           'from_method':d['from_mode'],'to_method':d['to_mode'],
           'distance':{'meters':distance.get('value_m'),'method':'field_measurement' if distance.get('source')=='field' else 'map_geometry','source':'Editor '+native_id,'uncertainty_m':distance.get('uncertainty_m')},
           'reference_kind':'operational_point' if d.get('reference_kind')=='operational' else d.get('reference_kind'),
           'landmark':d.get('reference_description'),'surface':d.get('surface'),'vehicle_risk':'unknown','evidence_refs':copy.deepcopy(d.get('evidence',[])),
           'review_status':'draft','fact_check_status':'unverified','reviewed_by':None,'reviewed_at':None,
           'manual_confirmation_required':True,'connection_review_status':'confirmed','physical_passage_confirmed':True}
        result.append({'event':e,'instruction':copy.deepcopy(r['instructions'].get(a['segment_id'],{}))})
    return {'native_id':native_id,'route_id':route_id,'candidates':result,'reason_if_empty':'Âncoras interiores ou sentido diferente exigem divisão rastreável/revisão própria no Editor.'}
def bind_native(p,native_id,event):
    row=next((r for r in native_preview(p) if r['id']==native_id),None)
    require(row and row['eligible_for_binding'],'Transição nativa pendente, rejeitada ou desatualizada.')
    require(row['record']['from_mode']!=row['record']['to_mode'] or event.get('event_type')=='before_vehicle_zone','Ligação no mesmo modo não cria evento de saída/retomada tátil; trate a ação no roteiro.')
    anchors=row['record']['anchors']
    require(any(all(event.get('anchor',{}).get(k)==anchors[key].get(k) for k in ('segment_id','fraction','direction','segment_revision')) for key in ('from','to')),'Evento não corresponde às âncoras revisadas no mapa.')
    require(event.get('from_method')==row['record']['from_mode'] and event.get('to_method')==row['record']['to_mode'],'Métodos divergem da transição nativa.')
    native_risk=row['record'].get('vehicle_risk','unknown')
    require(native_risk=='unknown' or event.get('vehicle_risk')==native_risk,'Risco diverge da revisão no mapa; revise a fonte antes de associar.')
    entry=copy.deepcopy(event);entry['native_transition_id']=native_id
    if row['record'].get('approval_scope')=='physical_guidance':entry['approval_scope']='physical_guidance'
    candidate=copy.deepcopy(p);candidate.setdefault('guidance_events',[]).append(entry);export_extension(candidate)
    require(not any(e['id']==entry['id'] for e in p.get('guidance_events',[])),'Evento já cadastrado.')
    p.setdefault('guidance_events',[]).append(entry)
    route=next(r for r in p['routes'] if r['id']==entry['route_id'])
    p.setdefault('guidance_instruction_hashes',{})[entry['id']]=sha(route['instructions'][entry['anchor']['segment_id']]['text'])
def unbind(p,event_id):
    entry=next((e for e in p.get('guidance_events',[]) if e['id']==event_id),None)
    require(entry is not None,'Associação inexistente.')
    p.setdefault('guidance_event_history',[]).append(copy.deepcopy(entry))
    p['guidance_events']=[e for e in p['guidance_events'] if e['id']!=event_id]
    p.get('guidance_instruction_hashes',{}).pop(event_id,None)
def export_extension(p):
    entries=copy.deepcopy(p.get('guidance_events',[]))
    if not entries:return None
    snapshot=p['source']['snapshot'];segments={s['id']:s for s in snapshot['segments']};routes={r['id']:r for r in p['routes']};seen=set()
    for e in entries:
        require(e.get('id') and e['id'] not in seen,'Evento duplicado ou sem ID.');seen.add(e['id'])
        require(e.get('review_status')=='reviewed' and e.get('fact_check_status')=='verified','Transição requer revisão factual e editorial.')
        require(operational_scope(e),'Aprovação com escopo editorial não libera evento operacional; revise o escopo físico explicitamente.')
        require(e.get('source_revision')==snapshot['revision'] and e.get('source_sha256')==p['source']['sha256'],'Transição pertence a outra fonte/revisão.')
        a=e['anchor'];sid=a['segment_id'];require(sid in segments,'Segmento da transição ausente.')
        require(type(a.get('segment_revision')) is int and a['segment_revision']>0 and a['segment_revision']==snapshot.get('segment_revisions',{}).get(sid),'Revisão do segmento da transição mudou.')
        require(a.get('segment_sha256')==sha(segments[sid]),'Registro do segmento da transição mudou.')
        point_tangent(segments[sid],a['fraction'],a['direction'])
        require(a['fraction']==(0 if a['direction']=='forward' else 1),'Âncora interior exige divisão rastreável no Editor antes de associar ao início de uma instrução.')
        r=routes.get(e.get('route_id'));require(r and r['ready'],'Evento requer roteiro revisado e habilitado para teste.')
        item=next((x for x in r['path'] if x['id']==sid),None)
        require(item and item['forward']==(a['direction']=='forward'),'Sentido do evento diverge do trajeto.')
        iid=r['id']+'-'+sid;sec=next((s for s in r['sections'] if sid in s['segment_ids']),None)
        require(sec and e.get('section_id')==sec['id'] and e.get('instruction_id')==iid and e.get('at_instruction_id')==iid,'Vínculo de trecho/instrução inconsistente.')
        require(r['instructions'].get(sid,{}).get('reviewed') is True,'Instrução da transição sem revisão.')
        text_hash=p.get('guidance_instruction_hashes',{}).get(e['id'])
        require(text_hash is None or text_hash==sha(r['instructions'][sid]['text']),'Texto da instrução mudou; retire a associação e revise novamente.')
        require(e.get('from_method') in MODES and e.get('to_method') in MODES,'Método desconhecido.')
        require(_mode(segments[sid])==e['to_method'],'Método de orientação diverge dos atributos do segmento de destino.')
        require(e.get('event_type') in ('leave_tactile','resume_tactile','before_vehicle_zone'),'Tipo de evento inválido.')
        require(e['event_type']!='resume_tactile' or e['to_method']=='tactile_follow','Retomada exige método tátil.')
        require(e['event_type'] not in ('leave_tactile','before_vehicle_zone') or e['to_method']=='metric_guidance','Saída/aviso métrico exige orientação métrica.')
        require(e.get('manual_confirmation_required') is True and e.get('connection_review_status')=='confirmed' and e.get('physical_passage_confirmed') is True,'Passagem e confirmação manual obrigatórias.')
        for field in ('landmark','surface','reviewed_by','reviewed_at'):require(isinstance(e.get(field),str) and e[field].strip(),'Campo da transição pendente: '+field)
        try:reviewed_at=datetime.fromisoformat(e['reviewed_at'].replace('Z','+00:00'));require(reviewed_at.tzinfo is not None,'Data de revisão exige fuso horário.')
        except ValueError:raise ValueError('Data de revisão inválida.')
        evidence=e.get('evidence_refs')
        require(e.get('reference_kind') in ('operational_point','physical_landmark','tactile_physical') and isinstance(evidence,list) and bool(evidence) and all(isinstance(x,(str,dict)) and bool(x) for x in evidence),'Referência/evidência pendente.')
        require(e.get('vehicle_risk') in ('present','absent'),'Risco de veículos exige revisão explícita.')
        d=e.get('distance',{})
        require(d.get('method') in ('map_geometry','field_measurement') and isinstance(d.get('source'),str) and bool(d['source'].strip()),'Fonte/método da distância pendente.')
        require(type(d.get('meters')) in (float,int) and math.isfinite(d['meters']) and d['meters']>0 and type(d.get('uncertainty_m')) in (float,int) and math.isfinite(d['uncertainty_m']) and d['uncertainty_m']>=0,'Distância/incerteza inválida.')
        require(e['event_type']!='before_vehicle_zone' or e['vehicle_risk']=='present','Aviso de veículos inconsistente.')
        if e.get('native_transition_id'):
            row=next((x for x in native_preview(p) if x['id']==e['native_transition_id']),None)
            require(row and row['eligible_for_binding'],'Transição nativa mudou ou tem revisão pendente.')
    return {'contract_version':CONTRACT,'schema_version':1,'source_revision':snapshot['revision'],'source_sha256':p['source']['sha256'],'entries':entries}
def provenance(p,extension):
    ids={e['anchor']['segment_id'] for e in extension['entries']};segments={s['id']:s for s in p['source']['snapshot']['segments']}
    return {sid:{'revision':p['source']['snapshot']['segment_revisions'][sid],'sha256':sha(segments[sid]),'canonical_json':encoded(segments[sid]).decode()} for sid in ids}
def route_requirements(p):
    # Historical projects/packages retain their original contract. Newly imported
    # sources and explicit configuration opt into the reviewed transition gates.
    if not p.get('guidance_configuration') and not p['source']['snapshot'].get('guidance_context'):return []
    required=[];segments={s['id']:s for s in p['source']['snapshot']['segments']};native=native_preview(p)
    bound={(e['route_id'],e['anchor']['segment_id'],e['event_type']) for e in p.get('guidance_events',[])}
    for r in p['routes']:
        if not r['ready']:continue
        previous=None
        for i,item in enumerate(r['path']):
            s=segments[item['id']];mode=_mode(s)
            if mode is None:required.append({'route_id':r['id'],'segment_id':s['id'],'issue':'guidance_method_pending'})
            if mode=='metric_guidance' and not settings(p)['allow_metric_guidance']:required.append({'route_id':r['id'],'segment_id':s['id'],'issue':'metric_guidance_disabled'})
            event='resume_tactile' if mode=='tactile_follow' else 'leave_tactile'
            has_binding=(r['id'],s['id'],event) in bound or event=='leave_tactile' and (r['id'],s['id'],'before_vehicle_zone') in bound
            if ((i and mode!=previous) or (not i and mode!='tactile_follow')) and not has_binding:
                required.append({'route_id':r['id'],'segment_id':s['id'],'issue':'reviewed_transition_binding_missing'})
            if (s.get('rua') is True or s.get('vehicle_risk')=='present') and (r['id'],s['id'],'before_vehicle_zone') not in bound:
                required.append({'route_id':r['id'],'segment_id':s['id'],'issue':'prior_vehicle_warning_missing'})
            previous=mode
        # A silent topological join can still have a physical-review dependency.
        # Its review must never manufacture a spoken event or a checkpoint.
        for before,after in zip(r['path'],r['path'][1:]):
            related=[];approved=False
            for row in native:
                a=row['record'].get('anchors',{}).get('from',{});b=row['record'].get('anchors',{}).get('to',{})
                if {a.get('segment_id'),b.get('segment_id')}!={before['id'],after['id']}:continue
                related.append(row)
                if ((a.get('segment_id'),b.get('segment_id'))==(before['id'],after['id'])
                    and (a.get('direction'),b.get('direction'))==('forward' if before['forward'] else 'reverse','forward' if after['forward'] else 'reverse')
                    and (a.get('fraction'),b.get('fraction'))==(1 if before['forward'] else 0,0 if after['forward'] else 1) and row['eligible_for_binding']):approved=True
            if related and not approved:required.append({'route_id':r['id'],'segment_id':after['id'],'issue':'physical_connection_review_pending'})
    return required
