"""Local occurrence proposals and opt-in-by-review visual reference memory.
No remote calls. CLIP similarities are not calibrated probabilities.
"""
import hashlib,json,math,time
from pathlib import Path
import cv2
import numpy as np
from .video import atomic_json
from .assisted_review import LABELS

VERSION='occurrence-clip-v2'
PROMPTS={
 'manhole':['a photograph of a metal manhole cover or drain grate interrupting a sidewalk','a concrete utility access cover with a rectangular frame in a pavement'],
 'broken':['a close up photograph of broken tactile paving tiles with missing chunks and damaged raised bars','a cracked shattered paving tile with loose fragments'],
 'missing':['a hole where tactile paving tiles are missing from a sidewalk','an interruption in a tactile guiding strip with missing tiles'],
 'water':['a puddle of standing water covering a tactile sidewalk'],
 'obstruction':['an obstacle blocking a tactile sidewalk'],
 'normal':['intact tactile directional paving tiles with regular raised parallel bars','intact tactile warning tiles with round raised dots','an ordinary concrete sidewalk with expansion joints','wet intact tactile pavement','shoes walking on ordinary pavement'],
}

def save_feedback(state,req,path,execution):
    """Save labels/geometry now; extract embeddings only during a later scan."""
    if req.get('kind') not in ('occurrence','angle','turn','boundary','start','finish','segment','boundary_batch','decision'):return
    folder=state.root/'review-learning';folder.mkdir(exist_ok=True)
    identity=f"{execution}:{req['video']}:{req['kind']}:{req.get('occurrence_id',req.get('validation_id',req.get('index','')))}"
    atomic_json(folder/(hashlib.sha256(identity.encode()).hexdigest()+'.json'),dict(schema='review-example/1',execution_id=execution,video=req['video'],source_path=str(path.resolve()),updated_at=time.time(),review=req,usage='local_reference_memory_not_neural_training'))

def select_candidate(scores,blur):
    ordered=sorted(scores,key=scores.get,reverse=True);key=ordered[0];margin=scores[key]-scores[ordered[1]]
    if key=='normal' or blur<12 or scores[key]<.22 or margin<.012:return None
    return dict(category=key,similarity=round(scores[key],4),margin=round(margin,4),confidence='low',source='local_clip_candidate')

def scan(state,source_id):
    folder=state.root/'occurrence-scans';folder.mkdir(exist_ok=True);target=folder/(source_id+'.json')
    result=dict(algorithm=VERSION,status='running',candidates=[],progress=0,video=source_id,limits=['Amostragem temporal: ocorrências breves ou fora do enquadramento podem não aparecer.','Candidatos experimentais exigem confirmação; ausência de detecção não certifica piso íntegro.'],runtime_tokens=0)
    atomic_json(target,result)
    try:
        from PIL import Image
        model=state.pavement
        with model.lock:
            model.load();torch=model.torch
            with torch.inference_mode():
                vectors=model.model.get_text_features(**model.processor(text=[p for v in PROMPTS.values() for p in v],return_tensors='pt',padding=True));vectors=vectors/vectors.norm(dim=-1,keepdim=True)
                groups=[];offset=0
                for prompts in PROMPTS.values():
                    v=vectors[offset:offset+len(prompts)].mean(0);groups.append(v/v.norm());offset+=len(prompts)
                texts=torch.stack(groups)
        def embed(images):
            with model.lock,torch.inference_mode():
                pixels=model.processor(images=[Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)) for im in images],return_tensors='pt')['pixel_values']
                vectors=model.model.get_image_features(pixel_values=pixels)
                return vectors/vectors.norm(dim=-1,keepdim=True)
        regions={'wide':(.1,.22,.9,.87),'strip':(.3,.2,.7,.65),'upper':(.25,.05,.75,.45)}
        def patch(im,region='wide'):
            h,w=im.shape[:2];a,b,c,d=regions.get(region,regions['wide']);return im[int(b*h):int(d*h),int(a*w):int(c*w)]
        references=[];refimages=[]
        for file in sorted((state.root/'review-learning').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
            if len(references)>=48:break
            row=json.loads(file.read_text(encoding='utf-8'));req=row['review']
            if row['video']==source_id or req['kind']!='occurrence':continue
            label=req['category'] if req['status']=='confirmed' else 'normal'
            if label not in PROMPTS:continue
            try:
                src=state.floor.prepare(Path(row['source_path']))
                im=cv2.imdecode(np.fromfile(str(state.floor.frame(src['id'],req['seconds'])),np.uint8),cv2.IMREAD_COLOR)
                refimages.append(patch(im,req.get('region','wide')));references.append(dict(video=row['video'],label=label))
            except (OSError,ValueError):continue
        refvectors=torch.cat([embed(refimages[i:i+8]) for i in range(0,len(refimages),8)]) if refimages else None
        source=state.floor.detail(source_id);duration=source['video']['duration_seconds']
        times=np.linspace(.1,max(.1,duration-.1),min(180,max(2,math.ceil(duration/2))))
        result.update(sample_count=len(times),sampling_step_seconds=round(float(times[1]-times[0]),3),reference_count=len(references),reference_videos=sorted({r['video'] for r in references}),learning='Nearest visual references from other reviewed videos; no automatic neural retraining')
        candidates=[]
        for start in range(0,len(times),8):
            batch=times[start:start+8];images=[];metadata=[]
            for t in batch:
                im=cv2.imdecode(np.fromfile(str(state.floor.frame(source_id,float(t))),np.uint8),cv2.IMREAD_COLOR)
                for region in regions:images.append(patch(im,region));metadata.append((t,region))
            vectors=embed(images);scores=(vectors@texts.T).cpu().numpy()
            refs=(vectors@refvectors.T).cpu().numpy() if refvectors is not None else None
            for j,((t,region),im,score) in enumerate(zip(metadata,images,scores)):
                blur=float(cv2.Laplacian(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),cv2.CV_64F).var());c=select_candidate(dict(zip(PROMPTS,map(float,score))),blur)
                # Conservative reference reranking, excluding the video being analyzed.
                if refs is not None and blur>=12:
                    best=int(np.argmax(refs[j]));similarity=float(refs[j][best]);ref=references[best]
                    if similarity>=.90:
                        c=None if ref['label']=='normal' else dict(category=ref['label'],similarity=round(similarity,4),confidence='low',source='confirmed_local_reference',reference_video=ref['video'])
                if c:
                    t=round(float(t),3);c['region']=region
                    # Group temporally adjacent observations of the same candidate.
                    previous=next((x for x in reversed(candidates) if x['category']==c['category'] and t-x['last_seen_seconds']<=result['sampling_step_seconds']*1.6),None)
                    if previous:
                        previous['support_frames']+=int(t!=previous['last_seen_seconds']);previous['last_seen_seconds']=t
                        if c['similarity']>previous['similarity']:previous.update(c,seconds=t)
                    else:candidates.append(dict(c,id=f"{VERSION}-{start*len(regions)+j:04}",seconds=t,last_seen_seconds=t,support_frames=1,label=LABELS[c['category']],status='pending'))
            result.update(candidates=candidates,progress=round(min(1,(start+len(batch))/len(times)),3));atomic_json(target,result)
        from .junction_learning import scan_frames
        result['junction_learning']=scan_frames(state,source_id,times)
        result.update(status='complete',completed_at=time.time());atomic_json(target,result)
    except Exception as exc:
        result.update(status='failed',error=str(exc));atomic_json(target,result)
    return result

def start_scan(state,req):
    from .route_analysis import route_frame
    verified=route_frame(state,dict(execution_id=req.get('execution_id'),video=req.get('video'),seconds=0))
    return queue_scan(state,verified['video'],force=True)

def queue_scan(state,key,force=False):
    folder=state.root/'occurrence-scans';folder.mkdir(exist_ok=True);target=folder/(key+'.json')
    with state.lock:
        if target.exists() and not force:
            previous=json.loads(target.read_text(encoding='utf-8'))
            from .junction_learning import load_model
            model=load_model(state);revision=model['revision'] if model else None
            if (previous.get('junction_learning') or {}).get('model_revision')==revision and previous.get('status')=='complete' and previous.get('algorithm')==VERSION:return dict(status='complete',cache_hit=True)
        jobs=getattr(state,'occurrence_jobs',{});state.occurrence_jobs=jobs
        if key in jobs and not jobs[key].done():return dict(status='running')
        atomic_json(target,dict(status='queued',candidates=[],progress=0))
        jobs[key]=state.pool.submit(scan,state,key)
    return dict(status='queued')
