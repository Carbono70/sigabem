"""Offline CLIP suggestions. Scores are similarity, never calibrated accuracy.

No network, no remote code, no generative inference. Human reviews are neither
training data nor inputs to the prediction, and remain separate from results.
"""
import hashlib,json,os,threading,time
from pathlib import Path
import cv2
import numpy as np
from .vision import lane_features,read_image,save_image
from .video import atomic_json

ALGORITHM='clip-pavement-v2'
MODEL_REVISION='3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268'
MODEL_DIR=Path(__file__).resolve().parents[2]/'data/video-tatil/models/clip-vit-base-patch32'
PROMPTS={
 'concrete':['a close-up photo of a continuous poured concrete sidewalk surface','a wet worn concrete pavement with cracks and no paving blocks'],
 'concrete_blocks':['a close-up photo of rectangular concrete paving blocks with regular joints','a sidewalk made of interlocking cement pavers'],
 'stone_setts':['a close-up photo of a cobblestone pavement made of rough rectangular stone setts','a wet street paved with irregular granite cobblestones'],
 'stone_mosaic':['a close-up photo of a Portuguese mosaic sidewalk of small white and black stones','a sidewalk surface of small irregular mosaic stone pieces'],
 'asphalt':['a close-up photo of a continuous asphalt pavement surface','a wet worn asphalt road surface'],
 'tactile':['a close-up photo of tactile paving tiles with raised parallel bars','a tactile warning paving tile covered with raised dots'],
 'vegetation':['a close-up photo of grass and soil','a garden lawn with green grass and fallen leaves'],
 'obstruction':['a reflective puddle of water hiding the ground','a metal manhole cover or drain grate','a photo of a building wall, vehicles or sky instead of pavement'],
}
MATERIAL_KEYS={'concrete','concrete_blocks','stone_setts','stone_mosaic','asphalt'}
LIMITATIONS=['Sugestão experimental, sujeita a confirmação; similaridade não é probabilidade de acerto.',
 'Recortes próximos da faixa são candidatos automáticos: confira se mostram o piso em que as placas estão inseridas.',
 'Água, sombras, desgaste, tampas e enquadramento podem confundir os materiais. O vídeo é amostrado; mudanças curtas podem não aparecer.',
 'Não identifica a composição física do material nem certifica conformidade.']


def choose(scores,blur):
    ordered=sorted(scores.items(),key=lambda item:item[1],reverse=True);key,best=ordered[0];margin=best-ordered[1][1]
    reason=None
    if blur<18:reason='Quadro com pouca nitidez/textura.'
    elif key not in MATERIAL_KEYS:reason='Recorte parece conter relevo tátil, vegetação ou obstrução.'
    elif best<.20 or margin<.012:reason='Materiais com semelhança visual; classificação inconclusiva.'
    return dict(suggested_material='unknown' if reason else key,top_candidate=key,signal='insufficient' if reason else 'moderate' if margin>=.035 else 'weak',reason=reason,similarity=round(best,4),margin=round(margin,4),alternatives=[dict(material=k,similarity=round(v,4)) for k,v in ordered[:3]])


def crop_regions(image):
    h,w=image.shape[:2];lane=lane_features(image);found=lane['support']>=.08
    cx=lane['cx'] if found else w*.5
    half=max(w*.10,min(w*.23,lane['width']*h/1024*.65)) if found else w*.17
    y0,y1=int(h*.40),int(h*.78);regions=[]
    for side,start,end in [('left',max(w*.04,cx-half-w*.24),cx-half),('right',cx+half,min(w*.96,cx+half+w*.24))]:
        x0,x1=max(0,int(start)),min(w,int(end))
        if x1-x0<max(35,w*.07):continue
        regions.append(dict(side=side,box=[x0,y0,x1,y1],scope='near_detected_strip' if found else 'candidate_ground_unverified'))
    return regions


class PavementClassifier:
    def __init__(self,model_dir=MODEL_DIR):self.model_dir=Path(model_dir);self.lock=threading.RLock();self.model=None;self.ready=False
    def load(self):
        if self.ready:return
        if not (self.model_dir/'installation.json').is_file():raise ValueError('Modelo local não instalado. Execute tools/install_pavement_model.py antes de analisar.')
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
        import torch
        from transformers import CLIPModel,CLIPProcessor
        torch.set_num_threads(min(4,os.cpu_count() or 1))
        self.torch=torch
        self.processor=CLIPProcessor.from_pretrained(str(self.model_dir),local_files_only=True,use_fast=False)
        self.model=CLIPModel.from_pretrained(str(self.model_dir),local_files_only=True,use_safetensors=False,weights_only=True).eval()
        texts=[p for values in PROMPTS.values() for p in values]
        with torch.inference_mode():
            features=self.model.get_text_features(**self.processor(text=texts,return_tensors='pt',padding=True))
            features=features/features.norm(dim=-1,keepdim=True)
            groups=[];offset=0
            for values in PROMPTS.values():
                v=features[offset:offset+len(values)].mean(0);groups.append(v/v.norm());offset+=len(values)
            self.text_features=torch.stack(groups)
            self.references=[];self.reference_features=None
            catalog=self.model_dir.parent/'pavement-references/catalog.json'
            if catalog.exists():
                from PIL import Image
                self.references=json.loads(catalog.read_text(encoding='utf-8'))['examples']
                images=[]
                for r in self.references:
                    path=catalog.parent/r['file']
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=r['sha256']:raise ValueError('Referência visual local danificada.')
                    with Image.open(path) as im:images.append(im.convert('RGB'))
                v=self.model.get_image_features(pixel_values=self.processor(images=images,return_tensors='pt')['pixel_values'])
                self.reference_features=v/v.norm(dim=-1,keepdim=True)
            self.ready=True
    def predict(self,images):
        from PIL import Image
        with self.lock:
            self.load();torch=self.torch
            with torch.inference_mode():
                pixels=self.processor(images=[Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)) for im in images],return_tensors='pt')['pixel_values']
                vectors=self.model.get_image_features(pixel_values=pixels);vectors=vectors/vectors.norm(dim=-1,keepdim=True)
                scores=(vectors@self.text_features.T).cpu().numpy()
                reference_scores=(vectors@self.reference_features.T).cpu().numpy() if self.reference_features is not None else None
            results=[]
            for i,(row,im) in enumerate(zip(scores,images)):
                blur=float(cv2.Laplacian(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),cv2.CV_64F).var());r=choose(dict(zip(PROMPTS,map(float,row))),blur)
                if reference_scores is not None:
                    best={k:max(float(v) for v,ref in zip(reference_scores[i],self.references) if ref['material']==k) for k in {ref['material'] for ref in self.references}}
                    ranked=sorted(best,key=best.get,reverse=True);candidate=ranked[0];margin=best[candidate]-best[ranked[1]]
                    special=r['top_candidate'] not in MATERIAL_KEYS and r['margin']>=.01
                    if blur>=18 and not special and best[candidate]>=.78 and margin>=.025:
                        r.update(suggested_material=candidate,signal='moderate' if margin>=.06 else 'weak',reason=None,reference_support=dict(material=candidate,similarity=round(best[candidate],4),margin=round(margin,4),label_source='provisional_visual_catalog'))
                results.append(r)
            return results
    def analyze(self,store,key,samples=12,progress=lambda *args:None):
        if type(samples) is not int or not 4<=samples<=24:raise ValueError('Amostragem deve ter entre 4 e 24 quadros.')
        source=store.detail(key);duration=source['video']['duration_seconds'];fps=source['video'].get('fps') or 25
        end=max(duration*.04,min(duration*.96,duration-2/max(1,fps)))
        config=dict(algorithm=ALGORITHM,model_revision=MODEL_REVISION,video_sha256=key,samples=samples,prompts=PROMPTS)
        if end<duration*.96:config['sampling_end_seconds']=end
        catalog=self.model_dir.parent/'pavement-references/catalog.json'
        config['reference_catalog_sha256']=hashlib.sha256(catalog.read_bytes()).hexdigest() if catalog.exists() else None
        ident=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()[:24]
        folder=store.folder(key)/'suggestions';folder.mkdir(exist_ok=True);target=folder/(ident+'.json')
        with self.lock:
            if target.exists():return json.loads(target.read_text(encoding='utf-8'))
            started=time.monotonic();source=store.detail(key);duration=source['video']['duration_seconds'];rows=[]
            progress('Carregando modelo visual local',0)
            self.load()
            for i,t in enumerate(np.linspace(duration*.04,end,samples)):
                t=round(float(t),3);im=read_image(store.frame(key,t));regions=crop_regions(im)
                patches=[im[y0:y1,x0:x1] for x0,y0,x1,y1 in [r['box'] for r in regions]]
                predictions=self.predict(patches) if patches else []
                for j,(r,prediction,patch) in enumerate(zip(regions,predictions,patches)):
                    name=f'{ident}-{i:02}-{j}.jpg';save_image(folder/name,patch)
                    rows.append(dict(id=f'{i}-{j}',seconds=t,frame_size=[im.shape[1],im.shape[0]],crop=name,**r,**prediction))
                progress('Identificando pavimento nos quadros', (i+1)/samples)
            counts={k:sum(r['suggested_material']==k for r in rows) for k in MATERIAL_KEYS}
            usable=sum(counts.values());ranked=sorted(counts,key=counts.get,reverse=True)
            main=ranked[0] if usable>=max(3,len(rows)//3) and counts[ranked[0]]/usable>=.65 else 'mixed' if usable>=4 and counts[ranked[1]]>=2 else 'unknown'
            result=dict(id=ident,**config,engine='CLIP ViT-B/32 CPU local + referências visuais provisórias',requires_confirmation=True,suggested_material=main,counts=counts,uncertain_crops=len(rows)-usable,crops=rows,limitations=LIMITATIONS+['Catálogo inicial interpretado visualmente pelo assistente; os exemplos não são confirmações do usuário nem ensaio físico dos materiais.'],processing_seconds=round(time.monotonic()-started,2),sampled_duration_seconds=duration,review_source_used=False,reference_source_videos=sorted({r['video_sha256'] for r in getattr(self,'references',[])}))
            atomic_json(target,result);return result
