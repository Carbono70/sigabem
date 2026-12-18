"""Packager integration: immutable analysis runs outside project/version files."""
import json,os,re,subprocess,threading,time
from pathlib import Path
import core,project_model,audio_reuse

ROOT=Path(__file__).resolve().parents[4]
PYTHON=ROOT/'runtime/envs/audioqa/Scripts/python.exe'
MODEL=ROOT/'runtime/models/audioqa/faster-whisper-small'

def identifier(value):
    core.require(isinstance(value,str) and re.fullmatch('[0-9a-f]{16}',value) is not None,'Identificador de análise inválido.')
    return value
def folder(root,pid,run):return Path(root)/'audio-quality'/identifier(pid)/identifier(run)
def readiness():
    ready=PYTHON.is_file() and (MODEL/'model-lock.json').is_file()
    return {'ready':ready,'message':'Transcritor local disponível.' if ready else 'O transcritor local precisa ser instalado antes da checagem.'}

def manifest(project,root,request):
    scope=request.get('scope','route');limit=request.get('limit',50);query=request.get('contains','')
    core.require(scope in ('route','selected','all'),'Selecione trajeto, seleção ou todas as gravações.')
    core.require(type(limit) is int and 1<=limit<=5000,'Informe de 1 a 5000 gravações por rodada.')
    core.require(isinstance(query,str) and len(query)<=200,'Filtro de texto inválido.')
    rows=core.texts(project);allowed={r['id'] for r in rows}
    if scope=='route':
        route=next((r for r in project['routes'] if r['id']==request.get('route_id')),None)
        core.require(route is not None,'Selecione um trajeto existente para conferir os áudios.')
        allowed={route['id']+'-overview',route['id']+'-farewell'}|{s['id'] for s in route['sections']}|{route['id']+'-'+sid for sid in route['segment_ids']}
        allowed|={'narration:'+b['text_id'] for b in project.get('navigation_texts',{}).get('bindings',[]) if b.get('route_id')==route['id']}
    elif scope=='selected':
        selected=request.get('ids')
        core.require(isinstance(selected,list) and selected and all(isinstance(x,str) and x in allowed for x in selected),'Selecione gravações existentes na lista de áudios.')
        allowed=set(selected)
    candidates={};missing=stale=0;logical=0
    for row in rows:
        if row['id'] not in allowed or not row['text'].strip():continue
        record=project.get('audio',{}).get(row['id'])
        if not record:missing+=1;continue
        spec=record.get('spec',{});voice=project['voice']
        if spec.get('text')!=row['text'] or spec.get('speed')!=voice['speed'] or spec.get('steps')!=voice['steps'] or spec.get('dictionary')!=voice['dictionary'] or spec.get('synthesis_text')!=core.synthesis_text(row['text'],voice):
            stale+=1;continue
        if audio_reuse.enabled(project):
            audio_reuse.validate_record(project,record,row['text'])
            clips=[project['audio_clips'][part['key']] for part in record['parts']]
        else:
            core.require(not record.get('reuse_contract'),'Modo de áudio alterado; gere as gravações atuais.')
            clips=[record]
        matched=False
        for clip in clips:
            key=clip['key'];text=clip['spec']['synthesis_text']
            if query and query.casefold() not in text.casefold():continue
            matched=True
            core.require(re.fullmatch('[0-9a-f]{64}',key) is not None and key==core.digest(core.encoded(clip['spec'])),'Identidade da gravação divergente.')
            if key not in candidates:
                candidates[key]={'id':key,'key':key,'file':str((Path(root)/'audio'/(key+'.wav')).resolve()),'sha256':clip['sha256'],
                                 'expected':text,'label':row['label'],'scope':'existing_project_clip','logical_reference_count':0}
            candidates[key]['logical_reference_count']+=1
        logical+=matched
    cases=list(candidates.values())[:limit]
    core.require(cases,'Nenhuma gravação atual corresponde à seleção. Confira o filtro e gere os áudios pendentes.')
    return {'contract':'audio-quality-cases-v1','source_project_id':project['id'],'source_project_revision':project['revision'],
            'selection':{'scope':scope,'contains':query,'limit':limit,'logical_matches':logical,'unique_matches':len(candidates),
                         'selected':len(cases),'truncated':len(candidates)>limit,'missing_audio':missing,'outdated_audio':stale},'cases':cases}

def start(workspace,project,request):
    core.require(readiness()['ready'],readiness()['message'])
    core.require(not (workspace.root/'active-build.json').exists() and not any(j['state'] in ('queued','running') for j in workspace.jobs.values()),'Há uma operação em andamento. Aguarde antes de iniciar a checagem.')
    job={'id':core.uid(),'kind':'audio_quality','project_id':project['id'],'project_revision':project['revision'],
         'state':'queued','done':0,'total':0,'message':'Preparando a seleção de gravações','created_at':core.now()}
    directory=folder(workspace.root,project['id'],job['id']);directory.mkdir(parents=True,exist_ok=False)
    project_sha=core.digest((workspace.root/'projects'/(project['id']+'.json')).read_bytes())
    core.save_json(directory/'metadata.json',job)
    workspace.jobs[job['id']]=job
    def run():
        process=None
        def metadata():
            save={k:v for k,v in job.items() if k not in ('report','cancel_requested')};core.save_json(directory/'metadata.json',save)
        def finish(state,**updates):
            final={**job,**updates,'state':state}
            core.save_json(directory/'metadata.json',{k:v for k,v in final.items() if k not in ('report','cancel_requested')})
            job.update(final)
        try:
            job['state']='running';metadata()
            value=manifest(project,workspace.root,request)
            value['source_project_sha256']=project_sha
            core.save_json(directory/'manifest.json',value);job.update(total=len(value['cases']),selection=value['selection'])
            command=[str(PYTHON),'-B',str(Path(__file__).with_name('audio_quality.py')),str(directory/'manifest.json'),
                     '--output',str(directory),'--cache',str(workspace.root/'audioqa-cache'),'--no-html','--deny-network']
            with (directory/'worker.log').open('wb') as log:
                process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                                         env={**os.environ,'PYTHONUTF8':'1','HF_HUB_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1'})
                deadline=time.monotonic()+4*3600
                while process.poll() is None:
                    if job.get('cancel_requested') or time.monotonic()>deadline:
                        process.terminate()
                        try:process.wait(timeout=5)
                        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                        finish('cancelled',message='Checagem interrompida. Gravações e versões preservadas.');return
                    progress=directory/'progress.json'
                    if progress.exists():
                        try:
                            row=json.loads(progress.read_text(encoding='utf-8'));job['done']=row['completed']
                        except (ValueError,OSError):pass
                    job['message']='Conferindo áudio, transcrição e possíveis repetições'
                    threading.Event().wait(.4)
            core.require(process.returncode==0,'Não foi possível concluir a checagem local. As gravações foram preservadas; consulte o diagnóstico desta análise.')
            report=json.loads((directory/'report.json').read_text(encoding='utf-8'))
            finish('done',done=job['total'],summary=report['summary'],message='Checagem concluída. Alertas aguardam escuta; nenhuma aprovação foi alterada.')
        except Exception as e:
            if process is not None and process.poll() is None:process.terminate();process.wait(timeout=5)
            finish('error',message=str(e))
    threading.Thread(target=run,daemon=True).start();return job

def cancel(workspace,pid,run):
    identifier(pid);identifier(run);job=workspace.jobs.get(run)
    core.require(job is not None and job.get('kind')=='audio_quality' and job['project_id']==pid,'Análise não encontrada nesta sessão.')
    if job['state'] in ('queued','running'):job['cancel_requested']=True
    return {'ok':True,'job_id':run}

def history(root,pid):
    directory=Path(root)/'audio-quality'/identifier(pid);rows=[]
    for f in directory.glob('*/metadata.json'):
        row=json.loads(f.read_text(encoding='utf-8'))
        if row['state'] in ('running','queued'):row['interrupted_note']='Se o serviço reiniciou, a análise anterior pode estar incompleta.'
        rows.append(row)
    return {'environment':readiness(),'runs':sorted(rows,key=lambda x:x['created_at'],reverse=True)[:50]}

def report(root,pid,run,*,offset=0,limit=25,filter='alerts'):
    core.require(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=100 and filter in ('alerts','all','matching','errors'),'Filtro de análise inválido.')
    path=folder(root,pid,run);value=json.loads((path/'report.json').read_text(encoding='utf-8'))
    meta=json.loads((path/'metadata.json').read_text(encoding='utf-8'))
    cases=value['cases']
    if filter=='alerts':cases=[c for c in cases if c['needs_review']]
    elif filter=='matching':cases=[c for c in cases if not c['needs_review']]
    elif filter=='errors':cases=[c for c in cases if 'error' in c]
    rows=[]
    for c in cases[offset:offset+limit]:
        rows.append({k:v for k,v in c.items() if k!='file'})
    return {'run':meta,'summary':value['summary'],'contract':value['contract'],'cases':rows,'matched':len(cases),'offset':offset,'limit':limit,'filter':filter}

def recording(root,pid,run,case_id):
    value=json.loads((folder(root,pid,run)/'manifest.json').read_text(encoding='utf-8'))
    case=next((c for c in value['cases'] if c['id']==case_id),None);core.require(case is not None,'Gravação não pertence a esta análise.')
    file=Path(case['file']).resolve();core.require(file.parent==(Path(root)/'audio').resolve(),'Gravação fora do catálogo local.')
    raw=file.read_bytes();core.require(core.digest(raw)==case['sha256'],'Gravação mudou desde a análise.')
    return raw

def diagnostic(root,pid,run):
    directory=folder(root,pid,run);meta=json.loads((directory/'metadata.json').read_text(encoding='utf-8'))
    file=directory/'worker.log'
    return (meta['message']+'\n\n'+(file.read_text(encoding='utf-8',errors='replace') if file.exists() else 'O processo de transcrição não chegou a iniciar.')).encode('utf-8')
