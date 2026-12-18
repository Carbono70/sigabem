"""Incremental local junction learner: visual descriptors + reviewed examples.
No network/model downloads. Predictions exclude every frame of the target video.
Human labels remain authoritative; learned outputs are only low-confidence candidates.
"""
import hashlib,json,math,time
from contextlib import nullcontext
from pathlib import Path
import cv2
import numpy as np
from .video import atomic_json

VERSION='junction-hog-knn-v1'

def descriptor(path):
    image=cv2.imdecode(np.fromfile(str(path),np.uint8),cv2.IMREAD_GRAYSCALE)
    if image is None:raise ValueError('Quadro de aprendizagem ilegível.')
    h,w=image.shape;image=image[int(h*.06):int(h*.82),int(w*.12):int(w*.88)]
    image=cv2.resize(image,(64,96));image=cv2.createCLAHE(2.,(4,4)).apply(image)
    gx=cv2.Sobel(image,cv2.CV_32F,1,0);gy=cv2.Sobel(image,cv2.CV_32F,0,1)
    magnitude,orientation=cv2.cartToPolar(gx,gy);bins=(orientation*8/(2*np.pi)).astype(int)%8
    values=[]
    for y in range(0,96,16):
        for x in range(0,64,16):
            hist=np.bincount(bins[y:y+16,x:x+16].ravel(),weights=magnitude[y:y+16,x:x+16].ravel(),minlength=8)
            values.extend(hist/(np.linalg.norm(hist)+1e-8))
    v=np.asarray(values,dtype=float);return (v/(np.linalg.norm(v)+1e-8)).tolist()

def reviewed_sources(state):
    catalog=state.filming.summary();missions={m['id']:m for m in catalog['missions']}
    for e in catalog['executions']:
        m=missions.get(e['mission_id'])
        if not m:continue
        for media in e['media']:
            r=e.get('geometry_reviews',{}).get(media['sha256'],{})
            if r.get('route_revision')==m.get('revision',0):yield e['id'],media['sha256'],state.uploads/media['upload'],r
    for file in (state.root/'route-reviews').glob('*.json'):
        try:
            data=json.loads(file.read_text(encoding='utf-8'));e=state.missions.detail('execution',file.stem);m=state.missions.detail('mission',e['evidence']['mission_id'])
            for media in e['media']:
                r=data.get('videos',{}).get(media['sha256'],{})
                if media['kind']=='video' and r.get('route_revision')==m.get('revision',0):
                    path,_=state.missions.media_file(e['id'],media['id']);yield e['id'],media['sha256'],path,r
        except (ValueError,FileNotFoundError,KeyError):continue

def sample_labels(state):
    negatives={}
    for file in (state.root/'review-learning').glob('*.json'):
        row=json.loads(file.read_text(encoding='utf-8'));req=row.get('review',{})
        if req.get('kind')=='decision' and req.get('decision')=='rejected' and req.get('rejected_seconds') is not None:
            negatives[(row['execution_id'],row['video'],req.get('validation_id'))]=req['rejected_seconds']
    samples=[]
    for execution,sha,path,r in reviewed_sources(state):
        if not path.exists():continue
        boundaries=r.get('boundaries',{})
        for index,b in boundaries.items():
            if r.get('decisions',{}).get('boundary-'+index)=='rejected':continue
            # An uncertain reported start is a landmark, not a junction label.
            if b.get('reference')=='reported_segment_start':continue
            turn=r.get('turns',{}).get(index)
            samples.append(dict(id=f'{execution}:{sha}:junction:{index}',video=sha,path=str(path),seconds=b['seconds'],label=1,angle=turn['measurement']['signed_turn_deg'] if turn else None))
        for ident,status in r.get('decisions',{}).items():
            key=(execution,sha,ident)
            if status=='rejected' and ident.startswith('boundary-') and key in negatives:samples.append(dict(id=f'{execution}:{sha}:rejected:{ident}',video=sha,path=str(path),seconds=negatives[key],label=0,angle=None))
        for index,segment in r.get('segments',{}).items():
            interval=segment.get('interval_seconds');i=int(index)
            if segment.get('assessment')!='reviewed' or not interval or interval[1]-interval[0]<6:continue
            a=r.get('start',{}).get('seconds') if i==0 else boundaries.get(str(i-1),{}).get('seconds')
            b=boundaries.get(str(i),{}).get('seconds',r.get('finish',{}).get('seconds'))
            if a is None or b is None or abs(a-interval[0])>.01 or abs(b-interval[1])>.01:continue
            samples.append(dict(id=f'{execution}:{sha}:interior:{index}',video=sha,path=str(path),seconds=(a+b)/2,label=0,angle=None))
    return sorted(samples,key=lambda s:s['id'])[-500:]

def predict(vector,examples,target_video):
    candidates=[e for e in examples if e['video']!=target_video]
    scored=sorted(((float(np.dot(vector,e['feature'])),e) for e in candidates),key=lambda pair:-pair[0])
    positives=[x for x in scored if x[1]['label']==1];negatives=[x for x in scored if x[1]['label']==0]
    result=dict(eligible_examples=len(candidates),positive_examples=len(positives),negative_examples=len(negatives),detected=False,confidence='insufficient',same_video_excluded=True)
    if not positives:return result
    best=positives[0][0];negative=negatives[0][0] if negatives else None
    result.update(similarity=round(best,4),margin=round(best-negative,4) if negative is not None else None,reference_ids=[e['id'] for _,e in positives[:3]])
    # Ranking can start from positive examples; independent detections require
    # contrasting reviewed examples, not mere resemblance to tactile paving.
    detected=len(positives)>=3 and len(negatives)>=2 and best>=.9 and best-negative>=.04
    result.update(detected=detected,confidence='low' if detected else 'insufficient')
    angle_refs=[(score,e) for score,e in positives if score>=.9 and e.get('angle_bias') is not None][:3]
    if len(angle_refs)>=3:
        biases=np.asarray([e['angle_bias'] for _,e in angle_refs]);center=float(np.median(biases))
        if np.max(np.abs(biases-center))<=12:result['angle_bias_deg']=round(center,2);result['angle_reference_ids']=[e['id'] for _,e in angle_refs]
    return result

def folder(state):
    p=state.root/'junction-learning';p.mkdir(exist_ok=True);return p

def status(state):
    with getattr(state,'lock',nullcontext()):
        p=folder(state)/'status.json'
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else dict(status='not_built',examples=0,positive_examples=0,negative_examples=0,source_videos=0)

def train(state):
    root=folder(state);cache=root/'features';cache.mkdir(exist_ok=True);examples=[];errors=[];sources={}
    for sample in sample_labels(state):
        try:
            sha=sample['video'];t=sample['seconds'];key=hashlib.sha256(f'{VERSION}:{sha}:{t:.3f}'.encode()).hexdigest();target=cache/(key+'.json')
            source=sources.get(sample['path'])
            if source is None:source=state.floor.prepare(Path(sample['path']));sources[sample['path']]=source
            frame=state.floor.frame(source['id'],t)
            if target.exists():feature=json.loads(target.read_text(encoding='utf-8'))
            else:feature=descriptor(frame);atomic_json(target,feature)
            example={k:v for k,v in sample.items() if k!='path'};example['feature']=feature
            if sample['angle'] is not None:
                from .video_turn import suggest_centerlines
                angle_cache=cache/(key+'-lines.json')
                if angle_cache.exists():lines=json.loads(angle_cache.read_text(encoding='utf-8'))
                else:lines=suggest_centerlines(frame);atomic_json(angle_cache,lines)
                if lines:example['angle_bias']=(sample['angle']-lines['projected_angle_deg']+180)%360-180
            examples.append(example)
        except (ValueError,OSError,RuntimeError) as exc:errors.append(dict(id=sample['id'],error=str(exc)))
    digest=hashlib.sha256(json.dumps(examples,sort_keys=True).encode()).hexdigest()[:16]
    # Leave-one-video-out audit. Do not report accuracy on the training video.
    checks=[]
    for e in examples:
        p=predict(e['feature'],examples,e['video'])
        if p['positive_examples']>=3 and p['negative_examples']>=2:checks.append((e['label'],p['detected']))
    audit=dict(evaluated=len(checks),true_positive=sum(y==1 and p for y,p in checks),false_positive=sum(y==0 and p for y,p in checks),false_negative=sum(y==1 and not p for y,p in checks),true_negative=sum(y==0 and not p for y,p in checks),method='leave_one_video_out')
    model=dict(version=VERSION,revision=digest,examples=examples,audit=audit,created_at=time.time(),runtime_tokens=0)
    versions=root/'versions';versions.mkdir(exist_ok=True);atomic_json(versions/(digest+'.json'),model);
    with getattr(state,'lock',nullcontext()):atomic_json(root/'model.json',model)
    summary=dict(status='ready' if examples else 'needs_examples',version=VERSION,revision=digest,examples=len(examples),positive_examples=sum(e['label']==1 for e in examples),negative_examples=sum(e['label']==0 for e in examples),source_videos=len({e['video'] for e in examples}),audit=audit,skipped=len(errors),errors=errors,runtime_tokens=0)
    with getattr(state,'lock',nullcontext()):atomic_json(root/'status.json',summary)
    return summary

def queue_training(state):
    with state.lock:
        state.junction_learning_dirty=True
        job=getattr(state,'junction_learning_job',None)
        if job is not None and not job.done():return dict(status='updating')
        previous=status(state);atomic_json(folder(state)/'status.json',dict(previous,status='updating'))
        def work():
            try:
                while True:
                    with state.lock:state.junction_learning_dirty=False
                    train(state)
                    with state.lock:
                        if not state.junction_learning_dirty:
                            state.junction_learning_job=None
                            break
            except Exception as exc:
                with state.lock:atomic_json(folder(state)/'status.json',dict(status='failed',error=str(exc)))
        state.junction_learning_job=state.pool.submit(work)
    return dict(status='updating')

def load_model(state):
    with getattr(state,'lock',nullcontext()):
        if status(state).get('status') not in ('ready','needs_examples'):return None
        p=folder(state)/'model.json';return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None

def propose_near(state,sha,seconds,duration):
    model=load_model(state)
    if not model:return dict(status=status(state)['status'],same_video_excluded=True)
    if not any(e['video']!=sha for e in model['examples']):return dict(status='insufficient',same_video_excluded=True,eligible_examples=0)
    candidates=[]
    for offset in (-1,-.5,0,.5,1):
        t=max(0,min(duration-.01,seconds+offset));p=predict(descriptor(state.floor.frame(sha,t)),model['examples'],sha)
        candidates.append(dict(p,seconds=round(t,3)))
    best=max(candidates,key=lambda c:(c.get('detected',False),c.get('similarity',-1),-abs(c['seconds']-seconds)))
    return dict(best,model_revision=model['revision'],status='candidate' if best['detected'] else 'insufficient',requires_confirmation=True)

def scan_frames(state,sha,times):
    model=load_model(state)
    if not model:return None
    candidates=[]
    eligible=predict([0.]*192,model['examples'],sha)
    scan_times=times if eligible['positive_examples']>=3 and eligible['negative_examples']>=2 else []
    for t in scan_times:
        p=predict(descriptor(state.floor.frame(sha,float(t))),model['examples'],sha)
        if p['detected']:
            c=dict(seconds=round(float(t),3),source='learned_junction',confidence='low',similarity=p['similarity'],reference_ids=p['reference_ids'])
            if candidates and c['seconds']-candidates[-1]['seconds']<3:
                if c['similarity']>candidates[-1]['similarity']:candidates[-1]=c
            else:candidates.append(c)
    result=dict(version=VERSION,model_revision=model['revision'],video=sha,candidates=candidates,same_video_excluded=True,sampled_frames=len(scan_times),requires_confirmation=True)
    scans=folder(state)/'scans';scans.mkdir(exist_ok=True);atomic_json(scans/(sha+'.json'),result);return result
