"""Resumable local trial build. Original projects/releases are never overwritten."""
import argparse,concurrent.futures,copy,json,os,sys,time,traceback
from pathlib import Path
import core,server,voice,project_model,visual_workflow as wf,audio_reuse as reuse
import preparation_workspace,navigation_texts,mp3_distribution as mp

def initialize_worker():
    from supertonic import TTS
    voice._tts=TTS(model='supertonic-2',model_dir=voice.MODEL,auto_download=False,intra_op_num_threads=2)

def synthesize(task):
    key,spec,directory=task
    record=voice.generate(spec,Path(directory))
    return key,record

def run(args):
    root=args.workspace.resolve();qa=args.report.resolve();qa.mkdir(parents=True,exist_ok=True)
    ws=server.Workspace(root);state_file=qa/'build-state.json';progress_file=qa/'progress.json'
    state=json.loads(state_file.read_text(encoding='utf8')) if state_file.exists() else {}
    started=time.monotonic();actor='Verificação automática da fonte congelada; sem revisão humana'
    def progress(stage,**values):
        row={'stage':stage,'preparation_id':state.get('id'),'elapsed_seconds':round(time.monotonic()-started),**values}
        core.save_json(progress_file,row);print(json.dumps(row,ensure_ascii=False),flush=True)
    if not state:
        p=ws.read(args.source_project);p['id']=core.uid();p['revision']=0;p['version']=args.version
        p['preparation_label']='A3 — clipes reutilizáveis — teste de interface'
        p['audio_reuse']=reuse.MODE;p['distribution_audio_quality']=args.quality;p['distribution_format']='mp3'
        p['audio']={};p['audio_clips']={};p['routes']=[]
        p['navigation_texts']=copy.deepcopy(p['source']['snapshot'].get('navigation_texts',navigation_texts.empty()))
        p['visual_workflow']={'contract_version':project_model.WORKFLOW,'approvals':{},'history':[],'connections':None,'area_content':[]}
        for key in ('section_partition','section_partition_history','editorial_archive','build_pending'):p.pop(key,None)
        p['automation_build']={'active':True,'purpose':'A3 audio reuse trial','source_project_id':args.source_project}
        ws.write(p);preparation_workspace.Library(root).register(p)
        state={'id':p['id'],'stage':'created'};core.save_json(state_file,state)
    p=ws.read(state['id']);p.setdefault('automation_build',{})['active']=True
    core.require(p.get('distribution_audio_quality')==args.quality and p.get('version')==args.version,'Perfil ou versão difere do checkpoint; use uma nova cópia para outro ensaio.')
    def checkpoint(stage):
        ws.write(p);state['stage']=stage;core.save_json(state_file,state)
    try:
        if state['stage']=='created':
            progress('interconnection')
            for step in ('map','selection'):wf.approve(p,step,actor)
            report=wf.refresh_connections(p);core.require(report['all_pairs_have_route'],'Interconexão incompleta.')
            wf.approve(p,'connections',actor);core.save_json(qa/'interconnection.json',report)
            progress('routes')
            core.add_all_routes(p,lambda done,total,message:progress('routes',done=done,total=total) if done%50==0 else None)
            wf.approve(p,'routes',actor)
            # These are freshly generated registrations from this exact source, not
            # claims about field conditions or a human editorial review.
            wf.approve(p,'descriptions',actor,facts_confirmed=True)
            p['visual_workflow']['approvals']['descriptions']['review_mode']='automatic_source_consistency_only'
            checkpoint('routes')
        if state['stage']=='routes':
            progress('partition')
            plan=wf.partition_preview(p)
            rows=[{'route_id':r['route_id'],'sections':copy.deepcopy(r['sections'])} for r in plan['routes']]
            wf.review_partition(p,plan['workflow_candidate_id'],rows,actor);wf.approve(p,'partition',actor)
            progress('scripts');wf.generate_scripts(p)
            wf.approve(p,'scripts',actor,facts_confirmed=True,enable_interface_rehearsal=True)
            p['visual_workflow']['approvals']['scripts']['review_mode']='automatic_structure_only'
            checkpoint('scripts')
        model=voice.model_info()
        if state['stage']=='scripts':
            progress('clip_plan')
            planned=reuse.plan(p,model);core.save_json(qa/'clip-plan.json',planned)
            tasks=[];records={}
            for key,spec in planned['clips'].items():
                meta=root/'audio'/(key+'.json');file=root/'audio'/(key+'.wav')
                if meta.exists() and file.exists():
                    record=json.loads(meta.read_text(encoding='utf8'))
                    if record.get('spec')==spec and record.get('sha256')==core.digest(file.read_bytes()):records[key]=record;continue
                tasks.append((key,spec,str(root/'audio')))
            count=len(records);total=len(planned['clips']);progress('clips',done=count,total=total,cache_hits=count)
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers,initializer=initialize_worker) as pool:
                futures=[pool.submit(synthesize,task) for task in tasks]
                for future in concurrent.futures.as_completed(futures):
                    key,record=future.result();records[key]=record;count+=1
                    if count%10==0 or count==total:progress('clips',done=count,total=total)
            p['audio_clips']=records
            p['audio']={aid:reuse.logical_record(reference,records) for aid,reference in planned['references'].items()}
            checkpoint('audio')
        if state['stage']=='audio':
            progress('verify_audio');wf.approve(p,'audio',actor,root=root,model=model,without_review=True)
            authorization={'scope':'interface_test_without_listening','interface_test_only':True,'authorized_at':core.now(),
                'user_statement':args.authorization,'quality':args.quality,'audio_reuse':reuse.CONTRACT}
            report=wf.approve_interface_release(p,actor,root,model,authorization);p['trial_authorization']=authorization
            checkpoint('validated');core.save_json(qa/'validation.json',report)
        if state['stage']=='validated':
            progress('encode',done=0,total=len(p['audio_clips']))
            profile=mp.A3_PROFILE if args.quality=='A3' else mp.A2_PROFILE
            for i,(key,record) in enumerate(p['audio_clips'].items(),1):
                entry={**record,'id':'clip:'+key,'path':'audio/'+key+'.wav','text':record['spec']['text']}
                mp.convert(entry,root/'audio'/(key+'.wav'),root/'distribution-audio',profile)
                if i%50==0:progress('encode',done=i,total=len(p['audio_clips']))
            checkpoint('encoded')
        if args.prepare_only:
            progress('prepared_waiting_consumer',clips=len(p['audio_clips']),unique_duration_seconds=sum(c['duration_seconds'] for c in p['audio_clips'].values()))
            return
        if state['stage']=='encoded':
            progress('export');result=core.export_package(p,root,model,test_release_authorization=p['trial_authorization'])
            core.save_json(qa/'export.json',result);p['automation_build'].update(active=False,status='complete')
            checkpoint('exported');progress('complete',filename=result['filename'],bytes=result['bytes'],sha256=result['sha256'])
    except Exception as error:
        p['automation_build'].update(active=False,status='failed',error=str(error));ws.write(p)
        progress('failed',error=str(error));raise

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--workspace',type=Path,required=True);parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--source-project',required=True);parser.add_argument('--version',default='1.1.0');parser.add_argument('--quality',choices=['A2','A3'],default='A3')
    parser.add_argument('--workers',type=int,choices=[1,2],default=2);parser.add_argument('--authorization',required=True);parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args();lock=args.workspace.resolve()/'active-build.json'
    with lock.open('x',encoding='utf8') as stream:json.dump({'pid':os.getpid(),'started_at':core.now(),'report':str(args.report)},stream)
    try:run(args)
    finally:lock.unlink(missing_ok=True)
