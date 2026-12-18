"""Retrospective video-only missions; no fabricated field-app execution or telemetry."""
import json,re,threading,uuid
from pathlib import Path
from mission_exchange import now,encode,digest,require
from .video import probe,atomic_json


class FilmingStore:
    def __init__(self,root,uploads):
        self.root=Path(root);self.root.mkdir(exist_ok=True);self.uploads=Path(uploads);self.lock=threading.RLock();self.file=self.root/'catalog.json'
    def summary(self):
        with self.lock:return json.loads(self.file.read_text(encoding='utf-8')) if self.file.exists() else dict(missions=[],executions=[])
    def save_mission(self,req):
        title=req.get('title','').strip();kind=req.get('route_kind');base=req.get('base',{})
        require(0<len(title)<=160 and kind in ('segment','trajectory','circuit'),'Informe título e tipo de percurso.')
        require(isinstance(base,dict) and base.get('id') and base.get('project_id'),'Selecione uma base.')
        reference=req.get('external_reference')
        require(reference is None or isinstance(reference,str) and 0<len(reference)<=120,'Referência inválida.')
        with self.lock:
            data=self.summary()
            old=next((m for m in data['missions'] if reference and m.get('external_reference')==reference),None)
            if old:
                require(old['title']==title and old['route_kind']==kind and old['project_id']==base['project_id'],'Referência já usada por missão diferente.')
                return old
            m=dict(id=str(uuid.uuid4()),title=title,route_kind=kind,external_reference=reference,project_id=base['project_id'],base_id=base['id'],map_revision=base['map_revision'],created_at=now(),origin='retrospective_agreement',capture_mode='video_only',segment_assignment='pending',expected_media=['video'],sensors_required=False,closure='to_verify' if kind=='circuit' else 'not_requested')
            m['visits']=self.validate_visits(req.get('visits',[]),base);m['segment_assignment']='defined' if m['visits'] else 'pending';m['revision']=0
            data['missions'].append(m);atomic_json(self.file,data);return m
    def receive(self,key,req):
        uploads=req.get('uploads');require(isinstance(uploads,list) and 1<=len(uploads)<=50,'Selecione de 1 a 50 vídeos, na ordem da filmagem.')
        require(len(set(uploads))==len(uploads),'Vídeo repetido na mesma execução.')
        note=req.get('note','');date=req.get('capture_date') or None
        require(isinstance(note,str) and len(note)<=4000,'Observação inválida.')
        if date:
            from datetime import date as Date
            require(isinstance(date,str),'Data inválida.');Date.fromisoformat(date)
        media=[]
        for upload in uploads:
            require(isinstance(upload,str) and re.fullmatch(r'[a-f0-9]{64}\.(mov|mp4|m4v|avi|webm|mkv)',upload),'Vídeo inválido.')
            path=self.uploads/upload;require(path.is_file(),'Envie o vídeo primeiro.')
            meta=probe(path);info=path.with_name(path.name+'.json')
            name=json.loads(info.read_text(encoding='utf-8')).get('name',upload) if info.exists() else upload
            media.append(dict(upload=upload,sha256=upload.split('.')[0],name=name,metadata=meta))
        with self.lock:
            data=self.summary();m=next((m for m in data['missions'] if m['id']==key),None);require(m is not None,'Missão não encontrada.')
            old=next((e for e in data['executions'] if e['mission_id']==key and [v['sha256'] for v in e['media']]==[v['sha256'] for v in media]),None)
            if old:
                require(old['note']==note and old['capture_date_reported']==date,'Estes vídeos já foram recebidos com outro contexto. Consulte a execução existente.')
                return old
            e=dict(id=str(uuid.uuid4()),mission_id=key,received_at=now(),origin='video_import',capture_date_reported=date,note=note,media=media,coverage='unknown',closure_confirmed=None,telemetry=None,decision='pending',analyses=[])
            data['executions'].append(e);atomic_json(self.file,data);return e
    def detail(self,key):
        data=self.summary();e=next((e for e in data['executions'] if e['id']==key),None);require(e is not None,'Execução não encontrada.')
        return e,next(m for m in data['missions'] if m['id']==e['mission_id'])
    def attach(self,key,binding,result):
        with self.lock:
            data=self.summary();e=next(e for e in data['executions'] if e['id']==key)
            row=dict(run_id=result['run_id'],segment_id=binding['segment_id'],segment_revision=binding['segment_revision'],base_id=binding['base_id'],upload=binding['upload'],interval_ms=binding['interval_ms'],tile_cm=binding['tile_cm'],counts=result['counts'],created_at=now(),status='needs_review',scope='whole_mission' if binding['segment_id'] is None else 'segment_interval')
            if not any(a['run_id']==row['run_id'] and a['segment_id']==row['segment_id'] for a in e['analyses']):
                e['analyses'].append(row);e['decision']='pending';e['revision']=e.get('revision',0)+1;atomic_json(self.file,data)
            return e
    def review(self,key,req):
        require(req.get('decision') in ('accepted','recollect','rejected'),'Decisão inválida.')
        require(req.get('coverage') in ('full','partial','unknown'),'Cobertura inválida.')
        require(req.get('closure_confirmed') is None or type(req['closure_confirmed']) is bool,'Fechamento inválido.')
        require(isinstance(req.get('coordinator'),str) and 0<len(req['coordinator'].strip())<=100,'Informe o coordenador.')
        require(isinstance(req.get('note',''),str) and len(req.get('note',''))<=4000,'Nota inválida.')
        with self.lock:
            data=self.summary();e=next((e for e in data['executions'] if e['id']==key),None);require(e is not None,'Execução não encontrada.')
            require(req.get('revision')==e.get('revision',0),'Execução mudou. Recarregue a página antes de revisar.')
            row={k:req.get(k) for k in ('decision','coverage','closure_confirmed','coordinator','note')};row.update(created_at=now(),analysis_run_ids=[a['run_id'] for a in e['analyses']])
            e.setdefault('reviews',[]).append(row);e.update({k:row[k] for k in ('decision','coverage','closure_confirmed')});e['revision']=e.get('revision',0)+1;atomic_json(self.file,data);return e

    @staticmethod
    def validate_visits(visits,base):
        require(isinstance(visits,list) and len(visits)<=1000,'Percurso inválido.')
        lookup={s['id']:s for s in base.get('segments',[])};out=[]
        for v in visits:
            require(isinstance(v,dict) and v.get('segment_id') in lookup and v.get('direction') in ('A-B','B-A'),'Segmento ou sentido inválido.')
            require(lookup[v['segment_id']]['attributes'].get('piso_tatil') is True,'Escolha segmentos com piso tátil.')
            out.append(dict(segment_id=v['segment_id'],direction=v['direction']))
        return out

    def update_route(self,key,req,base):
        visits=self.validate_visits(req.get('visits'),base)
        with self.lock:
            data=self.summary();m=next((m for m in data['missions'] if m['id']==key),None);require(m is not None,'Missão não encontrada.')
            require(m['base_id']==base['id'] and req.get('revision')==m.get('revision',0),'Missão mudou; recarregue.')
            m.setdefault('route_history',[]).append(dict(visits=m.get('visits',[]),revision=m.get('revision',0)))
            m.update(visits=visits,segment_assignment='defined' if visits else 'pending',revision=m.get('revision',0)+1,route_source=req.get('source','operator'))
            atomic_json(self.file,data);return m

    def geometry_review(self,key,req):
        with self.lock:
            data=self.summary();e=next((e for e in data['executions'] if e['id']==key),None);require(e is not None,'Execução não encontrada.')
            require(req.get('revision')==e.get('revision',0),'Execução mudou; recarregue.')
            media=next((v for v in e['media'] if v['sha256']==req.get('video')),None);require(media is not None,'Vídeo não encontrado.')
            mission=next(m for m in data['missions'] if m['id']==e['mission_id'])
            from .geometry_evidence import apply_review
            from copy import deepcopy
            previous=e.get('geometry_reviews',{}).get(media['sha256'],{})
            history=deepcopy(previous)
            r=apply_review(previous,req,media['metadata']['duration_seconds'],len(mission.get('visits',[])),mission.get('revision',0))
            e.setdefault('geometry_reviews',{})[media['sha256']]=r
            e.setdefault('geometry_history',[]).append(dict(video=media['sha256'],previous=history,at=now()))
            e['revision']=e.get('revision',0)+1;atomic_json(self.file,data);return e
