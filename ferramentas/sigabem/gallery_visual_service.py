"""Gallery visual jobs, reviewed examples and explicit privacy masks."""
import copy
import math
import threading
import uuid
from gallery_vision import CATEGORIES,VERSION,mask_signature,protected_image,protected_video,analyze,VisualClassifier

def example_embedding(gallery,engine,media,detection):
    import cv2
    from gallery_vision import load_image,detector,redact,active_masks,_privacy_lock
    d=media['data'];h=d['media_hash']
    if d['kind']=='photo':
        path,_=protected_image(gallery.root,gallery.store.media/h,h,d.get('privacy_masks',[]));image=load_image(path)
    else:
        cap=cv2.VideoCapture(str(gallery.store.media/h));cap.set(cv2.CAP_PROP_POS_MSEC,float(detection.get('seconds') or 0)*1000);ok,image=cap.read();cap.release()
        if not ok:return None
        with _privacy_lock:boxes=detector(gallery.root).detect(image)
        image=redact(image,boxes+active_masks(d.get('privacy_masks',[]),float(detection.get('seconds') or 0)))
    x,y,w,h=validate_box(detection['bbox']);height,width=image.shape[:2];crop=image[int(y*height):max(1,int((y+h)*height)),int(x*width):max(1,int((x+w)*width))]
    return engine.embed([crop])[0].cpu().tolist()

def validate_box(box):
    if not isinstance(box,list) or len(box)!=4 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in box):raise ValueError('Informe uma região retangular válida.')
    x,y,w,h=box
    if x<0 or y<0 or w<=0 or h<=0 or x+w>1.00001 or y+h>1.00001:raise ValueError('A região deve ficar dentro da imagem.')
    return box

def current_media(gallery,req):
    from server import Problem
    e=next((e for e in gallery.store.state(True)['entities'] if e['id']==req.get('media_id') and not e['deleted']),None)
    if not e or e['data'].get('type')!='media_repository':raise Problem('Mídia não encontrada.',404)
    if e['rev']!=req.get('expected_rev'):raise Problem('A mídia foi alterada. Recarregue antes de editar.',409)
    return e

def review(gallery,req):
    from gallery_service import now
    from server import Problem
    with gallery.store.lock:
        e=current_media(gallery,req);d=copy.deepcopy(e['data']);items=d.setdefault('visual',{}).setdefault('detections',[]);action=req.get('action');old=next((r for r in items if r['id']==req.get('detection_id')),None)
        if action in ('accept','reject'):
            if not old:raise Problem('Detecção inexistente.',404)
            old.update(status='confirmed' if action=='accept' else 'rejected',reviewed_at=now())
        elif action=='save':
            category=req.get('category')
            if category not in CATEGORIES:raise Problem('Categoria inválida.')
            box=validate_box(req.get('bbox'));seconds=req.get('seconds')
            if seconds is not None and (isinstance(seconds,bool) or not isinstance(seconds,(float,int)) or not math.isfinite(seconds) or seconds<0):raise Problem('Tempo inválido.')
            if d['kind']=='photo' and seconds is not None:raise Problem('Fotos não possuem tempo de vídeo.')
            value={'id':old['id'] if old else uuid.uuid4().hex,'category':category,'label':CATEGORIES[category]['name'],'bbox':box,'seconds':seconds,'source':'manual','region_type':'human_box','status':'confirmed','note':str(req.get('note',''))[:2000],'reviewed_at':now()}
            if category not in ('face','person') and old and old.get('embedding') and old.get('bbox')==box and old.get('seconds')==seconds:value['embedding']=old['embedding']
            if old:items.remove(old)
            items.append(value)
            if category=='face':
                end=req.get('end_s')
                if end is not None and (isinstance(end,bool) or not isinstance(end,(int,float)) or not math.isfinite(end) or seconds is None or end<seconds):raise Problem('Fim de borramento inválido.')
                d.setdefault('privacy_masks',[]).append({'id':uuid.uuid4().hex,'bbox':box,'start_s':seconds,'end_s':req.get('end_s'),'source':'human_face_box'})
                d['privacy_review']={'status':'pending'}
        else:raise Problem('Ação visual inválida.')
        gallery.repository.change([{**e,'expected_rev':e['rev'],'data':d}],'Galeria: revisar objeto visual e preservar exemplo local')
    return gallery.status()

def privacy(gallery,req):
    from server import Problem
    from gallery_service import now
    with gallery.store.lock:
        e=current_media(gallery,req);d=copy.deepcopy(e['data']);action=req.get('action')
        if action=='mask':
            box=validate_box(req.get('bbox'));start=req.get('start_s');end=req.get('end_s')
            for value in (start,end):
                if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0):raise Problem('Tempo de borramento inválido.')
            if end is not None and (start is None or end<start):raise Problem('Fim anterior ao início.')
            if d['kind']=='photo':start=end=None
            d.setdefault('privacy_masks',[]).append({'id':uuid.uuid4().hex,'bbox':box,'start_s':start,'end_s':end,'source':'manual'})
            d['privacy_review']={'status':'pending'}
        elif action=='remove_mask':
            d['privacy_masks']=[m for m in d.get('privacy_masks',[]) if m['id']!=req.get('mask_id')];d['privacy_review']={'status':'pending'}
        elif action=='reviewed':
            signature=VERSION+'-'+mask_signature(d.get('privacy_masks',[]))
            extension='.jpg' if d['kind']=='photo' else '.mp4'
            if not (gallery.root/'protegidos'/d['media_hash']/(signature+extension)).is_file():raise Problem('Gere a cópia com borramento antes de concluir a revisão.')
            d['privacy_review']={'status':'reviewed','signature':signature,'at':now(),'by':'Revisão humana'}
        else:raise Problem('Ação de privacidade inválida.')
        gallery.repository.change([{**e,'expected_rev':e['rev'],'data':d}],'Galeria: ajustar borramento e revisão de privacidade')
    return gallery.status()

def run(gallery,job,req):
    from gallery_service import now
    engine=VisualClassifier(gallery.root)
    try:
        state=gallery.store.state(True);items=[e for e in state['entities'] if not e['deleted'] and e['data'].get('type')=='media_repository' and (not req.get('media_ids') or e['id'] in req['media_ids']) and (not req.get('kind') or e['data']['kind']==req['kind'])]
        annotations=[]
        for e in (state['entities'] if job['action']=='visual' else []):
            for detection in e['data'].get('visual',{}).get('detections',[]):
                if detection.get('status') in ('confirmed','rejected') and detection.get('category') not in ('face','person'):
                    try:
                        embedding=detection.get('embedding') or example_embedding(gallery,engine,e,detection)
                        if embedding:annotations.append({**detection,'embedding':embedding,'media_hash':e['data']['media_hash']})
                    except (ValueError,OSError):pass
        job['total']=len(items);gallery.write_job(job)
        for original in items:
            if gallery.cancelled(job):break
            job['message']=('Analisando objetos em ' if job['action']=='visual' else 'Gerando cópia com borramento: ')+original['data']['name'];gallery.write_job(job)
            try:
                e=next(e for e in gallery.store.state()['entities'] if e['id']==original['id']);d=copy.deepcopy(e['data']);h=d['media_hash'];masks=d.get('privacy_masks',[])
                if job['action']=='visual':
                    result=analyze(gallery.root,gallery.store.media/h,h,d['kind'],masks,[a for a in annotations[-128:] if a['media_hash']!=h],step=float(req.get('sampling_step_s',4)),max_frames=int(req.get('max_frames',120)),classifier=engine)
                else:
                    def progress(seconds):
                        job['message']='Borrando quadro a quadro: '+d['name']+' · '+str(round(seconds))+' s';gallery.write_job(job)
                    _,result=(protected_image(gallery.root,gallery.store.media/h,h,masks) if d['kind']=='photo' else protected_video(gallery.root,gallery.store.media/h,h,masks,progress))
                with gallery.store.lock:
                    latest=next(entry for entry in gallery.store.state()['entities'] if entry['id']==original['id'])
                    # Edits during a job win; stale output remains only a cache.
                    if latest['rev']!=e['rev']:raise ValueError('Mídia editada durante a análise; dados humanos preservados. Execute novamente.')
                    if job['action']=='visual':
                        protected={r['id']:r for r in d.get('visual',{}).get('detections',[]) if r.get('status') in ('confirmed','rejected')};merged={r['id']:r for r in result['detections']};merged.update(protected);result['detections']=list(merged.values());d['visual']=result
                    else:d['privacy_output']=result
                    gallery.repository.change([{**e,'expected_rev':e['rev'],'data':d}], 'Galeria: '+('candidatos visuais locais' if job['action']=='visual' else 'cópia com rostos borrados'))
            except Exception as error:job['errors'].append({'item':original['data']['name'],'error':str(error)})
            job['done']+=1;gallery.write_job(job)
        job.update(status='cancelled' if gallery.cancelled(job) else 'completed',finished=now(),message='Análise visual concluída. Revise os objetos e a privacidade.' if job['action']=='visual' else 'Cópias com borramento geradas; revisão de privacidade pendente.')
    except Exception as error:job.update(status='failed',finished=now(),message=str(error))
    gallery.write_job(job)
