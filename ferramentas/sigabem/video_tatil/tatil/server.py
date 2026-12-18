"""Loopback-only web UI. Uploads, media and all calculations stay on this PC."""
import argparse,hashlib,json,mimetypes,os,re,secrets,threading,time,urllib.parse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .pipeline import analyze,ALGORITHM
from .reports import read_review,save_review,effective,export_files,render_pdf
from .calibration import store_reference,update_reference,read_reference,reference_image,build_calibration,REF_RE,MAX_PHOTO_BYTES
from .missions import MissionStore
from .map_bridge import MapBridge
from .mission_repository import MissionRepository
from .field_inbox import FieldInbox
from .walking import WalkingStore
from .surrounding_floor import FloorStore
from mission_exchange import MAX_PACKAGE, uid, decode

APP=Path(__file__).resolve().parents[1];PROJECT=APP.parent
RUN_RE=re.compile(r'^[0-9a-f]{16}-[0-9a-f]{8}$')


class AppState:
    def __init__(self,root,inbox_directory=None):
        self.root=Path(root).resolve();self.runs=self.root/'runs';self.uploads=self.root/'uploads'
        self.runs.mkdir(parents=True,exist_ok=True);self.uploads.mkdir(exist_ok=True);self.references=self.root/'references';self.references.mkdir(exist_ok=True)
        self.token=secrets.token_urlsafe(32);self.pool=ThreadPoolExecutor(max_workers=1);self.lock=threading.RLock();self.job=None;self.cancel=threading.Event()
        self.missions=MissionStore(self.root/'missions');self.map_bridge=MapBridge()
        self.walking=WalkingStore(self.root/'walking')
        from .walking_planner import WalkingPlanner
        self.walking_planner=WalkingPlanner(self.walking,self.missions,self.map_bridge)
        self.floor=FloorStore(self.root/'surrounding-floor')
        from .pavement_classifier import PavementClassifier
        self.pavement=PavementClassifier(self.root/'models/clip-vit-base-patch32');self.pavement_job=None
        self.staging=self.root/'mission-staging';self.staging.mkdir(exist_ok=True)
        self.repository=MissionRepository(self.root,self.missions,self.staging)
        self.inbox=FieldInbox(inbox_directory if inbox_directory is not None else PROJECT/'medidas-campo',self.missions,self.staging,self.uploads)
        from .workflow import Workflow
        self.workflow=Workflow(self,PROJECT)
        from .filming import FilmingStore
        self.filming=FilmingStore(self.root/'filming',self.uploads)
    def load(self,key):
        if not RUN_RE.fullmatch(key):raise ValueError('Análise inválida.')
        directory=self.runs/key;file=directory/'result.json'
        if not file.is_file():raise FileNotFoundError('Análise não encontrada.')
        result=json.loads(file.read_text(encoding='utf-8'))
        correction=directory/'scope-correction.json'
        if correction.exists():
            result['scope_correction']=json.loads(correction.read_text(encoding='utf-8'));result['settings']=dict(result['settings'],segment='',mission_title=result['scope_correction']['mission_title'])
        return result,directory
    def start(self,data):
        if self.pavement_job and self.pavement_job['status']=='running':raise RuntimeError('Aguarde a identificação do pavimento em andamento.')
        binding=data.get('_mission_binding')
        upload=data.get('upload','')
        if not re.fullmatch(r'[0-9a-f]{64}\.(mov|mp4|m4v|avi|webm|mkv)',upload):raise ValueError('Envie um vídeo primeiro.')
        path=self.uploads/upload
        if not path.is_file():raise FileNotFoundError('Vídeo não encontrado.')
        value=data.get('tile_cm')
        try:
            size=float(value) if type(value) in (str,int,float) else 0
        except ValueError:
            size=0
        if not 5<=size<=100:
            raise ValueError('Informe a dimensão real da placa, entre 5 e 100 cm.')
        segment=data.get('segment','');fps=float(data.get('fps',2))
        if not isinstance(segment,str) or len(segment)>80 or not 5<=size<=100 or fps not in (2.,4.):raise ValueError('Parâmetros inválidos.')
        with self.lock:calibration=build_calibration(data.get('calibration'),self.references)
        with self.lock:
            if self.job and self.job['status']=='running':raise RuntimeError('Já há um vídeo em processamento.')
            self.cancel=threading.Event();job={'id':secrets.token_hex(8),'status':'running','progress':0.,'stage':'Iniciando','started':time.time()};self.job=job
        def progress(stage,value):
            with self.lock:job.update(stage=stage,progress=value)
        def work():
            try:
                result,directory=analyze(path,self.runs,segment,size,fps,progress,self.cancel,calibration=calibration,interval_ms=data.get('interval_ms'),expected_duration_ms=data.get('expected_duration_ms'))
                if data.get('_filming_binding') and data['_filming_binding'].get('segment_id') is None:
                    result['settings'].update(mission_title=segment,segment='')
                original=self.uploads/(upload+'.json')
                if original.exists():
                    result['video']['source_name']=json.loads(original.read_text(encoding='utf-8'))['name']
                    from .video import atomic_json
                    atomic_json(directory/'result.json',result)
                export_files(result,directory)
                if binding:self.missions.attach_analysis(binding['execution_id'],binding['media_id'],result)
                if data.get('_filming_binding'):self.filming.attach(data['_filming_binding']['execution_id'],data['_filming_binding'],result)
                with self.lock:job.update(status='done',run_id=result['run_id'],cache_hit=result['cache_hit'],elapsed=round(time.time()-job['started'],2),progress=1.)
                from .occurrence_detector import queue_scan
                source=self.floor.prepare(path)
                queue_scan(self,source['id'])
            except InterruptedError:
                with self.lock:job.update(status='cancelled',stage='Cancelado')
            except Exception as exc:
                from .video import atomic_json
                failures=self.root/'analysis-failures';failures.mkdir(exist_ok=True)
                atomic_json(failures/(upload.split('.')[0]+'.json'),dict(video_sha256=upload.split('.')[0],error=str(exc),job_id=job['id'],started=job['started'],scope='video_analysis'))
                with self.lock:job.update(status='error',error=str(exc),stage='Não concluído')
        self.pool.submit(work);return job.copy()
    def start_pavement(self,key):
        self.floor.detail(key)
        with self.lock:
            if (self.job and self.job['status']=='running') or (self.pavement_job and self.pavement_job['status']=='running'):raise RuntimeError('Há processamento local em andamento. Aguarde terminar.')
            job=dict(video_id=key,status='running',stage='Iniciando modelo local',progress=0);self.pavement_job=job
        def progress(stage,value):
            with self.lock:job.update(stage=stage,progress=value)
        def work():
            try:
                result=self.pavement.analyze(self.floor,key,progress=progress)
                with self.lock:job.update(status='done',progress=1,prediction_id=result['id'])
            except Exception as exc:
                with self.lock:job.update(status='error',error=str(exc))
        self.pool.submit(work);return job.copy()
    def start_execution_video(self,key,media_id,tile_cm):
        with self.missions.lock:
            e=self.missions.detail('execution',key)
            if e['decision']!='pending':raise ValueError('Reabra a revisão antes de processar o vídeo.')
            if e.get('superseded_by'):raise ValueError('Execução substituída; processe a coleta mais recente.')
            path,m=self.missions.media_file(key,media_id)
            if m['kind']!='video':raise ValueError('Selecione um vídeo da execução.')
            if tile_cm is None:raise ValueError('Confirme a dimensão da placa antes de processar.')
            upload=m['sha256']+m['suffix'];dest=self.uploads/upload
            if not dest.exists():
                import shutil
                try:os.link(path,dest)
                except OSError:shutil.copyfile(path,dest)
            from .video import atomic_json
            atomic_json(self.uploads/(upload+'.json'),{'name':m['file'].split('/')[-1],'bytes':m['size']})
            data=dict(upload=upload,segment=e['segment_number'],tile_cm=tile_cm,fps=2,_mission_binding=dict(execution_id=key,media_id=media_id))
            if e.get('module_version')==3:
                interval=next((v for v in e['evidence']['video_intervals'] if v['media_id']==media_id),None)
                if interval is None:raise ValueError('Vídeo sem intervalo aceito nesta etapa.')
                data.update(interval_ms=[interval['start_ms'],interval['end_ms']],expected_duration_ms=e['evidence']['recording']['duration_ms'])
            return self.start(data)


class Handler(BaseHTTPRequestHandler):
    server_version='ContadorTatil/0.1'
    def log_message(self,*args):pass
    @property
    def state(self):return self.server.state
    def json(self,status,data):
        body=json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def guard(self,mutate=False):
        port=self.server.server_address[1]
        if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'):raise PermissionError('Host não autorizado.')
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}'):raise PermissionError('Origem não autorizada.')
        if mutate and not secrets.compare_digest(self.headers.get('X-Local-Token',''),self.state.token):raise PermissionError('Sessão local inválida. Recarregue a página.')
    def send_file(self,path,download=False,mime=None):
        path=Path(path)
        if not path.is_file():raise FileNotFoundError('Arquivo não encontrado.')
        size=path.stat().st_size;start=0;end=size-1;status=200
        interval=self.headers.get('Range')
        if interval:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',interval)
            if match and (match[1] or match[2]):
                if not match[1]:start=max(0,size-int(match[2]))
                else:
                    start=int(match[1]);end=min(end,int(match[2])) if match[2] else end
            if not match or not (match[1] or match[2]) or start>end or start>=size:
                self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.send_header('Content-Length','0');self.end_headers();return
            status=206
        self.send_response(status);self.send_header('Content-Length',str(end-start+1));self.send_header('Accept-Ranges','bytes')
        if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Content-Type',mime or mimetypes.guess_type(path.name)[0] or 'application/octet-stream');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-cache')
        if download:self.send_header('Content-Disposition','attachment; filename="'+path.name+'"')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob: data:; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'");self.end_headers()
        with path.open('rb') as f:
            f.seek(start);remaining=end-start+1
            while remaining:
                chunk=f.read(min(1024*1024,remaining))
                if not chunk:break
                self.wfile.write(chunk);remaining-=len(chunk)
    def do_GET(self):
        try:
            self.guard();path=urllib.parse.urlsplit(self.path).path
            if path=='/api/library':return self.json(200,self.state.workflow.library())
            if path=='/api/pavement/status':return self.json(200,self.state.pavement_job)
            match=re.fullmatch(r'/floor-crop/([a-f0-9]{64})/([a-f0-9]{24}-[0-9]{2}-[0-9]+\.jpg)',path)
            if match:return self.send_file(self.state.floor.folder(match[1])/'suggestions'/match[2],mime='image/jpeg')
            if path=='/pavement.js':return self.send_file(APP/'web'/'pavement.js')
            match=re.fullmatch(r'/api/route-missions/([a-zA-Z0-9-]+)',path)
            if match:
                from .route_analysis import build_report
                return self.json(200,build_report(self.state,match[1]))
            if path=='/standards/nbr16537.pdf':return self.send_file(PROJECT/'fontes_consultadas'/'abnt_nbr_16537_2024.pdf')
            if path in ('/route','/route.js','/route.css','/route-missions.js','/route-review.js','/route-assist.js','/review-studio.js','/review-studio.css','/conformity-ui.js'):
                return self.send_file(APP/'web'/('route.html' if path=='/route' else path[1:]))
            if path=='/api/filming':return self.json(200,self.state.filming.summary())
            if path in ('/filming','/filming.js'):return self.send_file(APP/'web'/('filming.html' if path=='/filming' else 'filming.js'))
            match=re.fullmatch(r'/filming-media/([a-zA-Z0-9-]+)/([0-9]+)',path)
            if match:
                e,_=self.state.filming.detail(match[1]);index=int(match[2])
                if index>=len(e['media']):raise ValueError('Vídeo não encontrado.')
                return self.send_file(self.state.uploads/e['media'][index]['upload'])
            if path.startswith('/library-file/'):return self.send_file(self.state.workflow.report_file(urllib.parse.unquote(path[len('/library-file/'):])) )
            if path in ('/workflow','/workflow.js','/workflow.css','/workflow-nav.js','/workflow-nav.css','/segment-record.js'):return self.send_file(APP/'web'/('workflow.html' if path=='/workflow' else path[1:]))
            match=re.fullmatch(r'/api/floor/([a-f0-9]{64})',path)
            if match:return self.json(200,self.state.floor.detail(match[1]))
            match=re.fullmatch(r'/floor-frame/([a-f0-9]{64})',path)
            if match:return self.send_file(self.state.floor.frame(match[1],float(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('seconds',['0'])[0])),mime='image/jpeg')
            if path in ('/floor','/floor.js','/floor.css'):return self.send_file(APP/'web'/('floor.html' if path=='/floor' else path[1:]))
            if path=='/api/walking/planning/bases':return self.json(200,dict(bases=self.state.walking_planner.bases()))
            if path=='/api/walking/planning/missions':return self.json(200,dict(missions=self.state.walking_planner.missions()))
            if path.startswith('/api/walking/planning/base/'):
                return self.json(200,self.state.walking_planner.base(urllib.parse.unquote(path[len('/api/walking/planning/base/'):])) )
            if path=='/walking-planner.js':return self.send_file(APP/'web'/'walking-planner.js')
            if path=='/api/walking':return self.json(200,self.state.walking.summary())
            if path=='/api/walking/inbox':
                import zipfile
                rows=[]
                for p in sorted(self.state.inbox.directory.glob('*.zip')):
                    try:
                        if p.stat().st_size>MAX_PACKAGE:continue
                        with zipfile.ZipFile(p) as z:
                            if z.getinfo('manifest.json').file_size>1024**2:continue
                            m=decode(z.read('manifest.json'))
                        if m.get('module_id')=='walking' and m.get('kind')=='results':rows.append(dict(name=p.name,revision=self.state.inbox.revision(p),bytes=p.stat().st_size))
                    except (ValueError,OSError,KeyError,zipfile.BadZipFile):continue
                return self.json(200,dict(directory=str(self.state.inbox.directory),files=rows))
            match=re.fullmatch(r'/api/walking/execution/([A-Za-z0-9_.:-]+)',path)
            if match:return self.json(200,self.state.walking.detail(match[1]))
            match=re.fullmatch(r'/walking-media/([A-Za-z0-9_.:-]+)/([A-Za-z0-9_.:-]+)',path)
            if match:
                f,m=self.state.walking.media_file(*match.groups());return self.send_file(f,mime=m['mime'])
            if path=='/api/missions':return self.json(200,self.state.missions.summary())
            if path=='/api/field-inbox':return self.json(200,self.state.inbox.scan())
            match=re.fullmatch(r'/mission-guide/([A-Za-z0-9_.:-]+)/(overview|detail)',path)
            if match:return self.send_file(self.state.missions.guide(match[1],match[2],int(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('step',['0'])[0])),mime='image/png')
            match=re.fullmatch(r'/api/missions/(base|mission|execution)/([A-Za-z0-9_.:-]+)',path)
            if match:return self.json(200,self.state.missions.detail(match[1],match[2]))
            match=re.fullmatch(r'/mission-media/([A-Za-z0-9_.:-]+)/([A-Za-z0-9_.:-]+)',path)
            if match:
                f,m=self.state.missions.media_file(*match.groups());return self.send_file(f,mime=mimetypes.guess_type(m['file'])[0] or 'application/octet-stream')
            if path=='/api/status':
                return self.json(200,{'app':'contador-tatil','token':self.state.token,'job':self.state.job,'data_directory':str(self.state.root),'inbox_directory':str(self.state.inbox.directory)})
            if path=='/api/references':
                with self.state.lock:
                    items=[read_reference(self.state.references,p.stem) for p in self.state.references.glob('*.json') if REF_RE.fullmatch(p.stem)]
                return self.json(200,sorted(items,key=lambda x:(x['kind'],x['label'].casefold())))
            match=re.fullmatch(r'/references/([0-9a-f]{64})\.png',path)
            if match:return self.send_file(reference_image(self.state.references,match[1]))
            if path=='/api/runs':
                runs=[];seen=set()
                for file in sorted(self.state.runs.glob('*/result.json'),key=lambda x:x.stat().st_mtime,reverse=True)[:100]:
                    try:
                        r,_=self.state.load(file.parent.name)
                        if r.get('algorithm')!=ALGORITHM:continue
                        s=r['settings'];identity=(r['video']['sha256'],s['segment'],float(s['sample_fps']),float(s['tile_cm']),json.dumps(s.get('calibration',{}),sort_keys=True))
                        if identity in seen:continue
                        seen.add(identity)
                        v=effective(r,read_review(file.parent));runs.append({k:v[k] for k in ['run_id','counts','settings','processing_seconds','video','reviewed_blocks']})
                    except (ValueError,KeyError):continue
                return self.json(200,runs)
            match=re.fullmatch(r'/api/runs/([^/]+)(/review)?',path)
            if match:
                r,d=self.state.load(match[1]);return self.json(200,{'result':effective(r,read_review(d)),'review':read_review(d)})
            match=re.fullmatch(r'/files/([^/]+)/(.+)',path)
            if match:
                r,d=self.state.load(match[1]);name=urllib.parse.unquote(match[2]);f=(d/name).resolve()
                if not f.is_relative_to(d.resolve()) or not (name.startswith(('previews/','frames/')) or name in ['contagem.csv','export.json','relatorio.pdf']):raise PermissionError('Arquivo não autorizado.')
                if name=='relatorio.pdf':
                    with self.state.lock:render_pdf(r,d)
                elif name in ['contagem.csv','export.json']:export_files(r,d)
                return self.send_file(f,download=name in ['contagem.csv','export.json'])
            if path=='/' and not urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('run'):return self.send_file(APP/'web'/'workflow.html')
            if path in ('/walking','/walking.js','/walking.css','/operator-profile.js'):return self.send_file(APP/'web'/('walking.html' if path=='/walking' else path[1:]))
            if path in ['/missions','/missions.js','/missions.css','/mission-extras.js','/mission-modes.js','/segment-selector.js','/field-observations.js','/field-inbox.js','/field-inbox.css']:return self.send_file(APP/'web'/('missions.html' if path=='/missions' else path[1:]))
            if path in ['/','/analysis','/app.js','/calibration.js','/style.css','/calibration.css']:return self.send_file(APP/'web'/('index.html' if path in ('/','/analysis') else path[1:]))
            self.json(404,{'error':'Não encontrado.'})
        except Exception as exc:self.error_response(exc)
    def body(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=1_000_000:raise ValueError('Requisição inválida ou muito grande.')
        return decode(self.rfile.read(length))
    def do_POST(self):
        try:
            self.guard(True);url=urllib.parse.urlsplit(self.path);path=url.path
            match=re.fullmatch(r'/api/floor/([a-f0-9]{64})/automatic',path)
            if match:self.body();return self.json(202,self.state.start_pavement(match[1]))
            if path=='/api/route-motion':
                from .visual_motion import measure
                return self.json(200,measure(self.state,self.body()))
            if path=='/api/junction-learning/update':
                self.body()
                from .junction_learning import queue_training
                return self.json(202,queue_training(self.state))
            if path=='/api/route-occurrences':
                from .occurrence_detector import start_scan
                return self.json(202,start_scan(self.state,self.body()))
            if path=='/api/route-frame':
                from .route_analysis import route_frame
                return self.json(200,route_frame(self.state,self.body()))
            match=re.fullmatch(r'/api/route-missions/([a-zA-Z0-9-]+)/(route|geometry-review)',path)
            if match:
                key,action=match.groups();req=self.body()
                if action=='geometry-review':
                    from .route_analysis import save_geometry_review
                    return self.json(200,save_geometry_review(self.state,key,req))
                m=next(m for m in self.state.filming.summary()['missions'] if m['id']==key)
                return self.json(200,self.state.filming.update_route(key,req,self.state.missions.detail('base',m['base_id'])))
            if path=='/api/filming/mission':
                req=self.body();req['base']=self.state.missions.detail('base',req.get('base_id'));return self.json(200,self.state.filming.save_mission(req))
            match=re.fullmatch(r'/api/filming/([a-zA-Z0-9-]+)/(receive|analyze|review|analyze-route)',path)
            if match:
                key,action=match.groups();req=self.body()
                if action=='receive':return self.json(200,self.state.filming.receive(key,req))
                if action=='review':return self.json(200,self.state.filming.review(key,req))
                if action=='analyze-route':
                    e,m=self.state.filming.detail(key);media=next((v for v in e['media'] if v['upload']==req.get('upload')),None)
                    if media is None:raise ValueError('Vídeo não pertence à execução.')
                    binding=dict(execution_id=key,segment_id=None,segment_revision=None,base_id=m['base_id'],upload=media['upload'],interval_ms=[0,int(media['metadata']['duration_seconds']*1000)],tile_cm=req.get('tile_cm'))
                    return self.json(202,self.state.start(dict(upload=media['upload'],segment=m['title'],tile_cm=req.get('tile_cm'),fps=2,interval_ms=binding['interval_ms'],_filming_binding=binding)))
                e,m=self.state.filming.detail(key);base=self.state.missions.detail('base',m['base_id']);s=next((s for s in base['segments'] if s['id']==req.get('segment_id')),None)
                if s is None:raise ValueError('Selecione um segmento desta base.')
                media=next((v for v in e['media'] if v['upload']==req.get('upload')),None)
                if media is None:raise ValueError('Vídeo não pertence à execução.')
                from .video import validate_window
                validate_window(media['metadata'],req.get('interval_ms'))
                if req.get('interval_ms') is None:raise ValueError('Delimite o segmento no vídeo.')
                binding=dict(execution_id=key,segment_id=s['id'],segment_revision=s['rev'],base_id=base['id'],upload=media['upload'],interval_ms=req['interval_ms'],tile_cm=req.get('tile_cm'))
                return self.json(202,self.state.start(dict(upload=media['upload'],segment=s['number'],tile_cm=req.get('tile_cm'),fps=2,interval_ms=req['interval_ms'],_filming_binding=binding)))
            if path=='/api/network/propose':
                with self.state.lock:return self.json(200,self.state.workflow.propose(self.body()))
            if path=='/api/network/suggestions':
                from .network_adjustment import Network
                req=self.body();network=Network(self.state.missions.detail('base',req.get('base_id')))
                return self.json(200,dict(circuits=network.suggest(),unlinked=network.unlinked,node_conflicts=network.conflicts))
            if path=='/api/network/traverse':
                from .network_adjustment import observed_traverse
                req=self.body();return self.json(200,observed_traverse(req.get('legs'),req.get('closed',False)))
            match=re.fullmatch(r'/api/segment-record/([A-Za-z0-9_.:-]+)/(draft|validate|preview|integrate|archive)',path)
            if match:
                from . import segment_record
                key,action=match.groups();req=self.body()
                if action=='draft':return self.json(200,segment_record.draft(self.state.missions,key))
                if action=='validate':segment_record.validate(req.get('record',{}));return self.json(200,{'valid':True})
                if action=='archive':
                    record=req.get('record',{});segment_record.validate(record)
                    execution=self.state.missions.detail('execution',key)
                    if record.get('execution_id')!=key or record['segment_id']!=execution['evidence']['segment_id']:raise ValueError('Ficha não corresponde à execução.')
                    from .network_adjustment import fingerprint
                    ident=fingerprint(record);folder=self.state.root/'segment-records';folder.mkdir(exist_ok=True);file=folder/(ident+'.json')
                    with self.state.lock:
                        if not file.exists():
                            with file.open('x',encoding='utf-8') as out:json.dump(record,out,ensure_ascii=False,indent=2,allow_nan=False)
                    return self.json(200,{'id':ident,'record':record})
                if action=='preview':
                    result=segment_record.plan(self.state.map_bridge,self.state.missions,key,req.get('record',{}));result.pop('operation',None);return self.json(200,result)
                return self.json(200,segment_record.integrate(self.state.map_bridge,self.state.missions,key,req))
            if path=='/api/floor/prepare':
                req=self.body();upload=req.get('upload','')
                if not re.fullmatch(r'[a-f0-9]{64}\.(mov|mp4|m4v|avi|webm|mkv)',upload):raise ValueError('Envie um vídeo.')
                return self.json(200,self.state.floor.prepare(self.state.uploads/upload))
            match=re.fullmatch(r'/api/floor/([a-f0-9]{64})/overall-review',path)
            if match:return self.json(200,self.state.floor.save_overall(match[1],self.body()))
            match=re.fullmatch(r'/api/floor/([a-f0-9]{64})/review',path)
            if match:return self.json(200,self.state.floor.save(match[1],self.body()))
            if path.startswith('/api/walking/'):
                return self.walking_post(path)
            if path in ('/api/field-inbox/preview','/api/field-inbox/video'):
                req=self.body();method=self.state.inbox.stage if path.endswith('/preview') else self.state.inbox.video
                return self.json(200,method(req.get('name'),req.get('revision')))
            if path.startswith('/api/missions/'):
                return self.mission_post(path)
            if path=='/api/references':
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=MAX_PHOTO_BYTES:raise ValueError('A foto deve ter até 16 MB.')
                query=urllib.parse.parse_qs(url.query);raw=self.rfile.read(length)
                if len(raw)!=length:raise ValueError('Envio da foto interrompido.')
                with self.state.lock:item=store_reference(self.state.references,raw,query.get('name',['Referência'])[0],query.get('kind',[''])[0])
                return self.json(200,item)
            match=re.fullmatch(r'/api/references/([0-9a-f]{64})',path)
            if match:
                payload=self.body()
                with self.state.lock:item=update_reference(self.state.references,match[1],payload)
                return self.json(200,item)
            if path=='/api/upload':
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=4*1024**3:raise ValueError('Envie um arquivo de até 4 GB.')
                name=urllib.parse.parse_qs(url.query).get('name',['video.mp4'])[0];name=Path(name.replace('\\','/')).name[:180];suffix=Path(name).suffix.lower()
                if suffix not in ['.mov','.mp4','.m4v','.avi','.webm','.mkv']:raise ValueError('Extensão de vídeo não suportada.')
                temp=self.state.uploads/(secrets.token_hex(12)+'.part');digest=hashlib.sha256();remaining=length
                try:
                    with temp.open('wb') as f:
                        while remaining:
                            block=self.rfile.read(min(1024*1024,remaining))
                            if not block:raise ValueError('Envio interrompido.')
                            f.write(block);digest.update(block);remaining-=len(block)
                    upload=digest.hexdigest()+suffix;dest=self.state.uploads/upload
                    if dest.exists():temp.unlink()
                    else:temp.replace(dest)
                    from .video import atomic_json
                    atomic_json(self.state.uploads/(upload+'.json'),{'name':name,'bytes':length})
                    return self.json(200,{'upload':upload,'name':name})
                finally:
                    if temp.exists():temp.unlink()
            if path=='/api/jobs':
                payload=self.body();payload.pop('_mission_binding',None)
                return self.json(202,self.state.start(payload))
            if path=='/api/cancel':self.state.cancel.set();return self.json(200,{'ok':True})
            if path=='/api/shutdown':
                self.state.cancel.set();self.json(200,{'ok':True});threading.Thread(target=self.server.shutdown,daemon=True).start();return
            match=re.fullmatch(r'/api/runs/([^/]+)/review',path)
            if match:
                r,d=self.state.load(match[1])
                with self.state.lock:review=save_review(d,r,self.body());export_files(r,d,review)
                return self.json(200,{'result':effective(r,review),'review':review})
            self.json(404,{'error':'Não encontrado.'})
        except Exception as exc:self.error_response(exc)
    def zip_response(self,raw,name):
        self.send_response(200);self.send_header('Content-Type','application/zip');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('Content-Disposition','attachment; filename="'+name+'"');self.end_headers();self.wfile.write(raw)
    def walking_post(self,path):
        store=self.state.walking
        if path=='/api/walking/planning/map/local':
            return self.json(200,self.state.walking_planner.import_base(self.state.map_bridge.export()))
        if path=='/api/walking/planning/map/upload':
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=32*1024**2:raise ValueError('Envie GeoJSON de até 32 MB.')
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError('Envio interrompido.')
            return self.json(200,self.state.walking_planner.import_base(raw))
        if path=='/api/walking/planning/preview':return self.json(200,self.state.walking_planner.preview(self.body()))
        if path=='/api/walking/planning/create':return self.json(200,self.state.walking_planner.create(self.body()))
        if path=='/api/walking/planning/export':return self.zip_response(self.state.walking_planner.export(self.body()),'missoes-caminhada.zip')
        if path=='/api/walking/upload':
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=MAX_PACKAGE:raise ValueError('Envie ZIP de até 200 MB.')
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError('Envio interrompido.')
            preview=store.receive(raw,True);key=uid();(self.state.staging/(key+'.zip')).write_bytes(raw)
            return self.json(200,{**preview,'upload_id':key})
        req=self.body()
        if path=='/api/walking/local-preview':
            p=self.state.inbox.path(req.get('name'))
            if self.state.inbox.revision(p)!=req.get('revision'):raise ValueError('Arquivo mudou; atualize a pasta.')
            preview=store.receive(p,True);key=uid();(self.state.staging/(key+'.zip')).write_bytes(p.read_bytes())
            return self.json(200,{**preview,'upload_id':key})
        if path=='/api/walking/receive':
            import uuid
            key=str(uuid.UUID(req.get('upload_id','')));p=self.state.staging/(key+'.zip');result=store.receive(p,False);p.unlink(missing_ok=True);return self.json(200,result)
        match=re.fullmatch(r'/api/walking/execution/([A-Za-z0-9_.:-]+)/review',path)
        if match:return self.json(200,store.review(match[1],req.get('status'),req.get('notes','')))
        return self.json(404,dict(error='Operação de caminhada não encontrada.'))
    def mission_post(self,path):
        store=self.state.missions
        if path=='/api/missions/map/local':
            base=store.import_map(self.state.map_bridge.export());return self.json(200,{'id':base['id'],'segments':len(base['segments'])})
        if path=='/api/missions/map/upload':
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=32*1024**2:raise ValueError('Envie GeoJSON de até 32 MB.')
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError('Envio interrompido.')
            base=store.import_map(raw);return self.json(200,{'id':base['id'],'segments':len(base['segments'])})
        if path in ('/api/missions/returns/upload','/api/missions/bundles/upload'):
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=MAX_PACKAGE:raise ValueError('Envie um ZIP de até 200 MB.')
            upload_id=uid();dest=self.state.staging/(upload_id+'.zip')
            try:
                remaining=length
                with dest.open('wb') as f:
                    while remaining:
                        block=self.rfile.read(min(1024*1024,remaining))
                        if not block:raise ValueError('Envio interrompido.')
                        f.write(block);remaining-=len(block)
                preview=(store.import_bundle if '/bundles/' in path else store.receive)(dest,preview=True)
            except Exception:
                dest.unlink(missing_ok=True);raise
            return self.json(200,{**preview,'upload_id':upload_id})
        req=self.body()
        if path.startswith('/api/missions/repository/'):
            repo=self.state.repository;action=path.rsplit('/',1)[-1]
            if action=='status':return self.json(200,repo.status())
            if action=='configure':return self.json(200,repo.configure(req))
            if action=='login':return self.json(200,repo.login(req))
            if action=='logout':return self.json(200,repo.logout())
            if action=='list':return self.json(200,repo.catalog())
            if action=='download':return self.json(200,repo.download(req.get('id')))
            if action=='publish':return self.json(200,repo.publish(req.get('id')))
        if path in ('/api/missions/returns/receive','/api/missions/bundles/receive'):
            import uuid
            key=str(uuid.UUID(req.get('upload_id','')));dest=self.state.staging/(key+'.zip')
            result=(store.import_bundle if '/bundles/' in path else store.receive)(dest,preview=False);dest.unlink(missing_ok=True);return self.json(200,result)
        if path=='/api/missions/batch':return self.json(200,store.save_batch(req))
        if path=='/api/missions/bundles/export':return self.zip_response(store.export_bundle(req.get('mission_ids'),req.get('title','Pacote de missões')),'pacote-missoes-tateis.zip')
        if path=='/api/missions/bundles/download':return self.zip_response(store.bundle_bytes(req.get('id')),'pacote-'+req.get('id')+'.zip')
        if path=='/api/missions/mission':return self.json(200,store.save_mission(req))
        match=re.fullmatch(r'/api/missions/mission/([A-Za-z0-9_.:-]+)/(export|duplicate)',path)
        if match:
            if match[2]=='export':return self.zip_response(store.export_mission(match[1]),'missao-tatil-'+match[1]+'.zip')
            return self.json(200,store.duplicate_mission(match[1]))
        match=re.fullmatch(r'/api/missions/execution/([A-Za-z0-9_.:-]+)/(review|export|analyze|attach|preview-map|integrate)',path)
        if match:
            key,action=match.groups()
            if action=='review':return self.json(200,store.review(key,req))
            if action=='export':return self.zip_response(store.review_package(key),'parecer-tatil-'+key+'.zip')
            if action=='analyze':return self.json(202,self.state.start_execution_video(key,req.get('media_id'),req.get('tile_cm')))
            if action=='attach':
                result,directory=self.state.load(req.get('run_id',''));review=read_review(directory)
                return self.json(200,store.attach_analysis(key,req.get('media_id'),effective(result,review),review['revision']))
            if action=='preview-map':return self.json(200,self.state.map_bridge.preview(store,key))
            if action=='integrate':return self.json(200,self.state.map_bridge.integrate(store,key,req))
        return self.json(404,{'error':'Ação de missão não encontrada.'})
    def error_response(self,exc):
        if isinstance(exc,(BrokenPipeError,ConnectionResetError)):return
        status=403 if isinstance(exc,PermissionError) else 404 if isinstance(exc,FileNotFoundError) else 409 if isinstance(exc,RuntimeError) else 400
        try:self.json(status,{'error':str(exc)})
        except (BrokenPipeError,ConnectionResetError):pass


def serve(root=None,port=8766,inbox_directory=None):
    state=AppState(root or PROJECT/'data/video-tatil',inbox_directory);server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True;server.state=state
    print(f'Vistoria Tátil: http://127.0.0.1:{port}/missions',flush=True)
    try:server.serve_forever()
    finally:state.cancel.set();state.pool.shutdown(wait=True,cancel_futures=True);server.server_close()
