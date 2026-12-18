"""Loopback-only local package workspace. Run with the existing audition venv."""
import argparse, base64, copy, json, mimetypes, threading, traceback, socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import core
from core import BASE, CAMPUS, require, uid, encoded, save_json
import voice
import editorial
import fluency
import review_resources
import publishing

class Workspace:
    def __init__(self,root):
        self.root=root; root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock(); self.jobs={}
    def library(self):
        file=self.root/'editorial-library.json'
        return json.loads(file.read_text(encoding='utf-8')) if file.exists() else []
    def read(self,pid):
        require(isinstance(pid,str) and len(pid)==16 and all(c in '0123456789abcdef' for c in pid),'Projeto inválido.')
        file=self.root/'projects'/(pid+'.json'); p=json.loads(file.read_text(encoding='utf-8')); changed=False
        source=p.get('source')
        if source and source.get('importer_version',0)<2:
            raw=(self.root/'sources'/(source['sha256']+'.source')).read_bytes()
            require(core.digest(raw)==source['sha256'],'A fonte preservada foi alterada; não é possível atualizar a lista de pontos.')
            upgraded=core.import_source(raw,source['filename']); upgraded['imported_at']=source['imported_at']
            p['source']=upgraded; changed=True
        if 'selected_poi_ids' not in p:
            p['selected_poi_ids']=core.selected_pois(p); changed=True
        editorial_changed=False
        if p.get('source'):
            for r in p['routes']:
                if not r.get('editorial') and editorial.suggest(p,r,shared=self.library()):editorial_changed=True
        if editorial_changed:
            backup=self.root/'backups'/(pid+'-before-editorial-v1.json')
            if not backup.exists():backup.parent.mkdir(exist_ok=True);backup.write_bytes(file.read_bytes())
            changed=True
        if changed:
            backup=self.root/'backups'/(pid+'-before-poi-selection.json')
            if not backup.exists(): backup.parent.mkdir(exist_ok=True); backup.write_bytes(file.read_bytes())
            self.write(p)
        return p
    def write(self,p):
        p['revision']+=1; save_json(self.root/'projects'/(p['id']+'.json'),p); return p
    def list(self):
        return [{'id':p['id'],'name':p['name'],'revision':p['revision']} for p in [json.loads(f.read_text(encoding='utf-8')) for f in (self.root/'projects').glob('*.json')]]
    def start_bulk_routes(self,p):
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
    def start_audio(self,p,body):
        require(not any(j['state'] in ['queued','running'] for j in self.jobs.values()),'Uma geração já está em andamento. Aguarde a fila terminar.')
        require(p['voice']['id']=='ana' and p['voice']['speed']==1.15,'Novos áudios exigem Ana (F3), velocidade 1,15. Restaure o ritmo no Estúdio de voz.')
        job={'id':uid(),'state':'queued','done':0,'total':0,'message':'Preparando modelo local','results':[]}; self.jobs[job['id']]=job
        snapshot=copy.deepcopy(p)
        def run():
            try:
                job['state']='running'; model=voice.model_info()
                if body.get('sample') is not None:
                    catalog=[{'id':'sample','text':body['sample'],'label':'Amostra do estúdio'}]
                else:
                    selected=set(body.get('ids',[])); catalog=[t for t in core.texts(snapshot) if t['id'] in selected]
                require(catalog and all(t['text'].strip() for t in catalog),'Selecione textos não vazios.')
                require(all(len(t['text'])<=12000 for t in catalog),'Texto acima de 12 mil caracteres.')
                job['total']=len(catalog)
                for t in catalog:
                    job['message']=t['label']; spec=core.audio_spec(snapshot,t['text'],model)
                    record=voice.generate(spec,self.root/'audio',body.get('force',False))
                    with self.lock:
                        current=self.read(p['id'])
                        if t['id']!='sample':
                            current_text=next((x['text'] for x in core.texts(current) if x['id']==t['id']),None)
                            if current_text is not None and core.audio_spec(current,current_text,model)==spec:
                                current['audio'][t['id']]=record; self.write(current)
                        job['results'].append({'id':t['id'],**record}); job['done']+=1
                job.update(state='done',message='Geração concluída. Ouça antes de aprovar.')
            except Exception as e:
                job.update(state='error',message=str(e)); traceback.print_exc()
        threading.Thread(target=run,daemon=True).start(); return job

def handler(workspace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def respond(self,status,data,mime='application/json; charset=utf-8'):
            if isinstance(data,dict) and data.get('source') and 'selected_poi_ids' in data:
                data={**data,'diagnostics':core.source_diagnostics(data['source'])}
            payload=data if isinstance(data,bytes) else encoded(data)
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
                if path=='/api/publish/exports': return self.respond(200,{'files':[f.name for f in sorted((workspace.root/'exports').glob('*.zip'))]})
                if path=='/api/state': return self.respond(200,{'app_id':'sigabem-preparador','projects':workspace.list(),'voices':[{'id':'ana','name':'Ana · Supertonic 2 · F3'}]})
                if path=='/api/editorial-library': return self.respond(200,{'entries':workspace.library(),'defaults':editorial.DEFAULT,'terms':editorial.TERMS})
                if path.startswith('/api/project/'):
                    with workspace.lock: p=workspace.read(path.rsplit('/',1)[1])
                    if p.get('source'): p['diagnostics']=core.source_diagnostics(p['source'])
                    return self.respond(200,p)
                if path.startswith('/api/job/'): return self.respond(200,workspace.jobs[path.rsplit('/',1)[1]])
                if path.startswith('/audio/') or path.startswith('/exports/') or path.startswith('/receipts/'):
                    folder,name=path.strip('/').split('/',1)
                    require(name==Path(name).name and '\\' not in name and name not in ['.','..'],'Caminho inválido.')
                    file=workspace.root/folder/name
                elif path in ['/','/app.js','/style.css','/publisher.js','/publish-ui.js']: file=BASE/'dist'/('index.html' if path=='/' else path[1:])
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
                    if action=='/api/new': return self.respond(200,workspace.write(core.new_project(body.get('name') or 'Novo pacote')))
                    p=workspace.read(body['id'])
                    require(body.get('revision')==p['revision'],'O projeto mudou em outra operação. Recarregue antes de salvar.')
                    if action=='/api/save':
                        incoming=body['project']; require(incoming['id']==p['id'],'ID divergente.')
                        # Source and generated records can only change through their own endpoints.
                        for key in ['name','package_id','version','location','description','voice','routes','library']: p[key]=incoming[key]
                        chosen=incoming.get('selected_poi_ids',core.selected_pois(p)); core.check_selection(p,chosen); p['selected_poi_ids']=chosen
                        p['alternatives_per_pair']=incoming.get('alternatives_per_pair',3);core.alternative_limit(p)
                        p['review_options']=incoming.get('review_options',{});review_resources.settings(p)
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
                        folder=workspace.root/'sources'; folder.mkdir(exist_ok=True)
                        target=folder/(source['sha256']+'.source')
                        if not target.exists(): target.write_bytes(raw)
                        p['source']=source; p['selected_poi_ids']=[]; workspace.write(p); p['diagnostics']=core.source_diagnostics(source)
                        return self.respond(200,p)
                    if action=='/api/candidates': return self.respond(200,core.candidates(p,body['origin'],body['destination']))
                    if action=='/api/all-routes': return self.respond(200,workspace.start_bulk_routes(p))
                    if action=='/api/route':
                        core.add_route(p,body['origin'],body['destination'],body['segments'],body.get('title',''),_library=workspace.library())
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
                    if action=='/api/export': return self.respond(200,core.export_package(p,workspace.root,voice.model_info()))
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
