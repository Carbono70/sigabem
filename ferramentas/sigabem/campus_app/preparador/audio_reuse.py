"""Exact-transcript recorded-audio playlists; local durable clip cache, no rewriting."""
import copy,io,json,math,re,wave

CONTRACT='recorded-audio-playlists-v1'
MIN_APP_VERSION='0.17.1'
MODE='sentences-v1'

def enabled(project):return project.get('audio_reuse')==MODE

def split(text):
    if not isinstance(text,str) or not text.strip():raise ValueError('Texto de áudio vazio.')
    parts=[];start=0
    for m in re.finditer(r'(?<=[.!?])[ \t\r\n]+(?=\S)',text):
        parts.append({'text':text[start:m.start()],'separator_after':m.group()});start=m.end()
    parts.append({'text':text[start:],'separator_after':''})
    if ''.join(p['text']+p['separator_after'] for p in parts)!=text:raise ValueError('Composição textual divergente.')
    return parts

def plan(project,model,catalog=None):
    import core
    clips={};references={}
    for item in catalog if catalog is not None else core.texts(project):
        if not item['text'].strip():continue
        parts=[]
        for part in split(item['text']):
            spec=core.audio_spec(project,part['text'],model);key=core.digest(core.encoded(spec))
            clips[key]=spec;parts.append({'key':key,'separator_after':part['separator_after']})
        references[item['id']]={'spec':core.audio_spec(project,item['text'],model),'parts':parts}
    return {'clips':clips,'references':references}

def logical_record(reference,clips):
    import core
    parts=copy.deepcopy(reference['parts'])
    fingerprint=[{**part,'sha256':clips[part['key']]['sha256']} for part in parts]
    return {'key':core.digest(core.encoded(reference['spec'])),'spec':reference['spec'],
            'reuse_contract':CONTRACT,'parts':parts,'sha256':core.digest(core.encoded(fingerprint)),
            'duration_seconds':sum(clips[p['key']]['duration_seconds'] for p in parts),'reviewed':False}

def validate_record(project,record,text,audio_dir=None,model=None,cache=None):
    import core
    cache={} if cache is None else cache
    core.require(enabled(project),'Modo de reúso alterado; gere as gravações correspondentes.')
    core.require(record.get('reuse_contract')==CONTRACT,'Contrato de reúso inválido.')
    if model:core.require(record.get('spec')==core.audio_spec(project,text,model),'Áudio lógico desatualizado.')
    core.require(record.get('key')==core.digest(core.encoded(record['spec'])),'Identidade do áudio lógico divergente.')
    clips=project.get('audio_clips',{});expected=split(text);parts=record.get('parts',[])
    core.require(len(parts)==len(expected),'Composição de clipes incompleta.')
    for part,piece in zip(parts,expected):
        key=part.get('key');clip=clips.get(key)
        core.require(clip is not None and part.get('separator_after')==piece['separator_after'],'Clipe ausente ou separador divergente.')
        core.require(clip.get('key')==key and core.digest(core.encoded(clip['spec']))==key,'Identidade de clipe divergente.')
        core.require(clip['spec'].get('text')==piece['text'],'Transcrição de clipe divergente.')
        if model:core.require(clip['spec']==core.audio_spec(project,piece['text'],model),'Voz ou pronúncia do clipe desatualizada.')
        duration=clip.get('duration_seconds')
        core.require(type(duration) in (int,float) and math.isfinite(duration) and duration>0,'Duração de clipe inválida.')
        if audio_dir is not None and key not in cache:
            file=audio_dir/(key+'.wav');core.require(file.is_file(),'Arquivo de clipe ausente.')
            core.require(core.digest(file.read_bytes())==clip.get('sha256'),'Integridade do clipe divergente.')
            with wave.open(str(file),'rb') as stream:
                core.require(stream.getnchannels()==1 and stream.getframerate()==44100 and stream.getnframes()>0,'Formato WAV do clipe inválido.')
                core.require(abs(stream.getnframes()/stream.getframerate()-duration)<.001,'Duração do clipe divergente.')
            cache[key]=True
    expected_record=logical_record({'spec':record['spec'],'parts':parts},clips)
    core.require(record.get('sha256')==expected_record['sha256'],'Integridade da sequência divergente.')
    core.require(abs(record.get('duration_seconds',0)-expected_record['duration_seconds'])<.001,'Duração da sequência divergente.')

def append_manifest(project,manifest,needed,catalog):
    import core
    aliases={};canonical={};physical={};entries=[]
    for aid in needed:
        record=project['audio'][aid];validate_record(project,record,catalog[aid]['text'])
        key=record['key'];aliases[aid]=canonical.setdefault(key,aid)
        if aliases[aid]!=aid:continue
        parts=[]
        for part in record['parts']:
            clip=project['audio_clips'][part['key']];clip_id='clip:'+clip['key']
            physical.setdefault(clip_id,{'id':clip_id,'path':'audio/'+clip['key']+'.wav','text':clip['spec']['text'],
                'text_hash':core.digest(clip['spec']['text'].encode('utf8')),'sha256':clip['sha256'],
                'duration_seconds':clip['duration_seconds'],'mime_type':'audio/wav','synthesis':clip['spec']})
            parts.append({'audio_id':clip_id,'separator_after':part['separator_after']})
        text=catalog[aid]['text'];entries.append({'id':aid,'text':text,'text_hash':core.digest(text.encode('utf8')),
            'parts':parts,'duration_seconds':record['duration_seconds']})
    core.require(not set(physical)&{e['id'] for e in entries},'IDs físicos e lógicos sobrepostos.')
    manifest['audio']=list(physical.values())
    manifest['audio_playlists']={'contract_version':CONTRACT,'schema_version':1,'entries':entries}
    manifest['compatibility']['required_features'].append(CONTRACT)
    current=manifest['compatibility']['min_app_version']
    manifest['compatibility']['min_app_version']=max((current,MIN_APP_VERSION),key=lambda v:tuple(map(int,v.split('.'))))
    return aliases

def preview_wav(project,record,audio_dir):
    validate_record(project,record,record['spec']['text'],audio_dir)
    output=io.BytesIO()
    with wave.open(output,'wb') as target:
        target.setnchannels(1);target.setsampwidth(2);target.setframerate(44100)
        for part in record['parts']:
            with wave.open(str(audio_dir/(part['key']+'.wav')),'rb') as source:
                if source.getsampwidth()!=2:raise ValueError('Formato PCM não suportado.')
                target.writeframes(source.readframes(source.getnframes()))
    return output.getvalue()

def run(workspace,snapshot,body,job):
    import core,voice,time
    model=voice.model_info();selected=set(body.get('ids',[]))
    catalog=[t for t in core.texts(snapshot) if (body.get('all_pending') or t['id'] in selected) and t['text'].strip()]
    core.require(catalog,'Selecione textos não vazios.')
    prepared=plan(snapshot,model,catalog);clips={};directory=workspace.root/'audio'
    job.update(total=len(catalog),unique_total=len(prepared['clips']),unique_done=0,saved=0,skipped=0,reused=0)
    for key,spec in prepared['clips'].items():
        job['message']='Gerando/verificando clipe '+str(job['unique_done']+1)+'/'+str(job['unique_total'])
        clips[key]=voice.generate(spec,directory,body.get('force',False));job['unique_done']+=1
    with workspace.lock:
        current=workspace.read(snapshot['id']);current_texts={t['id']:t['text'] for t in core.texts(current)}
        core.require(enabled(current),'O modo de reúso mudou durante a geração.')
        current.setdefault('audio_clips',{}).update(clips)
        for aid,reference in prepared['references'].items():
            text=current_texts.get(aid)
            if text is None or core.audio_spec(current,text,model)!=reference['spec']:job['skipped']+=1;continue
            record=logical_record(reference,clips);old=current['audio'].get(aid)
            if old and old.get('reuse_contract')==CONTRACT and old.get('sha256')==record['sha256'] and old.get('spec')==record['spec'] and not body.get('force'):record['reviewed']=old.get('reviewed') is True
            current['audio'][aid]=record;job['saved']+=1
        workspace.write(current)
    job.update(done=len(catalog),reused=sum(len(x['parts']) for x in prepared['references'].values())-len(clips))
