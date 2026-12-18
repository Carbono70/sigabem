"""Deduplicated audio queue. WAV+metadata cache is durable per unique recording."""
import copy,time
import core,voice

def run(workspace,snapshot,body,job):
    import audio_reuse
    if audio_reuse.enabled(snapshot) and body.get('sample') is None:
        return audio_reuse.run(workspace,snapshot,body,job)
    model=voice.model_info();sample=body.get('sample') is not None
    selected=set(body.get('ids',[]))
    catalog=[{'id':'sample','text':body['sample'],'label':'Amostra'}] if sample else [t for t in core.texts(snapshot) if (body.get('all_pending') or t['id'] in selected) and t['text'].strip()]
    core.require(catalog,'Selecione textos não vazios.')
    core.require(all(0<len(t['text'])<=12000 for t in catalog),'Texto vazio ou acima de 12 mil caracteres.')
    groups={}
    for t in catalog:
        spec=core.audio_spec(snapshot,t['text'],model);key=core.digest(core.encoded(spec))
        groups.setdefault(key,{'spec':spec,'items':[]})['items'].append(t)
    job.update(total=len(catalog),unique_total=len(groups),unique_done=0,saved=0,skipped=0,reused=0)
    # Reuse cached recordings first so repeated text associations catch up quickly.
    directory=workspace.root/'audio'
    ordered=sorted(groups.items(),key=lambda pair:not (directory/(pair[0]+'.json')).is_file())
    pending={};last_save=time.monotonic()
    def checkpoint():
        nonlocal last_save
        if not pending:return
        with workspace.lock:
            current=workspace.read(snapshot['id']);texts={t['id']:t['text'] for t in core.texts(current)};changed=False
            for tid,record in pending.items():
                text=texts.get(tid)
                if text is None or core.audio_spec(current,text,model)!=record['spec']:
                    job['skipped']+=1;continue
                old=current['audio'].get(tid)
                # Never transfer approval between distinct references; preserve only an
                # existing approval for exactly the same recording/spec.
                if old and old.get('key')==record['key'] and old.get('sha256')==record['sha256'] and old.get('spec')==record['spec'] and not body.get('force'):
                    if old.get('needs_regeneration'):old.pop('needs_regeneration');changed=True
                else:current['audio'][tid]=copy.deepcopy(record);changed=True
                job['saved']+=1
            if changed:workspace.write(current)
        pending.clear();last_save=time.monotonic()
    try:
        for key,g in ordered:
            job['message']='Verificando/gerando gravação única '+str(job['unique_done']+1)+'/'+str(len(groups))
            record=voice.generate(g['spec'],directory,body.get('force',False))
            if sample:job['results']=[{'id':'sample',**record}]
            else:
                for t in g['items']:pending[t['id']]=record
            job['done']+=len(g['items']);job['unique_done']+=1;job['reused']+=len(g['items'])-1
            if len(pending)>=1000 or time.monotonic()-last_save>=30:checkpoint()
        checkpoint()
    except Exception:
        checkpoint()
        raise
