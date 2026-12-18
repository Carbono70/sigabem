"""Local, evidence-led pavement review and planar width measurement. No AI calls."""
import json,math,subprocess,threading
from pathlib import Path
import cv2,numpy as np,imageio_ffmpeg
from .video import probe,file_hash,atomic_json,CREATE_NO_WINDOW

MATERIALS={'unknown':'Não determinado','concrete':'Concreto contínuo','concrete_blocks':'Blocos/pavers de concreto','stone_setts':'Paralelepípedos de pedra','stone_mosaic':'Mosaico de pequenas pedras','asphalt':'Asfalto','other':'Outro','mixed':'Misto / transição'}
CONDITIONS={'cracks':'Fissuras','missing_material':'Perda de material / buraco','uneven':'Irregularidade aparente','open_joints':'Juntas abertas','vegetation':'Vegetação nas juntas','ponding':'Água acumulada','cover_drain':'Tampa / ralo / grelha','obstacle':'Obstáculo','repair':'Remendo','tactile_damage':'Dano nas placas táteis'}
def require(ok,msg):
    if not ok:raise ValueError(msg)

def width_measurement(points,tile_cm):
    require(type(tile_cm) in (int,float) and math.isfinite(tile_cm) and 5<=tile_cm<=100,'Informe o lado real da placa, entre 5 e 100 cm.')
    p=np.asarray(points,dtype=np.float64);require(p.shape==(6,2) and np.isfinite(p).all(),'Marque quatro cantos da mesma placa e duas bordas.')
    quad=p[:4].astype(np.float32);require(cv2.isContourConvex(quad) and abs(cv2.contourArea(quad))>=100,'Cantos devem formar uma placa convexa visível, em ordem.')
    require(min(np.linalg.norm(quad[(i+1)%4]-quad[i]) for i in range(4))>=8,'Placa muito pequena na imagem para medir.')
    target=np.array([[0,0],[tile_cm,0],[tile_cm,tile_cm],[0,tile_cm]],np.float32)
    def calculate(q):
        h=cv2.getPerspectiveTransform(q[:4].astype(np.float32),target)
        v=cv2.perspectiveTransform(q[4:].astype(np.float64).reshape(1,2,2),h)[0]
        return v
    v=calculate(p);require(np.isfinite(v).all(),'Perspectiva degenerada.')
    require(v[0,0]<=0 and v[1,0]>=tile_cm,'Marque a borda esquerda e depois a direita, abrangendo a placa.')
    require(abs(v[0,1]-v[1,1])<=tile_cm*.25,'As bordas devem estar na mesma seção transversal; refaça os pontos.')
    require(np.all(v[:,1]>=-tile_cm) and np.all(v[:,1]<=2*tile_cm),'Marque bordas próximas da placa de referência, não em outra profundidade.')
    width=float(v[1,0]-v[0,0]);require(tile_cm<=width<=1000,'Largura incompatível com a referência.')
    rng=np.random.default_rng(0);widths=[]
    for _ in range(100):
        vv=calculate(p+rng.uniform(-2,2,p.shape));w=vv[1,0]-vv[0,0]
        if np.isfinite(vv).all() and w>0:widths.append(float(w))
    return dict(method='manual_square_homography_v1',tile_cm=tile_cm,width_cm=round(width,1),left_margin_cm=round(float(-v[0,0]),1),right_margin_cm=round(float(v[1,0]-tile_cm),1),click_sensitivity_cm=[round(float(np.percentile(widths,x)),1) for x in (5,95)],points=p.tolist(),limitations='Estimativa no plano da placa. Faixa de sensibilidade a cliques ±2 px, não intervalo de confiança. Não inclui erro da dimensão informada, lente, desnível ou bordas ocultas.')

class FloorStore:
    def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
    def folder(self,key):
        require(isinstance(key,str) and len(key)==64 and all(c in '0123456789abcdef' for c in key),'Vídeo inválido.');return self.root/key
    def prepare(self,path):
        path=Path(path);key=file_hash(path);folder=self.folder(key);folder.mkdir(exist_ok=True)
        with self.lock:
            if not (folder/'source.json').exists():atomic_json(folder/'source.json',dict(id=key,video=probe(path),source_path=str(path.resolve())))
        return self.detail(key)
    def detail(self,key):
        folder=self.folder(key);s=json.loads((folder/'source.json').read_text(encoding='utf-8'));s.pop('source_path',None)
        s['review']=json.loads((folder/'review.json').read_text(encoding='utf-8')) if (folder/'review.json').exists() else dict(revision=0,observations=[])
        suggestions=sorted((folder/'suggestions').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        s['automatic']=json.loads(suggestions[0].read_text(encoding='utf-8')) if suggestions else None
        s.update(materials=MATERIALS,conditions=CONDITIONS);return s
    def frame(self,key,seconds):
        folder=self.folder(key);s=json.loads((folder/'source.json').read_text(encoding='utf-8'))
        require(type(seconds) in (int,float) and math.isfinite(seconds) and 0<=seconds<s['video']['duration_seconds'],'Instante fora do vídeo.')
        t=round(seconds,3);dest=folder/f'frame-{t:.3f}.jpg'
        with self.lock:
            if not dest.exists():
                vf='scale=960:960:force_original_aspect_ratio=decrease'
                if s['video']['hdr']:vf='zscale=t=linear:npl=100,format=gbrpf32le,tonemap=tonemap=hable:desat=0,zscale=p=bt709:t=bt709:m=bt709:r=tv,'+vf
                subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-loglevel','error','-ss',str(t),'-i',s['source_path'],'-frames:v','1','-vf',vf,'-y',str(dest)],check=True,capture_output=True,timeout=30,creationflags=CREATE_NO_WINDOW)
        return dest
    def save(self,key,req):
        with self.lock:
            data=self.detail(key);review=data['review'];require(req.get('revision')==review['revision'],'Revisão mudou; recarregue.')
            t=req.get('seconds');frame=self.frame(key,t);im=cv2.imdecode(np.frombuffer(frame.read_bytes(),dtype=np.uint8),cv2.IMREAD_COLOR);require(im is not None,'Quadro não decodificado.')
            material=req.get('material');adj=req.get('adjacent_material');wet=req.get('wetness');flags=req.get('conditions',[]);notes=req.get('notes','')
            require(material in MATERIALS and adj in MATERIALS,'Material inválido.');require(wet in ('unknown','dry','damp','wet'),'Umidade inválida.')
            require(isinstance(flags,list) and all(isinstance(f,str) and f in CONDITIONS for f in flags) and len(set(flags))==len(flags),'Condições inválidas.')
            require(isinstance(notes,str) and len(notes)<=4000,'Observação muito longa.')
            points=req.get('points',[]);measure=None
            if points:
                mode=req.get('measure_mode','width');require(mode in ('width','turn'),'Modo de medição inválido.')
                p=np.asarray(points,dtype=float);require(p.shape==((8 if mode=='turn' else 6),2) and np.isfinite(p).all() and np.all(p>=0) and np.all(p[:,0]<im.shape[1]) and np.all(p[:,1]<im.shape[0]),'Pontos fora do quadro.')
                if mode=='turn':
                    from .curve_geometry import turn_measurement
                    measure=turn_measurement(points)
                else:measure=width_measurement(points,req.get('tile_cm'))
            row=dict(seconds=t,frame=frame.name,frame_width=im.shape[1],frame_height=im.shape[0],material=material,adjacent_material=adj,wetness=wet,conditions=flags,notes=notes,measurement=measure,assessment_source='visual_review',not_normative_assessment=True)
            if 'automatic_review' in req:
                import re
                link=req['automatic_review'];require(isinstance(link,dict) and isinstance(link.get('prediction_id'),str) and re.fullmatch(r'[a-f0-9]{24}',link['prediction_id']),'Sugestão inválida.')
                prediction=json.loads((self.folder(key)/'suggestions'/(link['prediction_id']+'.json')).read_text(encoding='utf-8'))
                crop=next((c for c in prediction['crops'] if c['id']==link.get('crop_id')),None);require(crop is not None and t==crop['seconds'],'Quadro não corresponde à sugestão.')
                decision=link.get('decision');require(decision in ('confirmed','corrected','undetermined'),'Confirme, corrija ou deixe indeterminado.')
                require((decision=='confirmed' and material==crop['suggested_material'] and material!='unknown') or (decision=='corrected' and material!=crop['suggested_material'] and material!='unknown') or (decision=='undetermined' and material=='unknown'),'Decisão e material incompatíveis.')
                row['automatic_review']=dict(prediction_id=prediction['id'],crop_id=crop['id'],decision=decision,suggested_material=crop['suggested_material'],algorithm=prediction['algorithm'],model_revision=prediction['model_revision'],crop=crop['crop'],box=crop['box'])
                row['assessment_source']='human_review_of_local_model'
            review=dict(review,revision=review['revision']+1,observations=[*review['observations'],row]);atomic_json(self.folder(key)/'review.json',review);return self.detail(key)



    def save_overall(self,key,req):
        from datetime import datetime,timezone
        with self.lock:
            review=self.detail(key)['review']
            require(req.get('revision')==review['revision'],'Revisão mudou; recarregue.')
            material=req.get('material');adj=req.get('adjacent_material');wet=req.get('wetness')
            require(isinstance(material,str) and material in MATERIALS and isinstance(adj,str) and adj in MATERIALS,'Material inválido.')
            require(wet in ('unknown','dry','damp','wet','mixed'),'Umidade inválida.')
            coverage=req.get('coverage','unknown')
            require(coverage in ('unknown','partial','complete'),'Cobertura inválida.')
            texts={k:req.get(k,'') for k in ('variations','general_conditions','notes')}
            require(all(isinstance(v,str) and len(v)<=4000 for v in texts.values()),'Texto inválido ou muito longo.')
            row=dict(scope='whole_video',material=material,adjacent_material=adj,wetness=wet,coverage=coverage,**texts,assessment_source='human_video_review',not_normative_assessment=True,saved_at=datetime.now(timezone.utc).isoformat(),evidence_revision=review['revision'])
            updated=dict(review,revision=review['revision']+1,overall=row,overall_history=[*review.get('overall_history',[]),row])
            atomic_json(self.folder(key)/'review.json',updated)
            return self.detail(key)
