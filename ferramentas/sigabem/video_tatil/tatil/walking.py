"""Walking v1: independent mission exchange, local evidence review, no map writes."""
import copy
import math
import sqlite3
import threading
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from .operator_profile import validate_profile,collector_summary
from mission_exchange import encode, decode, digest, uid, now, identifier, timestamp, require, pack, unpack, safe_name

LABELS={'accessible_path':'Caminho acessível','general_circulation':'Circulação geral'}
CATEGORIES={'step_stairs','ramp','uneven_surface','narrow_passage','obstacle','crossing','other'}
COLLECTION=dict(video=True,occurrence_photos=True,sensors_optional=True)

def text(v,limit=6000,required=False):
    require(isinstance(v,str) and len(v)<=limit and (not required or bool(v.strip())),'Texto inválido.');return v

def number(v,low=-math.inf,high=math.inf):return type(v) in (int,float) and math.isfinite(v) and low<=v<=high
def ms(v):return type(v) is int and 0<=v<=86_400_000
def coordinates(v):
    require(isinstance(v,list) and len(v)==2 and number(v[0],-180,180) and number(v[1],-90,90),'Coordenada WGS84 inválida.');return v

def point(v):
    require(isinstance(v,dict),'Ponto inválido.');identifier(v.get('id'));text(v.get('label'),200,True);coordinates(v.get('coordinates'))
    if 'feature_id' in v:text(v['feature_id'],512,True)

def validate_mission(m):
    require(isinstance(m,dict),'Missão de caminhada inválida.')
    for k in ('id','project_id'):identifier(m.get(k))
    require(m.get('module_id')=='walking' and type(m.get('module_version')) is int and m['module_version']==1,'Versão de caminhada inválida.')
    require(type(m.get('revision')) is int and m['revision']==1 and type(m.get('map_revision')) is int and m['map_revision']>=0,'Revisão inválida.')
    text(m.get('title'),160,True);text(m.get('instructions'));timestamp(m.get('created_at'))
    op=m.get('operator');require(isinstance(op,dict),'Operador ausente.');identifier(op.get('id'));text(op.get('name'),100,True)
    require(m.get('submode') in LABELS,'Submodo de caminhada inválido.')
    p=m.get('planned');require(isinstance(p,dict),'Percurso planejado ausente.');point(p.get('start'));point(p.get('end'))
    w=p.get('waypoints');require(isinstance(w,list) and len(w)<=100,'Pontos de passagem inválidos.')
    for v in w:point(v)
    require(len({v['id'] for v in w})==len(w),'Pontos de passagem repetidos.')
    known={}
    for v in [p['start'],*w,p['end']]:
        require(v['id'] not in known or known[v['id']]==v,'Mesmo ponto com descrições/coordenadas divergentes.');known[v['id']]=v
    require(p.get('direction') in ('clockwise','counterclockwise','unspecified'),'Sentido inválido.')
    line=p.get('suggested_path')
    if line is not None:
        require(isinstance(line,dict) and line.get('type')=='LineString' and isinstance(line.get('coordinates'),list) and 2<=len(line['coordinates'])<=10000,'Linha sugerida inválida.')
        for co in line['coordinates']:coordinates(co)
    require(m.get('collection')==COLLECTION,'Coleta de caminhada inválida.')
    require(isinstance(m.get('return_contact'),dict),'Contato inválido.')
    if m['return_contact'].get('email') is not None:text(m['return_contact']['email'],254)
    return m

def make_mission(req,project_id,map_revision):
    require(isinstance(req,dict),'Pedido inválido.')
    m=dict(id=req.get('id') or uid(),project_id=project_id,module_id='walking',module_version=1,revision=1,
           title=req.get('title'),instructions=req.get('instructions',''),created_at=req.get('created_at') or now(),
           map_revision=map_revision,submode=req.get('submode'),planned=copy.deepcopy(req.get('planned')),
           operator=copy.deepcopy(req.get('operator')),collection=copy.deepcopy(COLLECTION),return_contact=copy.deepcopy(req.get('return_contact',{})))
    return validate_mission(m)

def validate_map(g):
    require(isinstance(g,dict) and g.get('type')=='FeatureCollection' and isinstance(g.get('features'),list) and len(g['features'])<=50000,'Mapa offline inválido.')
    # Geometry validation is shared, never opens the operational map database.
    from .missions import geometry
    for f in g['features']:
        require(isinstance(f,dict) and f.get('type')=='Feature' and isinstance(f.get('properties'),dict),'Feição inválida.');geometry(f.get('geometry'))

def export_bundle(missions,geojson,title='Missões de Caminhada',bundle_id=None):
    require(isinstance(missions,list) and 0<len(missions)<=1000,'Selecione missões de caminhada.')
    for m in missions:validate_mission(m)
    require(len({m['id'] for m in missions})==len(missions) and len({(m['project_id'],m['map_revision']) for m in missions})==1,'Missões duplicadas ou bases divergentes.')
    validate_map(geojson);text(title,160,True)
    b=dict(id=bundle_id or uid(),project_id=missions[0]['project_id'],title=title,created_at=now(),mission_ids=[m['id'] for m in missions])
    return pack(b['project_id'],'missions','walking',{'bundle.json':encode(b),'missions.json':encode(missions),'map.geojson':encode(geojson)},b['id'],b['created_at'])

def envelope(raw,kind):
    m,f=unpack(raw);require(m['module_id']=='walking' and m['module_version']==1 and m['kind']==kind,'Use um pacote Caminhada v1.');return m,f

def validate_bundle(raw):
    manifest,files=envelope(raw,'missions');require(set(files)=={'bundle.json','missions.json','map.geojson'},'Arquivos do pacote de caminhada inválidos.')
    b=decode(files['bundle.json']);missions=decode(files['missions.json']);geo=decode(files['map.geojson']);validate_map(geo)
    require(isinstance(b,dict) and b.get('id')==manifest['package_id'] and b.get('project_id')==manifest['project_id'] and b.get('created_at')==manifest['created_at'],'Identidade do pacote divergente.');text(b.get('title'),160,True)
    require(isinstance(missions,list) and 0<len(missions)<=1000,'Missões ausentes.')
    for m in missions:validate_mission(m);require(m['project_id']==manifest['project_id'],'Projeto divergente.')
    require(len({m['id'] for m in missions})==len(missions) and b.get('mission_ids')==[m['id'] for m in missions] and len({m['map_revision'] for m in missions})==1,'Índice de missões divergente.')
    return dict(manifest=manifest,bundle=b,missions=missions,geojson=geo)

def position(p):
    if p is None:return
    require(isinstance(p,dict),'Posição inválida.');coordinates(p.get('coordinates'));require(number(p.get('accuracy_m'),0),'Precisão GPS ausente/inválida.')
    require(p.get('altitude_m') is None or number(p['altitude_m']),'Altitude inválida.')

def telemetry(obj,duration):
    require(isinstance(obj,dict) and obj.get('clock')=='media_elapsed_ms' and isinstance(obj.get('capabilities'),dict),'Relógio/capacidades de sensores inválidos.')
    samples=obj.get('samples');require(isinstance(samples,list) and len(samples)<=200000,'Amostras inválidas.');last=-1
    for s in samples:
        require(isinstance(s,dict) and ms(s.get('elapsed_ms')) and last<=s['elapsed_ms']<=duration,'Tempo de sensor inválido.');last=s['elapsed_ms'];position(s.get('position'))
        for key,lo,hi in [('heading_deg',0,360),('pitch_deg',-180,180),('roll_deg',-180,180),('altitude_m',-math.inf,math.inf),('altitude_accuracy_m',0,math.inf)]:
            require(s.get(key) is None or number(s[key],lo,hi),'Sensor inválido: '+key)
        require(s.get('steps') is None or type(s['steps']) is int and s['steps']>=0,'Passos inválidos.')
    return obj

def validate_execution(e,m,files):
    require(isinstance(e,dict),'Execução inválida.');identifier(e.get('id'))
    validate_profile(e)
    require(e.get('project_id')==m['project_id'] and e.get('mission_id')==m['id'] and type(e.get('mission_revision')) is int and e['mission_revision']==m['revision'] and e.get('submode')==m['submode'],'Execução diverge da missão.')
    require(e.get('operator_id')==m['operator']['id'],'Operador da execução diverge da missão.')
    for k in ('started_at','finished_at'):timestamp(e.get(k))
    require(datetime.fromisoformat(e['finished_at'].replace('Z','+00:00'))>=datetime.fromisoformat(e['started_at'].replace('Z','+00:00')),'Término anterior ao início.')
    require(e.get('status') in ('completed','partial'),'Estado inválido.');text(e.get('notes',''))
    media=e.get('media');require(isinstance(media,list) and 1<=len(media)<=500,'Mídias inválidas.');ids=set();used=set();videos=[];photos=set()
    for f in media:
        require(isinstance(f,dict),'Mídia inválida.');identifier(f.get('id'));name=safe_name(f.get('file'))
        require(name.startswith('media/') and name in files and name not in used and f['id'] not in ids,'Mídia repetida ou ausente.');ids.add(f['id']);used.add(name)
        require(f.get('kind') in ('video','photo') and type(f.get('bytes')) is int and f['bytes']==len(files[name])>0 and f.get('sha256')==digest(files[name]),'Mídia/hash divergente.')
        text(f.get('mime'),100,True);require(f['mime'].startswith('video/' if f['kind']=='video' else 'image/'),'Tipo de mídia inválido.')
        if f['kind']=='video':videos.append(f['id'])
        else:photos.add(f['id'])
    take=e.get('recording');require(isinstance(take,dict) and videos==[take.get('media_id')] and take.get('clock')=='media_elapsed_ms' and ms(take.get('duration_ms')) and take['duration_ms']>0 and take.get('termination') in ('stop','interrupted'),'Gravação aceita inválida.')
    timestamp(take.get('time_origin'));duration=take['duration_ms']
    observed=e.get('observed');require(isinstance(observed,dict) and (observed.get('same_physical_start_end') is None or type(observed['same_physical_start_end']) is bool),'Fechamento observado inválido.')
    events=e.get('events');require(isinstance(events,list) and 2<=len(events)<=10000,'Eventos inválidos.')
    eventids=set();visited=[];photo_links=set();last=-1;wayids=[v['id'] for v in m['planned']['waypoints']]
    for i,v in enumerate(events):
        require(isinstance(v,dict),'Evento inválido.');identifier(v.get('id'));require(v['id'] not in eventids,'Evento repetido.');eventids.add(v['id'])
        require(ms(v.get('elapsed_ms')) and last<=v['elapsed_ms']<=duration,'Tempo de evento inválido.');last=v['elapsed_ms'];kind=v.get('type')
        require(kind in ('start','passage','occurrence','blockage','detour','finish'),'Tipo de evento inválido.')
        if i==0:require(kind=='start' and last==0 and v.get('manual_confirmed') is True,'Confirmar manualmente o início em zero.')
        elif i==len(events)-1:require(kind=='finish' and last==duration and type(v.get('arrived')) is bool,'Evento final deve declarar chegada e duração.')
        else:require(kind not in ('start','finish'),'Início/fim intermediário inválido.')
        if kind=='passage':
            pid=v.get('point_id');require(pid in wayids and pid not in visited and (not visited or wayids.index(pid)>wayids.index(visited[-1])),'Passagem repetida/desordenada/desconhecida.');visited.append(pid)
        elif v.get('point_id') is not None:require(v['point_id'] in wayids+[m['planned']['start']['id'],m['planned']['end']['id']],'Ponto do evento desconhecido.')
        if kind=='occurrence':require(v.get('category') in CATEGORIES,'Categoria de ocorrência inválida.')
        text(v.get('note',''));position(v.get('position'));links=v.get('photo_ids',[])
        require(isinstance(links,list) and all(isinstance(x,str) for x in links) and len(set(links))==len(links) and set(links)<=photos,'Foto de evento inválida.');photo_links.update(links)
    require(photo_links==photos,'Foto sem vínculo com evento.')
    if e['status']=='completed':require(visited==wayids and take['termination']=='stop' and events[-1]['arrived'],'Execução incompleta deve ser enviada como partial.')
    tele=None;name=e.get('telemetry_file')
    if name is not None:
        safe_name(name);require(name.startswith('telemetry/') and name in files,'Arquivo de sensores ausente.');used.add(name);tele=telemetry(decode(files[name]),duration)
    return used,analysis(e,m,tele,visited)

def analysis(e,m,tele,visited):
    samples=(tele or {}).get('samples',[]);gps=[{'elapsed_ms':s['elapsed_ms'],**s['position']} for s in samples if s.get('position')]
    warnings=['GPS e sensores não certificam geometria nem acessibilidade. Revisão humana necessária.']
    if not gps:warnings.append('Sem amostras GPS: a coleta continua válida.')
    missing=[p['id'] for p in m['planned']['waypoints'] if p['id'] not in visited]
    if missing:warnings.append('Há pontos de passagem não visitados.')
    blocked={v.get('point_id') for v in e['events'] if v['type']=='blockage'}
    sensor_summary={}
    for key in ('heading_deg','pitch_deg','roll_deg','altitude_m','altitude_accuracy_m','steps'):
        values=[s[key] for s in samples if s.get(key) is not None]
        sensor_summary[key]=dict(count=len(values),min=min(values) if values else None,max=max(values) if values else None)
    return dict(submode_label=LABELS[m['submode']],status=e['status'],duration_ms=e['recording']['duration_ms'],
                planned=copy.deepcopy(m['planned']),observed=dict(gps_samples=gps,same_physical_start_end=e['observed'].get('same_physical_start_end')),
                waypoint_results=[dict(id=p['id'],label=p['label'],status='visited' if p['id'] in visited else 'blocked' if p['id'] in blocked else 'not_visited') for p in m['planned']['waypoints']],
                events=copy.deepcopy(e['events']),collector=collector_summary(e),sensor_sample_count=len(samples),sensor_summary=sensor_summary,warnings=warnings,accessibility_assessment=None,map_applied=False)

def validate_results(raw):
    manifest,files=envelope(raw,'results');require('results.json' in files,'Resultados ausentes.');data=decode(files['results.json'])
    require(isinstance(data,dict) and isinstance(data.get('missions'),list) and isinstance(data.get('executions'),list) and 0<len(data['missions'])<=1000 and 0<len(data['executions'])<=1000,'Índice de resultados inválido.')
    missions={};executions=[];seen=set();used={'results.json'}
    for m in data['missions']:
        validate_mission(m);require(m['project_id']==manifest['project_id'] and m['id'] not in missions,'Missão/projeto duplicado ou divergente.');missions[m['id']]=m
    for e in data['executions']:
        require(isinstance(e,dict) and isinstance(e.get('mission_id'),str) and e['mission_id'] in missions,'Missão original ausente.');links,report=validate_execution(e,missions[e['mission_id']],files)
        require(e['id'] not in seen and e['id'] not in missions,'Identidade de execução repetida.');seen.add(e['id']);used.update(links)
        executions.append(dict(evidence=e,analysis=report))
    require(used==set(files) and {x['evidence']['mission_id'] for x in executions}==set(missions),'Arquivos ou missões sem vínculo.')
    return dict(manifest=manifest,missions=list(missions.values()),executions=executions,files=files)

def execution_fingerprint(e,checksums):
    """Identity includes exact bytes of every linked original, independent of ZIP ID."""
    names={m['file'] for m in e['media']}
    if e.get('telemetry_file'):names.add(e['telemetry_file'])
    require(names<=set(checksums),'Hashes dos arquivos vinculados ausentes.')
    return digest(encode(dict(evidence=e,linked_files={name:checksums[name] for name in sorted(names)})))

class WalkingStore:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
        with self.db() as db:db.execute('CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT PRIMARY KEY,body BLOB NOT NULL)')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.root/'walking.sqlite3',timeout=15)
        try:
            with db:yield db
        finally:db.close()
    def _get(self,db,kind,key):
        identifier(key);row=db.execute('SELECT body FROM records WHERE kind=? AND id=?',(kind,key)).fetchone();return decode(row[0]) if row else None
    def _put(self,db,kind,key,obj):db.execute('INSERT INTO records VALUES(?,?,?)',(kind,key,encode(obj)))
    def list_missions(self):
        with self.db() as db:return [decode(x[0]) for x in db.execute("SELECT body FROM records WHERE kind='mission' ORDER BY rowid DESC")]
    def save_mission(self,req,project_id,map_revision):
        m=make_mission(req,project_id,map_revision)
        with self.lock,self.db() as db:
            old=self._get(db,'mission',m['id']);require(old is None or old==m,'ID de missão reutilizado com conteúdo diferente.')
            if old is None:self._put(db,'mission',m['id'],m)
        return m
    def export_bundle(self,ids,geojson,title='Missões de Caminhada'):
        require(isinstance(ids,list),'Seleção inválida.')
        with self.lock,self.db() as db:
            missions=[self._get(db,'mission',key) for key in ids]
            fingerprint=digest(encode(dict(missions=missions,geojson=geojson,title=title)));key='bundle:'+fingerprint
            old=self._get(db,'bundle',key)
            if old:
                raw=(self.root/'bundles'/old['sha256']).read_bytes();require(digest(raw)==old['sha256'],'Bundle local corrompido.');return raw
            raw=export_bundle(missions,geojson,title);folder=self.root/'bundles';folder.mkdir(exist_ok=True);(folder/digest(raw)).write_bytes(raw)
            self._put(db,'bundle',key,dict(sha256=digest(raw)));return raw
    def _stored_fingerprint(self,db,item):
        if item.get('content_fingerprint'):return item['content_fingerprint']
        # Pre-fingerprint records retain their ZIPs. Recover from verified local
        # originals only, never from the candidate import or a lossy analysis.
        e=item['evidence']
        if not e.get('telemetry_file'):
            return execution_fingerprint(e,{m['file']:m['sha256'] for m in e['media']})
        found=set()
        for row in db.execute("SELECT body FROM records WHERE kind='package'"):
            package=decode(row[0]);path=self.root/'originals'/package['zip_sha256']
            if not path.is_file():continue
            raw=path.read_bytes();require(digest(raw)==package['zip_sha256'],'Original local corrompido.')
            manifest,files=envelope(raw,'results')
            require(digest(encode(manifest))==package['manifest_hash'],'Manifesto local corrompido.')
            results=decode(files['results.json'])
            if any(old==e for old in results['executions']):found.add(execution_fingerprint(e,manifest['checksums']))
        require(len(found)==1,'Não foi possível confirmar identidade legada: original ausente ou conteúdo conflitante; revisão necessária.')
        return next(iter(found))

    def receive(self,raw,preview=True):
        data=validate_results(raw);manifest=data['manifest'];files=data['files'];items=data['executions']
        with self.lock,self.db() as db:
            phash=digest(encode(manifest));pkey='package:'+manifest['package_id'];oldpackage=self._get(db,'package',pkey)
            require(oldpackage is None or oldpackage['manifest_hash']==phash,'ID de pacote reutilizado com conteúdo diferente.')
            for m in data['missions']:
                old=self._get(db,'mission',m['id']);require(old is None or old==m,'Missão original diverge da conhecida.')
                require(db.execute('SELECT kind FROM records WHERE id=?',(m['id'],)).fetchone() in (None,('mission',)),'Identidade já usada por outro registro.')
            summaries=[]
            for item in items:
                e=item['evidence'];old=self._get(db,'execution',e['id']);require(old is None or old['evidence']==e,'ID de execução reutilizado com conteúdo diferente.')
                fingerprint=execution_fingerprint(e,manifest['checksums'])
                require(old is None or self._stored_fingerprint(db,old)==fingerprint,'ID de execução reutilizado com conteúdo diferente nos arquivos vinculados.')
                require(db.execute('SELECT kind FROM records WHERE id=?',(e['id'],)).fetchone() in (None,('execution',)),'Identidade já usada por outro registro.')
                item.update(id=e['id'],mission_id=e['mission_id'],content_fingerprint=fingerprint,review=dict(status='pending',notes=''),received_at=now())
                m=next(m for m in data['missions'] if m['id']==e['mission_id'])
                summaries.append(dict(id=e['id'],mission_title=m['title'],duplicate=old is not None,analysis=item['analysis']))
            result=dict(module_id='walking',package_id=manifest['package_id'],project_id=manifest['project_id'],new=sum(not x['duplicate'] for x in summaries),duplicates=sum(x['duplicate'] for x in summaries),executions=summaries)
            if preview:return result
            # Content-addressed originals are immutable. Only verified files are stored.
            folder=self.root/'originals';folder.mkdir(exist_ok=True)
            original=raw.read_bytes() if isinstance(raw,Path) else raw
            for blob in [original,*files.values()]:
                target=folder/digest(blob)
                if target.exists():require(target.read_bytes()==blob,'Original local corrompido.')
                else:
                    temp=folder/(uid()+'.part');temp.write_bytes(blob);temp.replace(target)
            for m in data['missions']:
                if self._get(db,'mission',m['id']) is None:self._put(db,'mission',m['id'],m)
            for item in items:
                if self._get(db,'execution',item['id']) is None:self._put(db,'execution',item['id'],item)
            if oldpackage is None:self._put(db,'package',pkey,dict(manifest_hash=phash,zip_sha256=digest(original)))
            return result
    def summary(self):
        with self.db() as db:
            rows=[decode(x[0]) for x in db.execute("SELECT body FROM records WHERE kind='execution' ORDER BY rowid DESC")]
        missions={m['id']:m for m in self.list_missions()}
        return dict(missions=list(missions.values()),executions=[dict(id=e['id'],mission_title=missions[e['mission_id']]['title'],status=e['evidence']['status'],collector=collector_summary(e['evidence']),review=e['review'],submode_label=e['analysis']['submode_label']) for e in rows])
    def detail(self,key):
        with self.db() as db:
            item=self._get(db,'execution',key)
            mission=self._get(db,'mission',item['mission_id']) if item else None
        if item is None:raise FileNotFoundError('Execução de caminhada não encontrada.')
        item['collector']=collector_summary(item['evidence'])
        item['mission_recipient']=copy.deepcopy(mission['operator']) if mission else None
        return item
    def media_file(self,key,media_id):
        e=self.detail(key);m=next((m for m in e['evidence']['media'] if m['id']==media_id),None);require(m is not None,'Mídia fora da execução.');return self.root/'originals'/m['sha256'],m
    def review(self,key,status,notes=''):
        require(status in ('pending','accepted_for_analysis','rejected'),'Decisão de revisão inválida.');text(notes)
        with self.lock,self.db() as db:
            item=self._get(db,'execution',key);require(item is not None,'Execução inexistente.');item['review']=dict(status=status,notes=notes,at=now());db.execute("UPDATE records SET body=? WHERE id=? AND kind='execution'",(encode(item),key))
        return item
