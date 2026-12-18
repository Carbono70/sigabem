"""Tactile mission domain: map snapshots -> plans -> evidence -> review.

Only the coordinator's explicit integration command can change the map.
Original evidence is immutable. The generic ZIP envelope lives separately.
"""
import copy
import io
import math
import mimetypes
import sqlite3
import threading
from contextlib import contextmanager, nullcontext
from pathlib import Path
from mission_exchange import encode, decode, digest, uid, now, identifier, timestamp, require, pack, unpack
from .mission_rules import CHECKS, PROFILE_VERSION, assess, validate_measurements, number
from .mission_packages import PackageStore
from .collection import OPTIONS, collection, return_contact, validate_telemetry, telemetry_summary

MODULE = 'tactile'
KINDS = ('direcional','alerta','indeterminado')
VIDEO_SUFFIXES = ('.mov','.mp4','.m4v','.webm','.mkv','.avi')
PHOTO_SUFFIXES = ('.jpg','.jpeg','.png','.webp')
HISTORY_WARNING = 'Esta coleta corrige uma execução anterior ainda não recebida. A referência original foi preservada; confira o histórico antes de aprovar.'


def text(value, limit=2000, required=False):
    require(isinstance(value,str) and len(value)<=limit and (not required or bool(value.strip())), 'Texto ausente ou grande demais.')
    return value.strip()


def counts(value, nullable=True):
    if value is None and nullable:
        return None
    require(isinstance(value,dict) and set(value)==set(KINDS) and all(type(n) is int and 0<=n<=1000000 for n in value.values()), 'Informe contagens inteiras por tipo, entre 0 e 1.000.000.')
    return value


def geometry(g):
    require(isinstance(g,dict) and g.get('type') in ('Point','MultiPoint','LineString','MultiLineString','Polygon','MultiPolygon'), 'Geometria não suportada.')
    depth={'Point':0,'MultiPoint':1,'LineString':1,'MultiLineString':2,'Polygon':2,'MultiPolygon':3}[g['type']]
    def walk(v, remaining):
        require(isinstance(v,list) and len(v)>0, 'Coordenadas inválidas.')
        if remaining==0:
            require(len(v)==2 and number(v[0],-180,180) and number(v[1],-90,90), 'Use longitude/latitude WGS84.')
        else:
            for x in v:walk(x,remaining-1)
    walk(g.get('coordinates'),depth)
    if g['type']=='LineString':require(len(g['coordinates'])>=2, 'Segmento sem dois extremos.')


class MissionStore(PackageStore):
    def __init__(self, root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.media=self.root/'media';self.media.mkdir(exist_ok=True)
        self.lock=threading.RLock()
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS objects(kind TEXT NOT NULL,id TEXT PRIMARY KEY,project_id TEXT NOT NULL,body TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS object_kind ON objects(kind,project_id)')
    @contextmanager
    def db(self):
        con=sqlite3.connect(self.root/'missions.sqlite3',timeout=15)
        con.execute('PRAGMA synchronous=FULL')
        try:
            with con:yield con
        finally:con.close()
    def put(self,db,kind,item):
        db.execute('INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body', (kind,item['id'],item['project_id'],encode(item).decode()))
    def get(self,db,key,kind=None):
        identifier(key)
        row=db.execute('SELECT kind,body FROM objects WHERE id=?',(key,)).fetchone()
        if not row or kind is not None and row[0]!=kind:raise FileNotFoundError('Registro não encontrado.')
        return decode(row[1])
    def items(self,db,kind):
        return [decode(row[0]) for row in db.execute('SELECT body FROM objects WHERE kind=? ORDER BY rowid DESC',(kind,))]
    def summary(self):
        with self.db() as db:
            bases=[{k:v for k,v in x.items() if k not in ('geojson','segments')}|{'segment_count':len(x['segments'])} for x in self.items(db,'base')]
            missions=self.items(db,'mission')
            executions=self.items(db,'execution')
            bundles=self.items(db,'bundle')
        return dict(bases=bases,missions=missions,executions=executions,bundles=bundles,checks=CHECKS,profile_version=PROFILE_VERSION,collection_options=[dict(id=k,label=l,help=h,group=g,default=v) for k,l,h,g,v in OPTIONS])
    def detail(self,kind,key):
        with self.db() as db:return self.get(db,key,kind)
    def import_map(self,raw):
        require(len(raw)<=32*1024**2, 'Exporte um recorte do mapa de até 32 MB.')
        obj=decode(raw);require(isinstance(obj,dict) and obj.get('type')=='FeatureCollection','Importe o GeoJSON exportado pelo Mapa de Acessibilidade.')
        meta=obj.get('gragoata',{});project=meta.get('project',{})
        identifier(project.get('id'));text(project.get('name'),200,True)
        require(type(project.get('revision')) is int and project['revision']>=0, 'A exportação precisa identificar a revisão do projeto.')
        require(meta.get('coordinate_system')=='EPSG:4326', 'A base deve informar EPSG:4326.')
        features=obj.get('features');require(isinstance(features,list) and 0<len(features)<=50000,'Lista de feições inválida.')
        segments=[];context=[];seen=set()
        for f in features:
            require(isinstance(f,dict) and f.get('type')=='Feature','Feição inválida.')
            geometry(f.get('geometry'));prop=f.get('properties',{});require(isinstance(prop,dict),'Atributos inválidos.')
            # Map entity IDs may contain namespaces (e.g. tactile-alert/UUID).
            # They are opaque database identifiers, never filesystem paths.
            ident=f.get('id');require(isinstance(ident,str) and 0<len(ident)<=512 and all(ord(c)>=32 for c in ident),'Identificador da feição inválido.')
            require(ident not in seen,'Feição repetida.');seen.add(ident)
            if prop.get('type')=='route':
                gm=prop.get('_gragoata',{});require(gm.get('id')==ident and type(gm.get('rev')) is int and gm['rev']>0,'Segmento sem identificação e revisão estáveis.')
                require(f['geometry']['type']=='LineString','Segmento precisa de LineString.')
                segments.append(dict(id=ident,rev=gm['rev'],number=str(prop.get('number','')),geometry=f['geometry'],attributes={k:v for k,v in prop.items() if k!='_gragoata'}))
            # Field context deliberately excludes local source records, file paths and tokens.
            context_prop={k:prop[k] for k in ('name','type','number','number_namespace','piso_tatil','rua','covered_area','building','level') if k in prop}
            # Geometry constraints need the layer classification; do not export
            # private source metadata or local paths with the field context.
            layer_id=prop.get('_gragoata',{}).get('layer_id')
            if layer_id:context_prop['source_layer_id']=layer_id
            context.append(dict(type='Feature',id=ident,geometry=f['geometry'],properties=context_prop))
        require(bool(segments),'A exportação não contém segmentos. Use a camada Rotas ou o mapa completo.')
        key='base-'+digest(encode(obj));base=dict(id=key,project_id=project['id'],project_name=project['name'],map_revision=project['revision'],imported_at=now(),segments=segments,geojson=dict(type='FeatureCollection',features=context))
        with self.lock,self.db() as db:
            old=db.execute('SELECT body FROM objects WHERE id=?',(key,)).fetchone()
            if old:return decode(old[0])
            self.put(db,'base',base)
        return base
    def save_mission(self,req,_db=None,_base=None):
        with self.lock,(nullcontext(_db) if _db is not None else self.db()) as db:
            base=_base if _base is not None else self.get(db,req.get('base_id'),'base');old=self.get(db,req['id'],'mission') if req.get('id') else None
            if old:
                if old['revision']!=req.get('revision'):raise RuntimeError('A missão mudou; recarregue antes de salvar.')
                require(old['status']=='draft','Uma missão emitida é imutável. Duplique para criar outra.')
            version=old.get('module_version',1) if old else req.get('module_version',2)
            require(type(version) is int and version in (1,2,3),'Versão de missão inválida.')
            ids=req.get('segment_ids');require(isinstance(ids,list) and all(isinstance(k,str) for k in ids) and 0<len(ids)<=100 and len(set(ids))==len(ids),'Selecione de 1 a 100 segmentos, sem repetições.')
            if version==2:require(len(ids)==1,'Cada nova missão corresponde a um segmento. Use a criação em lote.')
            available={s['id']:s for s in base['segments']};require(all(x in available for x in ids),'Segmento fora da base selecionada.')
            selected=req.get('checks',[]);require(isinstance(selected,list) and selected and len(set(selected))==len(selected) and all(c in {x['id'] for x in CHECKS} for c in selected),'Selecione verificações válidas.')
            size=req.get('tile_cm');require(size is None or number(size,5,100),'Dimensão da placa deve estar entre 5 e 100 cm, ou ficar não informada.')
            operator=req.get('operator',{});require(isinstance(operator,dict),'Agente inválido.');name=text(operator.get('name'),100,True)
            opid=operator.get('id') or uid();identifier(opid)
            contexts=req.get('contexts',{});require(isinstance(contexts,dict) and set(contexts)<=set(ids),'Contexto de segmento inválido.')
            clean={}
            for sid in ids:
                c=contexts.get(sid,{});require(isinstance(c,dict),'Contexto inválido.')
                clean[sid]={k:text(c.get(k,''),1000) for k in ('start_description','end_description','context')}
                clean[sid]['direction']=c.get('direction','A-B');require(clean[sid]['direction'] in ('A-B','B-A'),'Sentido inválido.')
            mission=dict(id=old['id'] if old else uid(),project_id=base['project_id'],base_id=base['id'],map_revision=base['map_revision'],revision=old['revision']+1 if old else 1,status='draft',
                         created_at=old['created_at'] if old else now(),updated_at=now(),title=text(req.get('title'),160,True),campaign=text(req.get('campaign',''),120),
                         operator=dict(id=opid,name=name),instructions=text(req.get('instructions',''),6000),segments=[available[x] for x in ids],contexts=clean,checks=selected,tile_cm=size,
                         profile_version=PROFILE_VERSION,profile=dict(checks=[x for x in CHECKS if x['id'] in selected],required_media=['start_photo','end_photo','video'],
                         steps=['Localizar o início e confirmar o segmento','Confirmar contexto e fotografar o início','Filmar e fotografar o final','Conferir e exportar a execução'],
                         answers=dict(installation=['plates','individual_reliefs','unknown'],tactile=['full','partial','no','unknown'],condition=['good','regular','bad','blocked','unknown'],wetness=['dry','damp','wet','mixed','unknown'],obstacles=['yes','no','unknown'],obstacle_context=['circulation','permanence','unknown']),
                         measurements=dict(directional_width='cm',obstacle_distance='cm',lrv_difference='points')))
            if version in (2,3):
                mission.update(module_version=version,collection=collection(req.get('collection')),return_contact=return_contact(req.get('return_contact')),batch_id=old.get('batch_id') if old else req.get('batch_id'))
                if mission['batch_id'] is not None:identifier(mission['batch_id'])
                mission['profile']['required_media']=[k for k,v in mission['collection']['media'].items() if v and k in ('start_photo','end_photo','video')]
                mission['profile']['answers'].update(start_alert=['present','absent','unknown'],end_alert=['present','absent','unknown'])
                mission['capture_guidance']=dict(target_duration_seconds=60,preferred_width=1920,preferred_height=1080,preferred_fps=30,landscape_preferred=True,audio_default=False,sensors_blocking=False,preserve_original=True)
                if version==3:
                    from .mission_modes import configure
                    configure(mission,req)
            self.put(db,'mission',mission)
            return mission
    def export_mission(self,key):
        if self.detail('mission',key).get('module_version',1) in (2,3):return self.export_bundle([key],self.detail('mission',key)['title'])
        with self.lock,self.db() as db:
            m=self.get(db,key,'mission');base=self.get(db,m['base_id'],'base')
            if m['status']=='draft':m.update(status='issued',issued_at=now(),package_id=uid())
            files={'missions.json':encode([m]),'map.geojson':encode(base['geojson'])}
            raw=pack(m['project_id'],'missions',MODULE,files,m['package_id'],m['issued_at'])
            self.put(db,'mission',m)
            return raw
    def duplicate_mission(self,key):
        m=self.detail('mission',key)
        req={k:m[k] for k in ('base_id','title','campaign','operator','instructions','checks','tile_cm','contexts','collection','return_contact') if k in m};req['title']=('Cópia - '+m['title'])[:160];req['segment_ids']=[x['id'] for x in m['segments']]
        if m.get('module_version')==3:req.update({k:m[k] for k in ('module_version','capture_mode','traversal_mode')})
        else:require(len(req['segment_ids'])==1,'Esta missão legada reúne vários segmentos. Crie novas missões individuais pela preparação em lote.')
        return self.save_mission(req)
    def _validate_execution(self,e,m,files):
        require(isinstance(e,dict),'Execução inválida.');identifier(e.get('id'));timestamp(e.get('captured_at'))
        from .operator_profile import validate_profile
        validate_profile(e)
        require(m['status']=='issued' and e.get('mission_revision')==m['revision'],'Execução não corresponde à versão emitida da missão.')
        require(e.get('operator_id')==m['operator']['id'],'Agente diferente do destinatário da missão.')
        seg=next((s for s in m['segments'] if s['id']==e.get('segment_id')),None)
        require(seg is not None and e.get('segment_rev')==seg['rev'],'Segmento ou revisão fora da missão.')
        require(e.get('coverage') in ('full','partial','unknown'),'Informe a cobertura da coleta.')
        require(e.get('direction')==m['contexts'][seg['id']]['direction'],'Sentido da captura diverge da missão; registre uma execução da missão correta.')
        answers=e.get('answers',{});require(isinstance(answers,dict) and len(answers)<=50,'Respostas inválidas.')
        for k,v in answers.items():
            text(k,80,True);require(isinstance(v,str) and len(v)<=2000,'Resposta inválida.')
            if k in m['profile']['answers']:require(v in m['profile']['answers'][k], 'Resposta fora das opções: '+k)
        counts(e.get('counts'));validate_measurements(e.get('measurements',{}));text(e.get('note',''),6000)
        media=e.get('media',[]);require(isinstance(media,list) and len(media)<=300,'Mídias inválidas.')
        mediaids=set();paths=set()
        for f in media:
            require(isinstance(f,dict),'Mídia inválida.');identifier(f.get('id'));require(f['id'] not in mediaids,'ID de mídia repetido.');mediaids.add(f['id'])
            kind=f.get('kind');require(kind in ('video','start_photo','end_photo','detail_photo','start_alert_photo','end_alert_photo'),'Tipo de mídia desconhecido.')
            path=f.get('file','');require(isinstance(path,str) and path.startswith('media/') and path in files and path not in paths,'Arquivo de mídia ausente ou repetido.');paths.add(path)
            suffix=Path(path).suffix.lower();require(suffix in (VIDEO_SUFFIXES if kind=='video' else PHOTO_SUFFIXES),'Formato de mídia inválido.');require(len(files[path])>0,'Mídia vazia.')
            if kind!='video':
                require(len(files[path])<=32*1024**2,'Foto excede 32 MB.')
                from PIL import Image
                with Image.open(io.BytesIO(files[path])) as im:
                    require(im.format in {'.jpg':('JPEG',),'.jpeg':('JPEG',),'.png':('PNG',),'.webp':('WEBP',)}[suffix], 'A extensão da foto diverge do conteúdo.')
                    require(im.width*im.height<=36_000_000,'Foto excede 36 megapixels.'); im.verify()
            if f.get('captured_at'):timestamp(f['captured_at'])
            gps=f.get('gps')
            if gps is not None:
                require(isinstance(gps,dict) and number(gps.get('longitude'),-180,180) and number(gps.get('latitude'),-90,90) and (gps.get('accuracy_m') is None or number(gps['accuracy_m'])), 'GPS inválido.')
        occurrences=e.get('occurrences',[]);require(isinstance(occurrences,list) and len(occurrences)<=1000,'Ocorrências inválidas.')
        for o in occurrences:
            require(isinstance(o,dict),'Ocorrência inválida.');text(o.get('description'),2000,True)
            require(o.get('media_id') is None or o['media_id'] in mediaids,'Ocorrência referencia mídia inexistente.')
            if 'photo_ids' in o:
                photos=o['photo_ids'];photoids={f['id'] for f in media if f['kind']!='video'}
                require(isinstance(photos,list) and len(photos)<=30 and all(isinstance(k,str) for k in photos) and len(set(photos))==len(photos) and set(photos)<=photoids,'Fotos relacionadas à ocorrência devem referenciar fotos distintas desta execução.')
            require(o.get('seconds') is None or number(o['seconds']),'Tempo de ocorrência inválido.')
            for k in ('first_block','last_block'):require(o.get(k) is None or type(o[k]) is int and o[k]>=0,'Índice de placa inválido.')
            if o.get('first_block') is not None and o.get('last_block') is not None:require(o['last_block']>=o['first_block'],'Intervalo de placas invertido.')
        sensor=e.get('sensors_file')
        if sensor:
            require(isinstance(sensor,str) and sensor.startswith('sensors/') and sensor in files and len(files[sensor])<=16*1024**2,'Arquivo de sensores ausente ou grande demais.')
            obj=decode(files[sensor]);require(isinstance(obj,dict),'Arquivo de sensores precisa ser objeto JSON.')
            if obj.get('schema_version')==2:validate_telemetry(obj)
            elif m.get('module_version',1)==2:require('schema_version' not in obj,'Versão de sensores não suportada.')
        location=e.get('location_check')
        if location is not None:
            require(isinstance(location,dict) and location.get('status') in ('near','far','uncertain','unavailable') and type(location.get('manual_confirmed')) is bool,'Conferência de localização inválida.')
            for k in ('distance_m','accuracy_m'):require(location.get(k) is None or number(location[k]),'Distância ou precisão GPS inválida.')
        return paths | ({sensor} if sensor else set())
    def _receive_plan(self,db,manifest,files,_projected=False):
        if manifest['module_version']==3 and not _projected:
            from .mission_modes import receive_plan
            return receive_plan(self,db,manifest,files)
        require(manifest['module_id']==MODULE and manifest['kind']=='results','Este módulo recebe resultados de piso tátil.')
        require('results.json' in files and len(files['results.json'])<=16*1024**2,'Resultados ausentes ou grandes demais.')
        obj=decode(files['results.json']);require(isinstance(obj,dict),'Resultados inválidos.')
        executions=obj.get('executions');require(isinstance(executions,list) and 0<len(executions)<=500,'Envie de 1 a 500 execuções por pacote.')
        if manifest['module_version']==2:require(len(executions)==1,'O retorno do módulo 2 contém uma execução de um segmento por ZIP.')
        ids=set();replacements=set();used={'results.json'};items=[]
        # Corrections may arrive before their predecessor, or be the only exported
        # execution. Preserve that reference and validate the whole known lineage.
        lineage={x['id']:(x['project_id'],x['evidence']) for x in self.items(db,'execution')}
        for candidate in executions:
            require(isinstance(candidate,dict),'Execução inválida.');identifier(candidate.get('id'))
            lineage[candidate['id']]=(manifest['project_id'],candidate)
        children={}
        for eid,(project,evidence) in lineage.items():
            parent=evidence.get('supersedes_id')
            if not parent:continue
            identifier(parent);require(parent!=eid,'Execução não pode substituir a si mesma.')
            require(parent not in children or children[parent]==eid,'Execução já substituída; use a execução mais recente.')
            children[parent]=eid
            if parent in lineage:
                previous_project,previous_evidence=lineage[parent]
                require(project==previous_project and evidence.get('mission_id')==previous_evidence.get('mission_id') and evidence.get('segment_id')==previous_evidence.get('segment_id'),'A execução substituída pertence a outro contexto.')
            visited={eid};cursor=parent
            while cursor in lineage:
                require(cursor not in visited,'Ciclo no histórico de substituições.');visited.add(cursor)
                cursor=lineage[cursor][1].get('supersedes_id')
        for e in executions:
            require(isinstance(e,dict),'Execução inválida.');identifier(e.get('id'));require(e['id'] not in ids,'Execução repetida no mesmo pacote.');ids.add(e['id'])
            m=self.get(db,e.get('mission_id'),'mission');require(m['project_id']==manifest['project_id'],'Projeto incompatível com a missão.')
            require(m.get('module_version')!=3 or _projected,'Missão 3 exige retorno 3; downgrade não é permitido.')
            used |= self._validate_execution(e,m,files)
            if manifest['module_version']==2 and e.get('sensors_file'):
                sensors=decode(files[e['sensors_file']]);validate_telemetry(sensors)
                require(sensors.get('execution_id',e['id'])==e['id'],'Sensores vinculados a outra execução.')
                require(sensors.get('media_id') is None or any(f['id']==sensors['media_id'] and f['kind']=='video' for f in e.get('media',[])),'Sensores vinculados a vídeo inexistente.')
            normalized=copy.deepcopy(e)
            normalized.setdefault('answers',{});normalized.setdefault('measurements',{});normalized.setdefault('media',[]);normalized.setdefault('occurrences',[]);normalized.setdefault('note','')
            identity=digest(encode(normalized)+encode({f['file']:digest(files[f['file']]) for f in e.get('media',[])})+ (files[e['sensors_file']] if e.get('sensors_file') else b''))
            oldrow=db.execute('SELECT kind,body FROM objects WHERE id=?',(e['id'],)).fetchone()
            old=decode(oldrow[1]) if oldrow else None
            require(not old or oldrow[0]=='execution' and old.get('evidence_hash')==identity,'Identificador reutilizado com outro conteúdo. Crie uma nova execução com supersedes_id.')
            if e.get('supersedes_id'):
                require(e['supersedes_id']!=e['id'],'Execução não pode substituir a si mesma.')
                require(e['supersedes_id'] not in replacements,'Duas execuções não podem substituir a mesma coleta no mesmo pacote.')
                replacements.add(e['supersedes_id'])
            warnings=[];kinds={x['kind'] for x in e.get('media',[])}
            if e.get('supersedes_id') and e['supersedes_id'] not in lineage:
                warnings.append(HISTORY_WARNING)
            warnings += ['Falta evidência: '+k for k in m['profile']['required_media'] if k not in kinds]
            for end in ('start','end'):
                if m.get('collection',{}).get('media',{}).get(end+'_alert_photo') and e.get('answers',{}).get(end+'_alert')=='present' and end+'_alert_photo' not in kinds:warnings.append('Alerta presente sem foto do '+('início' if end=='start' else 'final')+'.')
            if e['coverage']!='full':warnings.append('Cobertura parcial ou desconhecida; não extrapolar para todo o segmento.')
            media=[]
            for f in normalized['media']:
                sha=digest(files[f['file']]);media.append({**f,'sha256':sha,'size':len(files[f['file']]),'suffix':Path(f['file']).suffix.lower()})
            item=dict(id=e['id'],project_id=m['project_id'],revision=1,received_at=now(),evidence_hash=identity,evidence=normalized,
                      segment_number=next(s['number'] for s in m['segments'] if s['id']==e['segment_id']),mission_title=m['title'],operator=m['operator'],
                      media=media,sensor_hash=digest(files[e['sensors_file']]) if e.get('sensors_file') else None,warnings=warnings,assessment=assess(normalized,m),analyses=[],reviews=[],decision='pending',integration=None)
            if e['id'] in children:item['superseded_by']=children[e['id']]
            if e.get('sensors_file'):
                sensors=decode(files[e['sensors_file']])
                if sensors.get('schema_version')==2:item['telemetry']=telemetry_summary(sensors)
            items.append((item,old))
        require(used==set(files),'Pacote contém arquivos sem vínculo com as execuções.')
        package_hash=digest(encode(manifest))
        package_id='package-'+manifest['package_id'];prev=db.execute('SELECT body FROM objects WHERE id=?',(package_id,)).fetchone()
        require(not prev or decode(prev[0])['manifest_hash']==package_hash,'ID de pacote reutilizado com conteúdo diferente.')
        return items,package_hash
    def receive(self,source,preview=True):
        manifest,files=unpack(source)
        with self.lock,self.db() as db:
            items,package_hash=self._receive_plan(db,manifest,files)
            result=dict(package_id=manifest['package_id'],project_id=manifest['project_id'],new=sum(old is None for item,old in items),duplicates=sum(old is not None for item,old in items),
                        executions=[dict(id=i['id'],segment_number=i['segment_number'],mission_title=i['mission_title'],warnings=i['warnings'],media_count=len(i['media']),duplicate=o is not None) for i,o in items])
            if preview:return result
            for name,raw in files.items():
                if name=='results.json':continue
                sha=digest(raw);dest=self.media/sha
                if dest.exists():require(digest(dest.read_bytes())==sha,'Arquivo local corrompido.')
                else:
                    temp=self.media/(uid()+'.part');temp.write_bytes(raw);temp.replace(dest)
            for item,old in items:
                capture=item.pop('_capture_record',None)
                if capture and not db.execute('SELECT 1 FROM objects WHERE id=?',(capture['id'],)).fetchone():self.put(db,'capture',capture)
                if old is None:
                    self.put(db,'execution',item)
                    if item['evidence'].get('supersedes_id'):
                        row=db.execute("SELECT body FROM objects WHERE id=? AND kind='execution'",(item['evidence']['supersedes_id'],)).fetchone()
                        if row:
                            previous=decode(row[0]);previous['superseded_by']=item['id'];previous['revision']+=1;self.put(db,'execution',previous)
            # A predecessor received later completes the history without replacing
            # immutable evidence or reopening a coordinator's decision.
            known={x['id']:x for x in self.items(db,'execution')}
            for child in known.values():
                parent=child['evidence'].get('supersedes_id')
                if parent in known and HISTORY_WARNING in child['warnings']:
                    child['warnings'].remove(HISTORY_WARNING);child['revision']+=1;self.put(db,'execution',child)
            if manifest['module_version']==3:
                from .mission_modes import reconcile_captures
                reconcile_captures(self,db)
            self.put(db,'package',dict(id='package-'+manifest['package_id'],project_id=manifest['project_id'],manifest_hash=package_hash,manifest=manifest,received_at=now()))
            return result
    def media_file(self,execution_id,media_id):
        e=self.detail('execution',execution_id);m=next((x for x in e['media'] if x['id']==media_id),None)
        require(m is not None,'Mídia fora da execução.')
        return self.media/m['sha256'],m
    def attach_analysis(self,key,media_id,result,review_revision=0):
        with self.lock,self.db() as db:
            e=self.get(db,key,'execution');m=next((x for x in e['media'] if x['id']==media_id and x['kind']=='video'),None)
            require(m is not None and result['video']['sha256']==m['sha256'],'Análise não corresponde ao vídeo coletado.')
            if e.get('module_version')==3:
                interval=next((x for x in e['evidence']['video_intervals'] if x['media_id']==media_id),None)
                require(interval is not None and result.get('settings',{}).get('interval_ms')==[interval['start_ms'],interval['end_ms']],'Análise não corresponde ao intervalo desta etapa.')
            require(e['decision']=='pending' and not e['integration'] and not e.get('superseded_by'),'Reabra uma revisão vigente antes de trocar a análise.')
            record=dict(media_id=media_id,run_id=result['run_id'],review_revision=review_revision,counts=counts(result['counts'],False),algorithm=result['algorithm'],settings=copy.deepcopy(result.get('settings',{})),attached_at=now())
            e['analyses']=[x for x in e['analyses'] if x['media_id']!=media_id]+[record];e['revision']+=1
            self.put(db,'execution',e);return e
    def review(self,key,req):
        with self.lock,self.db() as db:
            e=self.get(db,key,'execution')
            if req.get('revision')!=e['revision']:raise RuntimeError('A execução mudou; recarregue antes de decidir.')
            require(not e['integration'],'Execução já integrada. Uma correção precisa de nova execução.')
            require(not e.get('superseded_by'),'Execução substituída; revise a coleta mais recente.')
            decision=req.get('decision');require(decision in ('approved','rejected','recollect','pending'),'Decisão inválida.')
            coordinator=text(req.get('coordinator'),100,True);note=text(req.get('note'),6000,True)
            verified=counts(req.get('counts'));changes=req.get('changes',{});require(isinstance(changes,dict) and set(changes)<= {'piso_tatil','estado','tactile_block_count'},'Atributo não permitido na proposta.')
            if decision!='approved':require(not changes,'Somente resultados aprovados podem propor alterações.')
            if 'piso_tatil' in changes:require(type(changes['piso_tatil']) is bool,'Presença de piso inválida.')
            if 'estado' in changes:require(changes['estado'] in ('Bom','Regular','Ruim','Intransitável'),'Estado inválido.')
            if 'tactile_block_count' in changes:
                require(verified is not None and type(changes['tactile_block_count']) is int and changes['tactile_block_count']==sum(verified.values()),'A quantidade total deve ser a soma das contagens conferidas.')
                require(e['evidence']['coverage']=='full','Não aplicar uma contagem parcial como total do segmento.')
            if changes.get('piso_tatil') is False:require(e['evidence']['coverage']=='full','Não declarar ausência em todo o segmento com cobertura parcial.')
            overrides=req.get('assessment',[]);require(isinstance(overrides,list) and len(overrides)<=50,'Parecer inválido.')
            keys=set()
            for row in overrides:
                require(isinstance(row,dict) and row.get('id') in {x['id'] for x in e['assessment']} and row['id'] not in keys,'Teste desconhecido ou repetido.')
                keys.add(row['id']);require(row.get('status') in ('pass','fail','inconclusive','not_applicable'),'Conclusão inválida.');text(row.get('explanation'),3000,True)
            r=dict(id=uid(),decision=decision,coordinator=coordinator,note=note,counts=verified,changes=changes,assessment=overrides,created_at=now(),evidence_hash=e['evidence_hash'],analysis_snapshot=copy.deepcopy(e['analyses']))
            e['reviews'].append(r);e['decision']=decision;e['revision']+=1;self.put(db,'execution',e);return e
    def approved_payload(self,key):
        e=self.detail('execution',key);require(e['decision']=='approved' and e['reviews'],'Aprovação do coordenador necessária.')
        require(not e.get('superseded_by'),'Execução substituída; revise a coleta mais recente.')
        m=self.detail('mission',e['evidence']['mission_id'])
        return e,m,e['reviews'][-1]
    def review_package(self,key):
        e,m,r=self.approved_payload(key)
        from .operator_profile import collector_summary
        report=dict(execution=e,mission=m,review=r)
        if 'operator_profile' in e['evidence']:report['collector']=collector_summary(e['evidence'])
        files={'review.json':encode(report)}
        for f in e['media']:files[f['file']]= (self.media/f['sha256']).read_bytes()
        if e.get('sensor_hash'):files[e['evidence']['sensors_file']]=(self.media/e['sensor_hash']).read_bytes()
        return pack(e['project_id'],'review',MODULE,files,'review-'+r['id'],r['created_at'],module_version=m.get('module_version',1))
    def record_integration(self,key,review_id,receipt):
        with self.lock,self.db() as db:
            e=self.get(db,key,'execution');require(e['reviews'][-1]['id']==review_id,'Revisão mudou durante a integração.')
            if e['integration'] and e['integration']['operation_id']==receipt['operation_id']:return e
            e['integration']=receipt;e['revision']+=1;self.put(db,'execution',e);return e
