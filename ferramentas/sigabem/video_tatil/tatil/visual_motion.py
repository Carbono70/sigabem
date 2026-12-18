"""Short calibrated planar optical tracking. Metric camera displacement, not path length.
No learned monocular scale or map dimensions are used. Stop instead of filling lost track.
"""
import math,time,hashlib,json
import cv2
import numpy as np
from .surrounding_floor import require
from .video import atomic_json

def integrate_frames(frames,times,corners,tile_cm):
    quad=np.asarray(corners,np.float32)
    require(quad.shape==(4,2) and np.isfinite(quad).all() and cv2.isContourConvex(quad) and abs(cv2.contourArea(quad))>=100,'Marque uma placa quadrada inteira com quatro cantos em ordem.')
    target=np.array([[0,0],[tile_cm/100,0],[tile_cm/100,tile_cm/100],[0,tile_cm/100]],np.float32)
    transform=cv2.getPerspectiveTransform(quad,target);previous=frames[0];height,width=previous.shape
    require(np.all(quad>=0) and np.all(quad[:,0]<width) and np.all(quad[:,1]<height),'Referência fora da imagem.')
    anchor=quad.mean(axis=0).reshape(1,1,2);previous_position=cv2.perspectiveTransform(anchor,transform)[0,0];total=0.;samples=[];reason=None
    for gray,t,prev_t in zip(frames[1:],times[1:],times[:-1]):
        mask=np.zeros_like(previous);mask[int(height*.18):int(height*.85),int(width*.12):int(width*.88)]=255
        points=cv2.goodFeaturesToTrack(previous,250,.015,8,mask=mask)
        if points is None or len(points)<20:reason='Poucos pontos visíveis no pavimento';break
        tracked,status,_=cv2.calcOpticalFlowPyrLK(previous,gray,points,None,winSize=(25,25),maxLevel=3)
        if tracked is None or status is None:reason='Rastreamento indisponível';break
        back,back_status,_=cv2.calcOpticalFlowPyrLK(gray,previous,tracked,None,winSize=(25,25),maxLevel=3)
        if back is None or back_status is None:reason='Verificação reversa indisponível';break
        good=(status.ravel()==1)&(back_status.ravel()==1)&(np.linalg.norm(points-back,axis=2).ravel()<1.5)
        a=points[good];b=tracked[good]
        if len(a)<18:reason='Rastreamento insuficiente';break
        homography,inliers=cv2.findHomography(a,b,cv2.RANSAC,2.5)
        if homography is None or inliers.mean()<.7 or inliers.sum()<15:reason='Movimento sem plano estável (curva, obstrução ou balanço)';break
        try:updated=transform@np.linalg.inv(homography)
        except np.linalg.LinAlgError:reason='Transformação instável';break
        position=cv2.perspectiveTransform(anchor,updated)[0,0];delta=float(np.linalg.norm(position-previous_position));dt=float(t-prev_t)
        if not np.isfinite(delta) or delta/dt>2.5:reason='Deslocamento incompatível ou escala instável';break
        total+=delta;samples.append(dict(seconds=round(float(t),3),distance_m=round(total,4),speed_m_s=round(delta/dt,3),inlier_ratio=round(float(inliers.mean()),3)))
        previous=gray;transform=updated;previous_position=position
    covered=float(times[len(samples)]-times[0])
    return dict(method='calibrated_planar_tracking_v1',distance_m=round(total,3),covered_seconds=round(covered,3),mean_speed_m_s=round(total/covered,3) if covered else None,samples=samples,complete=len(samples)==len(times)-1,reason=reason,confidence='experimental',quantity='camera_ground_projection_displacement',runtime_tokens=0,limitations=['Não mede automaticamente o eixo do caminho tátil.','Requer chão aproximadamente plano e referência quadrada correta.','Rotação e inclinação do aparelho podem introduzir deslocamento aparente.','Sem extrapolação quando o rastreamento falha; validar com trena.'])

def measure(state,req):
    from .route_analysis import route_frame
    start=req.get('seconds');end=req.get('end_seconds');tile=req.get('tile_cm')
    require(type(start) in (int,float) and type(end) in (int,float) and math.isfinite(start) and math.isfinite(end) and 0<end-start<=15,'Escolha intervalo de até 15 segundos.')
    require(type(tile) in (int,float) and math.isfinite(tile) and 5<=tile<=100,'Dimensão de placa inválida.')
    source=route_frame(state,dict(execution_id=req.get('execution_id'),video=req.get('video'),seconds=start))
    detail=state.floor.detail(source['video']);require(end<detail['video']['duration_seconds'],'Fim fora do vídeo.')
    times=np.linspace(start,end,max(2,math.ceil((end-start)*4)+1));frames=[cv2.imdecode(np.fromfile(str(state.floor.frame(source['video'],float(t))),np.uint8),cv2.IMREAD_GRAYSCALE) for t in times]
    result=integrate_frames(frames,times,req.get('corners'),tile);result.update(video=source['video'],review_epoch=source.get('review_epoch'),execution_id=req['execution_id'],start_seconds=start,end_seconds=end,tile_cm=tile,corners=req['corners'],created_at=time.time())
    folder=state.root/'visual-motion';folder.mkdir(exist_ok=True);key=hashlib.sha256(json.dumps(req,sort_keys=True).encode()).hexdigest()[:20];atomic_json(folder/(key+'.json'),result);return result


def attach_measurements(state,video,execution_id=None):
    sha=video['video']['sha256'];epoch=video['geometry_review'].get('review_epoch');measurements=[]
    for file in (state.root/'visual-motion').glob('*.json'):
        r=json.loads(file.read_text(encoding='utf-8'))
        if r['video']==sha and r.get('review_epoch')==epoch and (execution_id is None or r['execution_id']==execution_id):measurements.append(r)
    video['visual_motion']=measurements
    for row in video['rows']:
        a,b=row['interval_seconds'];observed=[r for r in measurements if r['start_seconds']>=a and r['end_seconds']<=b]
        row['length_evidence']=dict(count_estimate_m=row['estimated_length_m'],visual_intervals=observed,proposed_length_m=row['estimated_length_m'],visual_quantity='camera_ground_projection_displacement',gap_policy='unknown_without_reliable_visual_tracking',limitations=['Intervalos visuais podem se sobrepor; não somar.','Deslocamento da câmera não substitui automaticamente comprimento do eixo.'])
    return video
