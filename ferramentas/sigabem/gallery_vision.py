"""Offline visual candidates and face-redacted derivatives. Originals are immutable."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
VERSION='gallery-vision-v1'
CATEGORIES={
 'curb_ramp':{'name':'Rebaixamento de calçada','prompts':['a photograph of a curb cut wheelchair ramp connecting a sidewalk to a street','a lowered sidewalk curb for wheelchair access']},
 'ramp':{'name':'Rampa de situação / circulação','prompts':['a photograph of an inclined pedestrian access ramp with handrails','a sloping concrete ramp connecting different ground levels']},
 'tactile':{'name':'Piso tátil','prompts':['a photograph of tactile paving with raised parallel guiding bars','a photograph of tactile warning paving tiles with raised round dots']},
 'identification_sign':{'name':'Placa de identificação','prompts':['a photograph of a building identification sign with its name written on a plaque','a campus wayfinding sign with building names and directional arrows']},
 'utility_cover':{'name':'Tampa de inspeção','prompts':['a photograph of a rectangular concrete utility access cover on a sidewalk','a photograph of a metal manhole cover set in pavement']},
 'drain':{'name':'Bueiro / grelha de drenagem','prompts':['a photograph of a storm drain grate with open slots in a sidewalk','a stormwater inlet opening in a street curb']},
 'crosswalk':{'name':'Faixa de pedestre','prompts':['a photograph of a zebra pedestrian crossing with white painted stripes on a road','white pedestrian crosswalk markings on asphalt']},
 'person':{'name':'Pessoa','prompts':['a photograph of a person walking on a sidewalk','a photograph of people standing outdoors']},
 'face':{'name':'Rosto · privacidade','prompts':[]},
}
NEGATIVE=['a photograph of an ordinary sidewalk with no special objects','a photograph of vegetation trees and grass','a photograph of a wall sky or empty building facade','a close up photograph of shoes or blurred pavement']
_privacy_lock=threading.RLock()
_faces={}

def media_settings(store,media_hash):
    from server import Problem
    if len(media_hash)!=64 or any(c not in '0123456789abcdef' for c in media_hash) or not (store.media/media_hash).is_file():raise Problem('Mídia não encontrada.',404)
    with store.connect() as db:
        row=db.execute("SELECT data FROM entities WHERE deleted=0 AND json_extract(data,'$.type')='media_repository' AND json_extract(data,'$.media_hash')=? LIMIT 1",(media_hash,)).fetchone()
    return json.loads(row['data']) if row else {}

def safe_image_for_store(store,media_hash):
    d=media_settings(store,media_hash)
    return protected_image(store.root.parent/'repositorio-midias',store.media/media_hash,media_hash,d.get('privacy_masks',[]))[0]

def safe_video_for_store(store,media_hash):
    from server import Problem
    d=media_settings(store,media_hash);signature=VERSION+'-'+mask_signature(d.get('privacy_masks',[]));path=store.root.parent/'repositorio-midias/protegidos'/media_hash/(signature+'.mp4')
    if not path.is_file():raise Problem('Gere a cópia com rostos borrados para exibir este vídeo.',409)
    return path

def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,path)

def load_image(path):
    import numpy as np
    from PIL import Image,ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:pass
    with Image.open(path) as image:return np.asarray(ImageOps.exif_transpose(image).convert('RGB'))[:,:,::-1].copy()

def clip_box(box):
    x,y,w,h=map(float,box);x1=max(0.,min(1.,x));y1=max(0.,min(1.,y));x2=max(x1,min(1.,x+w));y2=max(y1,min(1.,y+h))
    return [x1,y1,x2-x1,y2-y1]

def redact(image,boxes):
    import cv2
    result=image.copy();height,width=result.shape[:2]
    for box in boxes:
        x,y,w,h=clip_box(box);a,b=int(x*width),int(y*height);c,d=min(width,math.ceil((x+w)*width)),min(height,math.ceil((y+h)*height))
        if c<=a or d<=b:continue
        # Aggressive mosaic followed by blur; no face features are retained as examples.
        small=cv2.resize(result[b:d,a:c],(max(1,min(6,(c-a)//16)),max(1,min(6,(d-b)//16))),interpolation=cv2.INTER_AREA)
        result[b:d,a:c]=cv2.GaussianBlur(cv2.resize(small,(c-a,d-b),interpolation=cv2.INTER_NEAREST),(31,31),0)
    return result

class FaceDetector:
    def __init__(self,root):
        import cv2
        model=Path(root)/'modelos/visual/face_detection_yunet_2023mar.onnx'
        if not model.is_file():raise RuntimeError('Detector local de rostos ausente. Não foi gerada uma prévia sem proteção.')
        self.detector=cv2.FaceDetectorYN.create(str(model),'',(640,640),.55,.3,5000)
        self.haar=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_profileface.xml')
        self.front=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')

    def detect(self,image):
        import cv2
        height,width=image.shape[:2];scale=min(1.,1280/max(height,width));small=cv2.resize(image,(max(32,int(width*scale)),max(32,int(height*scale))))
        sh,sw=small.shape[:2];self.detector.setInputSize((sw,sh));_,rows=self.detector.detect(small);boxes=[]
        if rows is not None:
            for r in rows:
                x,y,w,h=map(float,r[:4]);boxes.append(clip_box([(x-w*.22)/sw,(y-h*.30)/sh,w*1.44/sw,h*1.6/sh]))
        # Complementary frontal/profile cascades, including mirrored profiles.
        gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
        for cascade,mirrored in ((self.front,False),(self.haar,False),(self.haar,True)):
            source=cv2.flip(gray,1) if mirrored else gray
            for x,y,w,h in cascade.detectMultiScale(source,scaleFactor=1.15,minNeighbors=4,minSize=(20,20)):
                if mirrored:x=sw-x-w
                box=clip_box([(x-w*.22)/sw,(y-h*.3)/sh,w*1.44/sw,h*1.6/sh])
                if not any(abs(box[0]-b[0])+abs(box[1]-b[1])<.03 and abs(box[2]-b[2])<.04 for b in boxes):boxes.append(box)
        return boxes

def detector(root):
    key=str(Path(root).resolve())
    if key not in _faces:_faces[key]=FaceDetector(root)
    return _faces[key]

def mask_signature(masks):return hashlib.sha256(json.dumps(masks,sort_keys=True).encode()).hexdigest()[:12]

def protected_image(root,path,media_hash,masks=None):
    import cv2
    masks=masks or [];folder=Path(root)/'protegidos'/media_hash;signature=VERSION+'-'+mask_signature(masks)
    target=folder/(signature+'.jpg');report=folder/(signature+'.json')
    with _privacy_lock:
        if target.is_file() and report.is_file():return target,json.loads(report.read_text(encoding='utf-8'))
        image=load_image(path);height,width=image.shape[:2]
        # Work at a useful viewing resolution while retaining the immutable original.
        if max(height,width)>2200:image=cv2.resize(image,(int(width*2200/max(height,width)),int(height*2200/max(height,width))))
        boxes=detector(root).detect(image);manual=[m['bbox'] for m in masks];protected=redact(image,boxes+manual)
        folder.mkdir(parents=True,exist_ok=True);temp=folder/(signature+'.'+uuid.uuid4().hex+'.jpg')
        if not cv2.imwrite(str(temp),protected,[cv2.IMWRITE_JPEG_QUALITY,91]):raise RuntimeError('Falha ao gravar cópia protegida.')
        os.replace(temp,target);result={'algorithm':VERSION,'status':'generated','review_status':'pending','faces':boxes,'manual_masks':masks,'original_preserved':True,'requires_review':True,'limitations':['A detecção automática pode perder rostos pequenos, encobertos ou de perfil. Revise antes de compartilhar.']}
        atomic_json(report,result);return target,result

def active_masks(masks,seconds):return [m['bbox'] for m in masks if (m.get('start_s') is None or seconds>=m['start_s']) and (m.get('end_s') is None or seconds<=m['end_s'])]

def protected_video(root,path,media_hash,masks=None,progress=None):
    """All displayed output frames are redacted; object sampling is separate."""
    import cv2
    import numpy as np
    import imageio_ffmpeg
    masks=masks or [];folder=Path(root)/'protegidos'/media_hash;folder.mkdir(parents=True,exist_ok=True)
    signature=VERSION+'-'+mask_signature(masks);target=folder/(signature+'.mp4');report=folder/(signature+'-video.json')
    if target.is_file() and report.is_file():return target,json.loads(report.read_text(encoding='utf-8'))
    cap=cv2.VideoCapture(str(path));ok,first=cap.read();cap.release()
    if not ok:raise RuntimeError('Não foi possível ler o vídeo.')
    height,width=first.shape[:2];factor=min(1.,960/max(width,height));width=max(2,int(width*factor)//2*2);height=max(2,int(height*factor)//2*2);fps=12
    executable=imageio_ffmpeg.get_ffmpeg_exe();flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    temp=folder/(signature+'.'+uuid.uuid4().hex+'.mp4');logpath=folder/(signature+'-ffmpeg.log')
    with logpath.open('wb') as log:
        decode=subprocess.Popen([executable,'-v','error','-i',str(path),'-vf',f'fps={fps},scale={width}:{height}','-f','rawvideo','-pix_fmt','bgr24','pipe:1'],stdout=subprocess.PIPE,stderr=log,creationflags=flags)
        encode=subprocess.Popen([executable,'-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{width}x{height}','-r',str(fps),'-i','pipe:0','-i',str(path),'-map','0:v','-map','1:a?','-c:v','libx264','-preset','veryfast','-crf','23','-c:a','aac','-map_metadata','-1','-movflags','+faststart','-shortest',str(temp)],stdin=subprocess.PIPE,stderr=log,creationflags=flags)
        frames=0;faces=0;size=width*height*3
        try:
            while True:
                payload=bytearray()
                while len(payload)<size:
                    chunk=decode.stdout.read(size-len(payload))
                    if not chunk:break
                    payload.extend(chunk)
                if not payload:break
                if len(payload)!=size:raise RuntimeError('Quadro de vídeo incompleto.')
                image=np.frombuffer(payload,np.uint8).reshape(height,width,3)
                with _privacy_lock:boxes=detector(root).detect(image)
                faces+=len(boxes);image=redact(image,boxes+active_masks(masks,frames/fps));encode.stdin.write(image.tobytes());frames+=1
                if progress and frames%120==0:progress(frames/fps)
            encode.stdin.close()
            if decode.wait() or encode.wait() or not frames:raise RuntimeError('Falha na geração do vídeo protegido. Veja '+str(logpath))
            os.replace(temp,target)
        finally:
            for process in (decode,encode):
                if process.poll() is None:process.terminate();process.wait()
            decode.stdout.close()
            if not encode.stdin.closed:encode.stdin.close()
            if temp.exists():temp.unlink()
    result={'algorithm':VERSION,'status':'generated','review_status':'pending','output_fps':fps,'frames_processed':frames,'face_observations':faces,'manual_masks':masks,'original_preserved':True,'every_output_frame_processed':True,'requires_review':True,'limitations':['Cópia de exibição a 12 fps, até 960 pixels. Revisão humana de privacidade continua necessária.']}
    atomic_json(report,result);return target,result

class VisualClassifier:
    def __init__(self,root):self.root=Path(root);self.loaded=False
    def load(self):
        if self.loaded:return
        import torch
        from transformers import CLIPModel,CLIPProcessor
        torch.set_num_threads(min(6,os.cpu_count() or 2));self.torch=torch
        model=Path(__file__).resolve().parents[1]/'modelos-vistoria/clip-vit-base-patch32'
        self.processor=CLIPProcessor.from_pretrained(str(model),local_files_only=True,use_fast=False)
        self.model=CLIPModel.from_pretrained(str(model),local_files_only=True,use_safetensors=False,weights_only=True).eval()
        self.keys=[k for k,v in CATEGORIES.items() if v['prompts']]+['background']
        groups=[CATEGORIES[k]['prompts'] for k in self.keys[:-1]]+[NEGATIVE]
        with torch.inference_mode():
            v=self.model.get_text_features(**self.processor(text=[p for g in groups for p in g],return_tensors='pt',padding=True));v=v/v.norm(dim=-1,keepdim=True);rows=[];offset=0
            for prompts in groups:
                row=v[offset:offset+len(prompts)].mean(0);rows.append(row/row.norm());offset+=len(prompts)
            self.texts=torch.stack(rows)
        self.loaded=True
    def embed(self,images):
        import cv2
        from PIL import Image
        self.load()
        with self.torch.inference_mode():
            pixels=self.processor(images=[Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)) for im in images],return_tensors='pt')['pixel_values']
            v=self.model.get_image_features(pixel_values=pixels);return v/v.norm(dim=-1,keepdim=True)

    def classify(self,image,seconds=None,examples=None):
        import cv2
        import numpy as np
        boxes=[[0,0,1,1],[0,.35,1,.65],[0,0,.5,.55],[.5,0,.5,.55],[0,.45,.5,.55],[.5,.45,.5,.55]]
        height,width=image.shape[:2];crops=[image[int(y*height):max(int((y+h)*height),1),int(x*width):max(int((x+w)*width),1)] for x,y,w,h in boxes]
        vectors=self.embed(crops);scores=(vectors@self.texts.T).cpu().numpy();result=[]
        for index,score in enumerate(scores):
            order=np.argsort(score)[::-1];key=self.keys[order[0]];best=float(score[order[0]]);margin=best-float(score[order[1]]);source='clip_text_candidate'
            if examples:
                eligible=[e for e in examples if e.get('embedding') and len(e['embedding'])==vectors.shape[-1]]
                if eligible:
                    similarities=np.array([float(np.dot(vectors[index].cpu().numpy(),e['embedding'])) for e in eligible]);n=int(np.argmax(similarities))
                    if similarities[n]>=.90:
                        example=eligible[n];key=example['category'] if example['status']=='confirmed' else 'background';source='human_visual_example';best=float(similarities[n]);margin=0
            if key=='background' or best<.23 or (source=='clip_text_candidate' and margin<.012):continue
            result.append({'id':uuid.uuid4().hex,'category':key,'label':CATEGORIES[key]['name'],'bbox':boxes[index],'seconds':seconds,'similarity':round(best,4),'margin':round(margin,4),'source':source,'region_type':'candidate_crop','status':'suggested','embedding':vectors[index].cpu().tolist() if key not in ('person','face') else None})
        # Person boxes complement region classification; no identity or face recognition.
        if min(height,width)>=128:
            hog=cv2.HOGDescriptor();hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector());scale=min(1.,640/max(height,width));small=cv2.resize(image,(int(width*scale),int(height*scale)))
            if small.shape[0]>=128 and small.shape[1]>=64:
                people,weights=hog.detectMultiScale(small,winStride=(8,8),padding=(8,8),scale=1.08)
                for (x,y,w,h),weight in zip(people,weights):result.append({'id':uuid.uuid4().hex,'category':'person','label':'Pessoa','bbox':clip_box([x/small.shape[1],y/small.shape[0],w/small.shape[1],h/small.shape[0]]),'seconds':seconds,'detector_score':round(float(weight),4),'source':'opencv_hog_person','region_type':'detected_box','status':'suggested'})
        return result

def analyze(root,path,media_hash,kind,masks=None,examples=None,step=4,max_frames=120,classifier=None):
    import cv2
    classifier=classifier or VisualClassifier(root);detections=[];sampled_images=[]
    if kind=='photo':
        safe,privacy=protected_image(root,path,media_hash,masks);image=load_image(safe);detections=classifier.classify(image,examples=examples)
        for box in privacy['faces']:detections.append({'id':uuid.uuid4().hex,'category':'face','label':CATEGORIES['face']['name'],'bbox':box,'seconds':None,'source':'local_face_detectors','region_type':'detected_box','status':'suggested','redaction_applied':True})
        sampled=1;interval=None;duration=None
    else:
        cap=cv2.VideoCapture(str(path));fps=cap.get(cv2.CAP_PROP_FPS);count=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        duration=count/fps if fps>0 and count>0 else 0
        if not math.isfinite(duration) or duration<=0:
            # Browser-recorded WebM can decode correctly while reporting an invalid
            # frame count. The full protected derivative has a normalized timeline.
            cap.release();normalized,_=protected_video(root,path,media_hash,masks)
            cap=cv2.VideoCapture(str(normalized));fps=cap.get(cv2.CAP_PROP_FPS);count=cap.get(cv2.CAP_PROP_FRAME_COUNT)
            duration=count/fps if fps>0 and count>0 else 0
        if not math.isfinite(duration) or duration<=0:cap.release();raise RuntimeError('Duração do vídeo indisponível.')
        interval=max(step,duration/max(1,max_frames-1));times=[min(duration-.05,i*interval) for i in range(min(max_frames,max(1,math.ceil(duration/interval))))]
        folder=Path(root)/'visual-frames'/media_hash;folder.mkdir(parents=True,exist_ok=True);sampled=0
        try:
            for seconds in times:
                cap.set(cv2.CAP_PROP_POS_MSEC,seconds*1000);ok,image=cap.read()
                if not ok:continue
                with _privacy_lock:faces=detector(root).detect(image)
                image=redact(image,faces+active_masks(masks or [],seconds));safe=folder/(f'{seconds:.3f}.jpg');cv2.imwrite(str(safe),image)
                sampled_images.append({'seconds':round(seconds,3),'frame_file':safe.name})
                current=classifier.classify(image,round(seconds,3),examples)
                for box in faces:current.append({'id':uuid.uuid4().hex,'category':'face','label':CATEGORIES['face']['name'],'bbox':box,'seconds':round(seconds,3),'source':'local_face_detectors','region_type':'detected_box','status':'suggested','redaction_applied':True})
                for d in current:d['frame_file']=safe.name
                detections+=current;sampled+=1
        finally:cap.release()
        if not sampled:raise RuntimeError('Nenhum quadro legível para análise visual.')
        privacy={'status':'sampled_only','review_status':'pending','requires_full_video_processing':True,'requires_review':True}
    for d in detections:d['id']=str(uuid.uuid5(uuid.NAMESPACE_URL,media_hash+'|'+d['category']+'|'+str(d.get('seconds'))+'|'+str([round(v,4) for v in d['bbox']])+'|'+d['source']))
    return {'algorithm':VERSION,'privacy_masks_signature':mask_signature(masks or []),'engine':'CLIP ViT-B/32 + OpenCV YuNet/Haar/HOG · local','detections':detections,'privacy':privacy,'sampled_images':sampled_images,'sampled_frames':sampled,'sampling_step_s':interval,'duration_s':duration,'runtime_tokens':0,'limitations':['Regiões CLIP são candidatas, não caixas precisas de objetos. Similaridade não é probabilidade.','Objetos pequenos ou breves podem não aparecer na amostragem.','Não certifica acessibilidade ou anonimização; confirme os resultados.']}
