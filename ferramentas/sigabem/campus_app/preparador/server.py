"""Loopback-only local package workspace. Run with the existing audition venv."""
import argparse, base64, copy, json, mimetypes, threading, traceback, socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
import core
from core import BASE, CAMPUS, require, uid, encoded, save_json
import voice
import editorial
import fluency
import review_resources
import publishing
import audio_queue
import field_missions
import map_media
import walking_missions
import localities
import interconnection
import source_context
import navigation_texts
import native_localities
import route_presentations
import section_partition
import guidance_transitions
import locality_selection
import project_model
import visual_workflow
import internal_locality_texts
import map_information
import map_covers
import preparation_workspace as prep_workspace
import preparation_rules
import audio_quality_jobs

class Workspace:
    def __init__(self,root):
        self.root=root; root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock(); self.jobs={}
    def library(self):
        file=self.root/'editorial-library.json'
        return json.loads(file.read_text(encoding='utf-8')) if file.exists() else []
    def read(self,pid):
        require(isinstance(pid,str) and len(pid)==16 and all(c in '0123456789abcdef' for c in pid),'Projeto inválido.')
        file=self.root/'projects'/(pid+'.json'); p=project_model.materialize(json.loads(file.read_text(encoding='utf-8'))); changed=False
        source=p.get('source')
        if source and source.get('importer_version',0)<3:
            raw=(self.root/'sources'/(source['sha256']+'.source')).read_bytes()
            require(core.digest(raw)==source['sha256'],'A fonte preservada foi alterada; não é possível atualizar a lista de pontos.')
            upgraded=core.import_source(raw,source['filename']); upgraded['imported_at']=source['imported_at']
            # Preserve the legacy upgrade contract; role separation requires explicit reimport.
            upgraded['snapshot'].pop('locality_context',None);upgraded['importer_version']=3
            backup=self.root/'backups'/(pid+'-before-network-v3.json')
            if not backup.exists():backup.parent.mkdir(exist_ok=True);backup.write_bytes(file.read_bytes())
            p['source']=upgraded; changed=True
        if 'selected_poi_ids' not in p:
            p['selected_poi_ids']=core.selected_pois(p); changed=True
        editorial_changed=False
        if p.get('source'):
            for r in p['routes']:
                if not project_model.structured(p) and not r.get('editorial') and editorial.suggest(p,r,shared=self.library()):editorial_changed=True
        if editorial_changed and project_model.structured(p):
            backup=self.root/'backups'/(pid+'-before-editorial-v1.json')
            if not backup.exists():backup.parent.mkdir(exist_ok=True);backup.write_bytes(file.read_bytes())
            changed=True
        if changed and project_model.structured(p):
            backup=self.root/'backups'/(pid+'-before-poi-selection.json')
            if not backup.exists(): backup.parent.mkdir(exist_ok=True); backup.write_bytes(file.read_bytes())
            self.write(p)
        return p
    def write(self,p):
        p['revision']+=1; save_json(self.root/'projects'/(p['id']+'.json'),p); return p
    def list(self):
        return [{'id':p['id'],'name':p['name'],'revision':p['revision']} for p in [json.loads(f.read_text(encoding='utf-8')) for f in (self.root/'projects').glob('*.json')]]
    def start_bulk_routes(self,p):
        if project_model.structured(p):visual_workflow.require_approved(p,'connections')
        require(not any(j['state'] in ['queued','running'] for j in self.jobs.values()),'Uma operação já está em andamento. Aguarde sua conclusão.')
        core.alternative_limit(p);require(len(core.selected_pois(p))>=2,'Selecione pelo menos dois pontos de interesse.')
        snapshot=copy.deepcopy(p);job={'id':uid(),'state':'queued','done':0,'total':len(core.selected_pois(p))*(len(core.selected_pois(p))-1),'message':'Preparando todas as combinações'}
        self.jobs[job['id']]=job
        def run():
            try:
                job['state']='running'
                def progress(done,total,message):job.update(done=done,total=total,message=message)
                result=core.add_all_routes(snapshot,progress,library=self.library())
                with self.lock:
                    current=self.read(p['id'])
                    require(current['revision']==p['revision'],'O projeto mudou durante a geração. Nenhum trajeto deste lote foi salvo. Recarregue e tente novamente.')
                    self.write(snapshot)
                job.update(state='done',message='Trajetos incluídos no pacote.',summary=result)
            except Exception as e:job.update(state='error',message=str(e));traceback.print_exc()
        threading.Thread(target=run,daemon=True).start();return job
    def start_interconnection(self,p):
        snapshot=copy.deepcopy(p)
        job={'id':uid(),'state':'queued','done':0,'total':0,'message':'Conferindo destinos selecionados','project_id':p['id'],'project_revision':p['revision'],'selection_hash':visual_workflow.selected_hash(p) if project_model.structured(p) else None}
        self.jobs[job['id']]=job
        def run():
            try:
                job['state']='running'
                def progress(done,total,message):job.update(done=done,total=total,message=message)
                report=interconnection.check(snapshot,progress)
                job.update(state='done',message='Interconexão verificada; nenhum trajeto foi criado.',report=report)
            except Exception as e:job.update(state='error',message=str(e))
        threading.Thread(target=run,daemon=True).start();return job
    def start_audio(self,p,body):
        if project_model.structured(p) and body.get('sample') is None:visual_workflow.require_approved(p,'scripts')
        require(not any(j['state'] in ['queued','running'] for j in self.jobs.values()),'Uma geração já está em andamento. Aguarde a fila terminar.')
        require(p['voice']['id']=='ana' and p['voice']['speed']==1.15,'Novos áudios exigem Ana (F3), velocidade 1,15. Restaure o ritmo no Estúdio de voz.')
        job={'id':uid(),'state':'queued','done':0,'total':0,'message':'Preparando modelo local','project_id':p['id'],'results':[]}; self.jobs[job['id']]=job
        snapshot=copy.deepcopy(p)
        def run():
            try:
                job['state']='running'
                audio_queue.run(self,snapshot,body,job)
                job.update(state='done',message='Geração concluída. Ouça antes de aprovar.')
            except Exception as e:
                job.update(state='error',message=str(e)); traceback.print_exc()
        threading.Thread(target=run,daemon=True).start(); return job

def handler(workspace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def respond(self,status,data,mime='application/json; charset=utf-8'):
            if project_model.structured(data):data={**data,'workflow_status':visual_workflow.status(data)}
            if isinstance(data,dict) and data.get('source') and 'selected_poi_ids' in data:
                data={**data,'diagnostics':core.source_diagnostics(data['source']),
                      'role_diagnostics':{'required':source_context.role_review_required(data),'issues':source_context.issues(data),'pois':{x['id']:{'origin':source_context.origin_state(data,x['id']),'destination':source_context.destination_state(data,x['id'])} for x in data['source']['snapshot']['pois']}}}
            # API responses expose the materialized editor adapter. Only durable
            # project serialization uses the canonical nested container.
            payload=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
            self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(payload)))
            self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self' https://irpcraknbsyqzkzwzhfe.supabase.co; object-src 'none'; frame-ancestors 'none'")
            self.end_headers(); self.wfile.write(payload)
        def guard(self):
            host=self.headers.get('Host',''); require(host in ['127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)],'Host recusado.')
            origin=self.headers.get('Origin'); require(not origin or origin=='http://'+host,'Origem recusada.')
        def do_GET(self):
            try:
                self.guard(); path=urlparse(self.path).path
                if path.startswith('/api/audio-quality/'):
                    query=parse_qs(urlparse(self.path).query);pid=query.get('id',[''])[0];run=query.get('run',[''])[0]
                    if path=='/api/audio-quality/history':return self.respond(200,audio_quality_jobs.history(workspace.root,pid))
                    if path=='/api/audio-quality/report':return self.respond(200,audio_quality_jobs.report(workspace.root,pid,run,offset=int(query.get('offset',['0'])[0]),limit=int(query.get('limit',['25'])[0]),filter=query.get('filter',['alerts'])[0]))
                    if path=='/api/audio-quality/audio':return self.respond(200,audio_quality_jobs.recording(workspace.root,pid,run,query.get('case_id',[''])[0]),'audio/wav')
                    if path=='/api/audio-quality/download':return self.respond(200,(audio_quality_jobs.folder(workspace.root,pid,run)/'report.json').read_bytes())
                    if path=='/api/audio-quality/diagnostic':return self.respond(200,audio_quality_jobs.diagnostic(workspace.root,pid,run),'text/plain; charset=utf-8')
                    return self.respond(404,{'error':'Análise não encontrada.'})
                if path=='/api/audio-preview':
                    import audio_reuse
                    query=parse_qs(urlparse(self.path).query);p=workspace.read(query.get('id',[''])[0])
                    record=p['audio'].get(query.get('audio_id',[''])[0]);require(record,'Áudio não encontrado.')
                    require(record.get('reuse_contract')==audio_reuse.CONTRACT,'Áudio não é uma sequência de clipes.')
                    raw=audio_reuse.preview_wav(p,record,workspace.root/'audio')
                    return self.respond(200,raw,'audio/wav')
                if path=='/api/health':
                    busy=(workspace.root/'active-build.json').exists() or any(job['state'] in ('queued','running') for job in tuple(workspace.jobs.values()))
                    return self.respond(200,{'app_id':'sigabem-preparador','status':'ok','workspace':str(workspace.root.resolve()),'busy':busy})
                if path=='/api/map-media/covers/preview':
                    query=parse_qs(urlparse(self.path).query);p=workspace.read(query.get('id',[''])[0]);row,raw=map_covers.image(p,workspace.root,query.get('source_id',[''])[0])
                    return self.respond(200,map_covers.preview(raw),'image/jpeg')
                if path=='/api/map-media':
                    with workspace.lock:map_media.seed(workspace.root);entries=map_media.library(workspace.root)
                    return self.respond(200,{'entries':entries})
                if path=='/api/publish/exports': return self.respond(200,{'files':[f.name for f in sorted((workspace.root/'exports').glob('*.zip'))]})
                if path=='/api/jobs':return self.respond(200,{'jobs':[{k:v for k,v in j.items() if k!='results'} for j in workspace.jobs.values()]})
                if path=='/api/preparation-rules':return self.respond(200,{'inventory':preparation_rules.inventory()})
                if path=='/api/workspace':return self.respond(200,prep_workspace.Library(workspace.root).list())
                if path=='/api/state': return self.respond(200,{'app_id':'sigabem-preparador','projects':workspace.list(),'voices':[{'id':'ana','name':'Ana · Supertonic 2 · F3'}]})
                if path=='/api/editorial-library': return self.respond(200,{'entries':workspace.library(),'defaults':editorial.DEFAULT,'terms':editorial.TERMS})
                if path=='/api/navigation-texts/library':
                    file=workspace.root/'navigation-texts-library.json'
                    return self.respond(200,json.loads(file.read_text(encoding='utf-8')) if file.exists() else navigation_texts.empty())
                if path.startswith('/api/project/'):
                    with workspace.lock: p=workspace.read(path.rsplit('/',1)[1])
                    if project_model.structured(p):p['workflow_status']=visual_workflow.status(p)
                    if p.get('locality_configuration') is not None:p['locality_selection']=locality_selection.summary(p)
                    if p.get('source'): p['diagnostics']=core.source_diagnostics(p['source'])
                    return self.respond(200,p)
                if path.startswith('/api/job/'): return self.respond(200,workspace.jobs[path.rsplit('/',1)[1]])
                if path.startswith('/parts/'):
                    import re
                    match=re.fullmatch(r'/parts/([A-Za-z0-9][A-Za-z0-9._-]*\.zip\.parts)/(distribution\.json|part-[0-9]{5}\.bin)',path)
                    require(match is not None,'Caminho multipart inválido.')
                    file=(workspace.root/'exports'/match[1]/match[2]).resolve()
                    require(file.is_relative_to((workspace.root/'exports').resolve()),'Caminho multipart inválido.')
                elif path.startswith('/map-media/'):
                    import re
                    name=path.rsplit('/',1)[-1]
                    require(re.fullmatch('[a-f0-9]{64}\\.(png|jpg)',name) is not None,'Imagem inválida.')
                    file=workspace.root/'map-media'/name
                elif path.startswith('/audio/') or path.startswith('/exports/') or path.startswith('/receipts/') or path.startswith('/mission-exports/'):
                    folder,name=path.strip('/').split('/',1)
                    require(name==Path(name).name and '\\' not in name and name not in ['.','..'],'Caminho inválido.')
                    file=workspace.root/folder/name
                elif path in ['/','/app.js','/style.css','/publisher.js','/publisher-multipart.js','/publish-ui.js','/field-missions.js','/map-media.js','/walking.js','/localities.js','/navigation-texts.js','/section-partition.js','/guidance-transitions.js','/locality-selection.js','/project-flow.js','/workspace-ui.js','/audio-quality.js']: file=BASE/'dist'/('index.html' if path=='/' else path[1:])
                else: return self.respond(404,{'error':'Não encontrado.'})
                self.respond(200,file.read_bytes(),mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
            except Exception as e: self.respond(400,{'error':str(e)})
        def do_POST(self):
            try:
                self.guard(); require(self.headers.get('Content-Type','').startswith('application/json'),'Use JSON.')
                size=int(self.headers.get('Content-Length',0)); require(0<size<=70*1024*1024,'Requisição excessiva.')
                body=json.loads(self.rfile.read(size)); action=urlparse(self.path).path
                if action=='/api/publish/inspect': return self.respond(200,publishing.inspect_zip(workspace.root,body.get('filename'),include_data=True))
                if action=='/api/publish/receipt': return self.respond(200,publishing.receipt(workspace.root,body))
                with workspace.lock:
                    catalog=prep_workspace.Library(workspace.root)
                    if action=='/api/workspace/project':return self.respond(200,catalog.update_project(body['project_id'],body.get('name',''),body.get('location','')) if body.get('project_id') else catalog.project(body.get('name',''),body.get('location','')))
                    if action=='/api/workspace/create':
                        project_id=body.get('project_id','gragoata-uff');donor=None
                        if body.get('version_id'):donor=catalog.version(body['version_id'])
                        elif body.get('preparation_id'):
                            pid=body['preparation_id'];require(isinstance(pid,str) and len(pid)==16 and all(c in '0123456789abcdef' for c in pid),'Pacote em elaboração inválido.')
                            donor=project_model.materialize(json.loads((workspace.root/'projects'/(pid+'.json')).read_text(encoding='utf-8')))
                        candidate=catalog.fork(donor,body.get('label','')) if donor else catalog.fresh(project_id,body.get('label',''),body.get('profile_id'))
                        catalog.register(candidate,project_id);return self.respond(200,workspace.write(candidate))
                    if action=='/api/new':
                        candidate=project_model.create(core.new_project(body.get('name') or 'Novo projeto'));candidate.update(distribution_audio_quality='A3',audio_reuse='sentences-v1');catalog.register(candidate,body.get('project_id','gragoata-uff'));return self.respond(200,workspace.write(candidate))
                    if action=='/api/audio-quality/cancel':return self.respond(200,audio_quality_jobs.cancel(workspace,body.get('id'),body.get('run')))
                    if action=='/api/audio-quality/start':
                        # QA must not trigger Workspace.read's legacy migrations.
                        pid=audio_quality_jobs.identifier(body.get('id'))
                        candidate=project_model.materialize(json.loads((workspace.root/'projects'/(pid+'.json')).read_text(encoding='utf-8')))
                        require(body.get('revision')==candidate['revision'],'O projeto mudou. Recarregue antes de iniciar a checagem.')
                        require(not candidate.get('automation_build',{}).get('active'),'Aguarde a montagem do pacote antes de conferir os áudios.')
                        return self.respond(200,audio_quality_jobs.start(workspace,candidate,body))
                    p=workspace.read(body['id'])
                    require(not p.get('automation_build',{}).get('active'),'Este pacote está sendo montado automaticamente. Aguarde a conclusão para editar; as versões anteriores continuam disponíveis.')
                    require(body.get('revision')==p['revision'],'O projeto mudou em outra operação. Recarregue antes de salvar.')
                    if action in ('/api/preparation-rules','/api/workspace/reuse','/api/workspace/source-version','/api/workspace/settings','/api/workspace/rename'):
                        require(project_model.structured(p),'Crie uma cópia do legado no Ponto de partida antes de editar este pacote em elaboração.')
                    if action=='/api/preparation-rules':
                        rows=preparation_rules.validate(body.get('rules'));catalog.checkpoint(p,'Antes de alterar regras',kind='automatic');p['preparation_rules']=rows;return self.respond(200,workspace.write(p))
                    if action=='/api/workspace/settings':
                        candidate=copy.deepcopy(p)
                        if 'alternatives_per_pair' in body:
                            candidate['alternatives_per_pair']=body['alternatives_per_pair'];core.alternative_limit(candidate)
                            if candidate['alternatives_per_pair']!=p.get('alternatives_per_pair',3):candidate['route_preferences_revision']=p.get('route_preferences_revision',0)+1
                        if 'partition' in body:
                            cfg=body['partition'];require(isinstance(cfg,dict) and set(cfg)=={'reuse_level','min_section_m','max_section_m'} and type(cfg['reuse_level']) is int and 0<=cfg['reuse_level']<=100,'Preferência por reúso inválida.')
                            require(all(type(cfg[k]) in (float,int) and __import__('math').isfinite(cfg[k]) for k in ('min_section_m','max_section_m')) and 0<cfg['min_section_m']<cfg['max_section_m'],'Comprimentos inválidos.');candidate['preferred_partition_settings']=cfg
                        catalog.checkpoint(p,'Antes de alterar configurações',kind='automatic');return self.respond(200,workspace.write(candidate))
                    if action=='/api/workspace/rename':
                        label=body.get('label');require(isinstance(label,str) and bool(label.strip()) and len(label)<=200,'Informe o nome do pacote em elaboração.');catalog.checkpoint(p,'Antes de renomear pacote em elaboração',kind='automatic');p['preparation_label']=label.strip();return self.respond(200,workspace.write(p))
                    if action=='/api/workspace/archive':catalog.archive(p['id'],body.get('archived') is True);return self.respond(200,{'ok':True})
                    if action=='/api/workspace/checkpoint':return self.respond(200,catalog.checkpoint(p,body.get('label','')))
                    if action=='/api/workspace/profile':return self.respond(200,catalog.profile(p,body.get('label','')))
                    if action=='/api/workspace/compare':return self.respond(200,prep_workspace.compare(p,catalog.version(body['version_id'])))
                    if action=='/api/workspace/reuse':
                        donor=catalog.version(body['version_id']);candidate=prep_workspace.apply_components(p,donor,body.get('components'),workspace.root,allow_partial=body.get('allow_partial') is True)
                        catalog.checkpoint(p,'Antes de reutilizar componentes',kind='automatic');return self.respond(200,workspace.write(candidate))
                    if action=='/api/workspace/source-version':
                        require(not p['routes'],'Crie uma cópia para mudar a fonte de um pacote em elaboração com trajetos.')
                        donor=catalog.version(body['version_id']);require(donor.get('source'),'Esta versão não possui fonte.')
                        catalog.checkpoint(p,'Antes de trocar a fonte',kind='automatic');p['source']=copy.deepcopy(donor['source']);p['locality_configuration']=copy.deepcopy(donor.get('locality_configuration'));p['selected_locality_ids']=locality_selection.selected(donor);p['map_media_selection']=copy.deepcopy(donor.get('map_media_selection',{}));map_information.apply(p)
                        return self.respond(200,workspace.write(p))
                    if action=='/api/project/upgrade-copy':
                        require(not project_model.structured(p),'Este projeto já usa o novo fluxo.')
                        original=workspace.root/'projects'/(p['id']+'.json');raw=original.read_bytes()
                        origin={'project_id':p['id'],'revision':p['revision'],'sha256':core.digest(raw),'copied_at':core.now()}
                        backup=workspace.root/'backups'/(p['id']+'-before-project-v2-r'+str(p['revision'])+'.json');backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():backup.write_bytes(raw)
                        clone=project_model.create(p,origin=origin);clone.update(id=uid(),revision=0,name=p['name']+' — fluxo visual')
                        clone['package_id']=p['package_id']+'-visual-'+clone['id'];clone['visual_workflow']['legacy_approvals_preserved']=True
                        result=workspace.write(clone);result['workflow_status']=visual_workflow.status(result);return self.respond(200,result)
                    if action.startswith('/api/workflow/'):
                        require(project_model.structured(p),'Crie uma cópia no novo fluxo antes de usar estas etapas.')
                        backup=workspace.root/'backups'/(p['id']+'-before-workflow-r'+str(p['revision'])+'.json');backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():backup.write_bytes(encoded(p))
                        operation=action.removeprefix('/api/workflow/')
                        if operation=='connections':visual_workflow.refresh_connections(p)
                        elif operation=='descriptions':visual_workflow.save_descriptions(p,body['routes'])
                        elif operation=='scripts':visual_workflow.save_scripts(p,body['routes'],body.get('entries',{}))
                        elif operation=='partition-preview':
                            visual_workflow.partition_preview(p,body.get('settings'));p['preferred_partition_settings']=copy.deepcopy(p['visual_workflow']['partition_preview']['settings'])
                        elif operation=='partition-review':
                            require(body.get('facts_confirmed') is True,'Confirme a revisão das referências da partição.')
                            actor=body.get('reviewed_by') or 'Responsável não informado'
                            visual_workflow.review_partition(p,body['candidate_id'],body['routes'],actor)
                        elif operation=='generate-scripts':
                            catalog.checkpoint(p,'Antes de gerar roteiros',kind='automatic');visual_workflow.generate_scripts(p,body.get('replace_confirmed') is True)
                        elif operation=='area-content':visual_workflow.area_content(p,body['entries'])
                        elif operation=='check-release':
                            visual_workflow.require_previous(p,'release');p['visual_workflow']['release_check']=core.validate(p,workspace.root/'audio',voice.model_info(),_skip_workflow=True)
                        elif operation=='approve':
                            if body['step']=='connections':
                                match=next((j for j in reversed(list(workspace.jobs.values())) if j.get('state')=='done' and j.get('project_id')==p['id'] and j.get('selection_hash')==visual_workflow.selected_hash(p) and 'report' in j),None)
                                if match:
                                    p['visual_workflow']['connections']={'selection_hash':match['selection_hash'],'report':match['report'],'created_at':core.now()}
                                    internal_locality_texts.prepare(p,match['report'])
                                elif not p['visual_workflow'].get('connections') or p['visual_workflow']['connections'].get('selection_hash')!=visual_workflow.selected_hash(p):
                                    visual_workflow.refresh_connections(p)
                            visual_workflow.approve(p,body['step'],body.get('reviewed_by'),facts_confirmed=body.get('facts_confirmed') is True,enable_interface_rehearsal=body.get('enable_interface_rehearsal') is True,root=workspace.root,model=voice.model_info() if body['step'] in ('audio','release') else None,without_review=body.get('without_review') is True)
                        else:raise ValueError('Operação de fluxo desconhecida.')
                        result=workspace.write(p);result['workflow_status']=visual_workflow.status(result);return self.respond(200,result)
                    if action in {'/api/navigation-texts/import','/api/navigation-texts/save','/api/navigation-texts/compose','/api/navigation-texts/approve','/api/navigation-texts/propose-route'}:
                        backup=workspace.root/'backups'/(p['id']+'-before-navigation-texts-r'+str(p['revision'])+'.json')
                        backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():
                            with backup.open('xb') as f:f.write(encoded(p))
                        if action.endswith('/import'):
                            file=workspace.root/'navigation-texts-library.json'
                            library=json.loads(file.read_text(encoding='utf-8')) if file.exists() else navigation_texts.empty()
                            map_entries=((p.get('source') or {}).get('snapshot',{}).get('navigation_texts') or navigation_texts.empty())['entries']
                            map_ids={e['id'] for e in map_entries}
                            entries=map_entries+[e for e in library['entries'] if e['id'] not in map_ids]
                            navigation_texts.import_entries(p,entries)
                        elif action.endswith('/propose-route'):p['last_route_presentations']=route_presentations.propose(p,body['route_id'])
                        elif action.endswith('/save'):navigation_texts.update(p,body['navigation_texts'])
                        elif action.endswith('/compose'):navigation_texts.compose(p,body['route_id'],body['purpose'],body['source_id'],body.get('text'))
                        else:navigation_texts.approve(p,body['text_id'],body.get('reviewed_by'))
                        return self.respond(200,workspace.write(p))
                    if action=='/api/interconnection':return self.respond(200,workspace.start_interconnection(p))
                    if action=='/api/localities/internal-texts/prepare':
                        job=workspace.jobs.get(body.get('job_id'),{})
                        require(job.get('state')=='done' and job.get('project_id')==p['id'] and job.get('project_revision')==p['revision'] and 'report' in job,'Refaça o teste para a seleção atual.')
                        internal_locality_texts.prepare(p,job['report'])
                        return self.respond(200,workspace.write(p))
                    if action=='/api/localities/internal-texts':
                        internal_locality_texts.update(p,body['entries'])
                        return self.respond(200,workspace.write(p))
                    if action=='/api/localities/select':
                        ids=body['selected_locality_ids']
                        backup=workspace.root/'backups'/(p['id']+'-before-locality-selection-r'+str(p['revision'])+'.json');backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():backup.write_bytes(encoded(p))
                        locality_selection.apply(p,ids)
                        p=workspace.write(p);p['locality_selection']=locality_selection.summary(p)
                        return self.respond(200,p)
                    if action=='/api/guidance/preview':return self.respond(200,guidance_transitions.preview(p,body.get('route_id')))
                    if action=='/api/guidance/propose-binding':return self.respond(200,guidance_transitions.binding_proposals(p,body['native_id'],body['route_id']))
                    if action in ('/api/guidance/save-drafts','/api/guidance/settings','/api/guidance/bind','/api/guidance/unbind'):
                        backup=workspace.root/'backups'/(p['id']+'-before-guidance-r'+str(p['revision'])+'.json');backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():backup.write_bytes(encoded(p))
                        if action.endswith('/save-drafts'):guidance_transitions.save_drafts(p,body['preview'])
                        elif action.endswith('/settings'):p['guidance_configuration']=guidance_transitions.settings(p,body['settings'])
                        elif action.endswith('/unbind'):guidance_transitions.unbind(p,body['event_id'])
                        else:guidance_transitions.bind_native(p,body['native_id'],body['event'])
                        return self.respond(200,workspace.write(p))
                    if action=='/api/partition/preview':return self.respond(200,section_partition.preview(p,body.get('settings')))
                    if action=='/api/partition/apply':
                        backup=workspace.root/'backups'/(p['id']+'-before-section-partition-r'+str(p['revision'])+'.json');backup.parent.mkdir(exist_ok=True)
                        if not backup.exists():backup.write_bytes(encoded(p))
                        section_partition.approve(p,body['plan']);return self.respond(200,workspace.write(p))
                    if action=='/api/localities/preview':
                        return self.respond(200,{**localities.report(p,body['configuration']),'source_context':source_context.summary(p)})
                    if action=='/api/localities/native-proposal':return self.respond(200,native_localities.proposal(p))
                    if action=='/api/localities/iacs-proposal':
                        return self.respond(200,localities.iacs_proposal(p))
                    if action=='/api/localities/ru-proposal':
                        return self.respond(200,localities.ru_proposal(p))
                    if action=='/api/localities/save':
                        configuration=localities.validate(p,body['configuration'])
                        backup=workspace.root/'backups'/(p['id']+'-before-localities-r'+str(p['revision'])+'.json')
                        backup.parent.mkdir(exist_ok=True)
                        with backup.open('xb') as f:f.write(encoded(p))
                        p['locality_configuration']=configuration
                        if 'selected_locality_ids' in p:locality_selection.validate(p,p['selected_locality_ids'])
                        return self.respond(200,workspace.write(p))
                    if action=='/api/localities/candidates':
                        config=localities.validate(p,p['locality_configuration']);results=[];issues=[]
                        origin_locality=localities.resolve_unit(config,body['origin_locality_id'],body.get('origin_unit_id'),role='origin',project=p)
                        destination_locality=localities.resolve_unit(config,body['destination_locality_id'],body.get('destination_unit_id'),project=p)
                        for a in localities.eligible(p,config,origin_locality,'origin'):
                            for b in localities.eligible(p,config,destination_locality):
                                if a['poi_id']==b['poi_id']:continue
                                try:
                                    for choice in core.candidates(p,a['poi_id'],b['poi_id']):
                                        results.append({**choice,'origin':a['poi_id'],'destination':b['poi_id'],'origin_access_id':a['id'],'destination_access_id':b['id'],'origin_locality_id':origin_locality,'destination_locality_id':destination_locality,**({'origin_parent_locality_id':body['origin_locality_id']} if body.get('origin_unit_id') else {}),**({'destination_parent_locality_id':body['destination_locality_id']} if body.get('destination_unit_id') else {})})
                                except ValueError as e:issues.append({'origin_access_id':a['id'],'destination_access_id':b['id'],'issue':str(e)})
                        return self.respond(200,{'candidates':results,'issues':issues})
                    if action=='/api/map-information/apply':
                        require(map_information.apply(p,force=True) is not None,'Esta fonte não contém informações do mapa. Importe uma revisão atual do Editor.')
                        return self.respond(200,workspace.write(p))
                    if action=='/api/map-media/covers':return self.respond(200,map_covers.catalog(p,workspace.root,refresh=body.get('refresh') is True))
                    if action=='/api/map-media/import-cover':return self.respond(200,{'entry':map_covers.import_image(p,workspace.root,body.get('source_id'))})
                    if action=='/api/map-media/upload':
                        data=body.get('data','');require(isinstance(data,str) and len(data)<=14*1024*1024,'Imagem excessiva.')
                        entry=map_media.add(workspace.root,body.get('kind'),base64.b64decode(data,validate=True),body)
                        return self.respond(200,{'entry':entry})
                    if action=='/api/map-media/select':
                        selection=body.get('selection');require(isinstance(selection,dict),'Seleção de imagens inválida.')
                        for kind,identifier in selection.items():require(kind in map_media.SPECS and map_media.get(workspace.root,identifier)['kind']==kind,'Imagem incompatível.')
                        p['map_media_selection']=selection
                        return self.respond(200,workspace.write(p))
                    if action=='/api/walking/create':return self.respond(200,walking_missions.create(p,workspace.root,body))
                    if action=='/api/walking/list':return self.respond(200,walking_missions.list_missions(p,workspace.root))
                    if action=='/api/walking/export':return self.respond(200,walking_missions.export(p,workspace.root,body.get('mission_ids')))
                    if action=='/api/field-missions/preview':return self.respond(200,{'steps':field_missions.validate_walk(p['source']['snapshot'],body.get('walk'),body.get('mode'))})
                    if action=='/api/field-missions/list':return self.respond(200,field_missions.list_missions(p,workspace.root))
                    if action=='/api/field-missions/create':return self.respond(200,field_missions.create(p,workspace.root,body))
                    if action=='/api/field-missions/export':return self.respond(200,field_missions.export(p,workspace.root,body.get('mission_ids')))
                    if action=='/api/save':
                        incoming=body['project']; require(incoming['id']==p['id'],'ID divergente.')
                        if project_model.structured(p):catalog.checkpoint(p,'Antes de salvar alterações',kind='automatic')
                        # Source and generated records can only change through their own endpoints.
                        for key in ['name','package_id','version','location','description','voice','routes','library']: p[key]=incoming[key]
                        chosen=incoming.get('selected_poi_ids',core.selected_pois(p)); core.check_selection(p,chosen); p['selected_poi_ids']=chosen
                        p['alternatives_per_pair']=incoming.get('alternatives_per_pair',3);core.alternative_limit(p)
                        require(incoming.get('distribution_format','mp3') in ['mp3','wav'],'Formato de áudio inválido.')
                        p['distribution_format']=incoming.get('distribution_format','mp3')
                        quality=incoming.get('distribution_audio_quality',p.get('distribution_audio_quality','legacy'))
                        require(quality in ('legacy','high-96','A2','A3'),'Perfil de distribuição de áudio inválido.')
                        if quality!='legacy' or 'distribution_audio_quality' in p:p['distribution_audio_quality']=quality
                        reuse=incoming.get('audio_reuse',p.get('audio_reuse','whole-text'))
                        require(reuse in ('whole-text','sentences-v1'),'Modo de reúso de áudio inválido.')
                        if reuse!='whole-text' or 'audio_reuse' in p:p['audio_reuse']=reuse
                        p['review_options']=incoming.get('review_options',{});review_resources.settings(p)
                        if incoming.get('editorial_profile',{})!=p.get('editorial_profile',{}):p['editorial_profile_revision']=p.get('editorial_profile_revision',0)+1
                        p['editorial_profile']=incoming.get('editorial_profile',{});editorial.profile(p)
                        for r in p['routes']:
                            approved=r.get('editorial',{}).get('approved_hash')
                            if approved and approved!=editorial.review_hash(r):
                                r['editorial']['status']='changed';r['editorial'].pop('approved_hash',None);r['ready']=False
                                for s in r['sections']:s['reviewed']=False
                                for i in r['instructions'].values():i['reviewed']=False
                        core.voice_settings(p)
                        workspace.write(p)
                        if p.get('source'): p['diagnostics']=core.source_diagnostics(p['source'])
                        return self.respond(200,p)
                    if action=='/api/import':
                        require(not p['routes'],'Crie outro projeto para trocar a fonte de trajetos existentes.')
                        raw=base64.b64decode(body['data'],validate=True); source=core.import_source(raw,body['filename'])
                        if p.get('source'):catalog.checkpoint(p,'Antes de importar outra fonte',kind='automatic')
                        folder=workspace.root/'sources'; folder.mkdir(exist_ok=True)
                        target=folder/(source['sha256']+'.source')
                        if not target.exists(): target.write_bytes(raw)
                        p['source']=source; p['selected_poi_ids']=[]
                        map_information.apply(p)
                        if project_model.structured(p) and p.get('locality_configuration') is None:
                            proposal=native_localities.proposal(p)
                            if proposal['configuration']['localities']:
                                p['locality_configuration']=proposal['configuration'];p['native_locality_import_issues']=proposal['issues']
                        workspace.write(p); p['diagnostics']=core.source_diagnostics(source)
                        if project_model.structured(p):p['workflow_status']=visual_workflow.status(p)
                        return self.respond(200,p)
                    if action=='/api/candidates': return self.respond(200,core.candidates(p,body['origin'],body['destination']))
                    if action=='/api/all-routes': return self.respond(200,workspace.start_bulk_routes(p))
                    if action=='/api/route':
                        if project_model.structured(p):visual_workflow.require_approved(p,'connections')
                        for end in ('origin','destination'):
                            if body.get(end+'_locality_id'):
                                config=localities.validate(p,p['locality_configuration'])
                                role='origin' if end=='origin' else 'destination'
                                if body.get(end+'_parent_locality_id'):localities.resolve_unit(config,body[end+'_parent_locality_id'],body[end+'_locality_id'],role=role,project=p)
                                require(any(a['poi_id']==body[end] for a in localities.eligible(p,config,body[end+'_locality_id'],role)),'Acesso não atende à localidade selecionada ou está desabilitado/sem curadoria para este papel.')
                        route=core.add_route(p,body['origin'],body['destination'],body['segments'],body.get('title',''),_library=workspace.library())
                        for end in ('origin','destination'):
                            if body.get(end+'_locality_id'):route[end+'_locality_id']=body[end+'_locality_id']
                            if body.get(end+'_parent_locality_id'):route[end+'_parent_locality_id']=body[end+'_parent_locality_id']
                        return self.respond(200,workspace.write(p))
                    if action=='/api/update-checkpoints':
                        backup=workspace.root/'backups'/(p['id']+'-before-checkpoints-v2-r'+str(p['revision'])+'.json')
                        backup.parent.mkdir(exist_ok=True)
                        with backup.open('xb') as f:f.write((workspace.root/'projects'/(p['id']+'.json')).read_bytes())
                        report=editorial.upgrade_project(p);report['backup']=str(backup)
                        return self.respond(200,workspace.write(p))
                    if action in ['/api/fluency-local','/api/fluency-prompt','/api/fluency-import','/api/fluency-apply']:
                        r=next(x for x in p['routes'] if x['id']==body['route_id'])
                        if action=='/api/fluency-prompt':return self.respond(200,{'prompt':fluency.prompt(r)})
                        if action=='/api/fluency-local':p['fluency_proposal']=fluency.local(p,r)
                        elif action=='/api/fluency-import':p['fluency_proposal']=fluency.import_ai(r,body['response'])
                        else:
                            backup=workspace.root/'backups'/(p['id']+'-before-fluency-r'+str(p['revision'])+'.json')
                            backup.parent.mkdir(exist_ok=True)
                            with backup.open('xb') as f:f.write(encoded(p))
                            fluency.apply(p,r,p['fluency_proposal'],body.get('reviewed'))
                        return self.respond(200,workspace.write(p))
                    if action=='/api/review-preview':return self.respond(200,review_resources.preview(p))
                    if action=='/api/suggest-editorial':
                        if project_model.structured(p):raise ValueError('No novo fluxo, gere os roteiros pela etapa Roteiros, após aprovar a partição.')
                        r=next(x for x in p['routes'] if x['id']==body['route_id'])
                        editorial.suggest(p,r,shared=workspace.library(),replace=True)
                        return self.respond(200,workspace.write(p))
                    if action=='/api/approve-editorial-batch':
                        require(body.get('all') is True or 'route_ids' in body,'Informe os roteiros a aprovar.')
                        entries,report=editorial.approve_batch(p,None if body.get('all') is True else body['route_ids'])
                        if entries:
                            stored=workspace.library();stored.extend(entries);save_json(workspace.root/'editorial-library.json',stored)
                        return self.respond(200,workspace.write(p))
                    if action=='/api/approve-editorial':
                        r=next(x for x in p['routes'] if x['id']==body['route_id'])
                        core.route_path(p,r['origin'],r['destination'],r['segment_ids'])
                        entries=editorial.approve(p,r);stored=workspace.library();stored.extend(entries)
                        save_json(workspace.root/'editorial-library.json',stored)
                        return self.respond(200,workspace.write(p))
                    if action=='/api/restore-editorial':
                        entry=next(x for x in p.get('editorial_archive',[]) if x['id']==body['archive_id'])
                        index=next(i for i,r in enumerate(p['routes']) if r['id']==entry['route']['id'])
                        r=p['routes'][index];require(entry['key']==editorial.signature(p,r,r['segment_ids']),'Arquivo de outra fonte ou sequência; não é possível restaurar automaticamente.')
                        editorial.archive(p,r,'before_restore');restored=copy.deepcopy(entry['route']);restored['ready']=False
                        restored.setdefault('editorial',{}).update(status='restored');restored['editorial'].pop('approved_hash',None)
                        for s in restored['sections']:s['reviewed']=False
                        for i in restored['instructions'].values():i['reviewed']=False
                        p['routes'][index]=restored;return self.respond(200,workspace.write(p))
                    if action=='/api/audio': return self.respond(200,workspace.start_audio(p,body))
                    if action=='/api/review-audio-batch':
                        require(body.get('all') is True or 'audio_ids' in body,'Informe os áudios a aprovar.')
                        core.review_audio_batch(p,workspace.root/'audio',voice.model_info(),None if body.get('all') is True else body['audio_ids'])
                        return self.respond(200,workspace.write(p))
                    if action=='/api/review-audio':
                        t=next(x for x in core.texts(p) if x['id']==body['audio_id']); a=p['audio'][t['id']]
                        require(a['key']==core.digest(encoded(core.audio_spec(p,t['text'],voice.model_info()))),'Audio desatualizado.')
                        a['reviewed']=bool(body['reviewed']); return self.respond(200,workspace.write(p))
                    if action=='/api/validate': return self.respond(200,core.validate(p,workspace.root/'audio',voice.model_info()))
                    if action=='/api/export':
                        result=core.export_package(p,workspace.root,voice.model_info());catalog.checkpoint(p,'Pacote gerado: '+result['filename'],kind='export');return self.respond(200,result)
                    raise ValueError('Operação desconhecida.')
            except Exception as e:
                traceback.print_exc(); self.respond(400,{'error':str(e)})
    return Handler

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8775); parser.add_argument('--workspace',type=Path,default=BASE/'workspace'); args=parser.parse_args()
    class LocalServer(ThreadingHTTPServer):
        allow_reuse_address=False
        def server_bind(self):
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'): self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            super().server_bind()
    server=LocalServer(('127.0.0.1',args.port),handler(Workspace(args.workspace)))
    print('Preparador SigaBem: http://127.0.0.1:'+str(args.port),flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: server.server_close()
