"""Gallery management, durable local jobs and human-reviewed reference editing."""
import copy
import json
import math
from pathlib import Path
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from gallery_classifier import catalogue, detect, merge_references, feedback_update, model, MODEL_ID
from media_repository import Repository
from gallery_import import import_zip

def now():return datetime.now(timezone.utc).isoformat()

class Gallery:
    def __init__(self,store):
        self.store=store;self.repository=Repository(store);self.root=self.repository.root
        self.job_path=self.root/'gallery-jobs.sqlite3';self.lock=threading.RLock()
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,status TEXT,payload TEXT)')
            for id,payload in db.execute("SELECT id,payload FROM jobs WHERE status='running'").fetchall():
                d=json.loads(payload);d.update(status='interrupted',message='Interrompido ao reiniciar. Execute novamente para retomar os itens pendentes.')
                db.execute('UPDATE jobs SET status=?,payload=? WHERE id=?',('interrupted',json.dumps(d),id))

    def connect(self):
        from server import ClosingConnection
        return sqlite3.connect(self.job_path,timeout=30,factory=ClosingConnection)

    def jobs(self):
        with self.connect() as db:return [json.loads(r[0]) for r in db.execute('SELECT payload FROM jobs ORDER BY rowid DESC LIMIT 30')]

    def write_job(self,job):
        with self.connect() as db:
            prior=db.execute('SELECT payload FROM jobs WHERE id=?',(job['id'],)).fetchone()
            if prior and json.loads(prior[0]).get('cancel_requested'):job['cancel_requested']=True
            db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?,?)',(job['id'],job['status'],json.dumps(job,ensure_ascii=False)))

    def status(self):
        state=self.store.state(True);targets=catalogue(state);target_ids={t['id'] for t in targets};entity,learned=model(state)
        items=self.repository.list()['items'];references=[]
        for e in items:
            for r in e['data'].get('references',[]):
                references.append({**r,'media_id':e['id'],'media_name':e['data']['name'],'media_kind':e['data']['kind'],'media_rev':e['rev'],'target_available':r['target_id'] in target_ids})
        from gallery_vision import CATEGORIES
        return {'targets':targets,'references':references,'classifier':learned,'classifier_rev':entity['rev'] if entity else 0,'visual_categories':[{'id':k,'name':v['name']} for k,v in CATEGORIES.items()],
                'jobs':self.jobs(),'inbox':[{'name':p.name,'bytes':p.stat().st_size} for p in (self.root/'fotos/entrada').glob('*.zip')],
                'engine':{'name':'Whisper small · CPU/int8','installed':(self.root/'modelos/whisper/model.bin').is_file(),'mode':'local','network_required':False},
                'summary':{'media':len(items),'photos':sum(e['data']['kind']=='photo' for e in items),'videos':sum(e['data']['kind']=='video' for e in items),'suggestions':sum(r['status']=='suggested' for r in references),'confirmed':sum(r['status']=='confirmed' for r in references)},
                'imports':[json.loads(p.read_text(encoding='utf-8')) for p in sorted((self.root/'importacoes').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:15]] if (self.root/'importacoes').exists() else []}

    def reference(self,req):
        from server import Problem
        with self.store.lock:
            state=self.store.state(True);e=next((e for e in state['entities'] if e['id']==req.get('media_id') and not e['deleted']),None)
            if not e or e['data'].get('type')!='media_repository':raise Problem('Mídia inexistente.',404)
            if e['rev']!=req.get('expected_rev'):raise Problem('A mídia mudou. Recarregue para revisar.',409)
            d=copy.deepcopy(e['data']);refs=d.setdefault('references',[])
            old=next((r for r in refs if r['id']==req.get('reference_id')),None);action=req.get('action','save')
            if action not in ('save','accept','reject','remove'):raise Problem('Ação de referência inválida.')
            if action!='save' and not old:raise Problem('Referência inexistente.',404)
            changes=[]
            if action=='save':
                target=next((t for t in catalogue(state) if t['id']==req.get('target_id')),None)
                if not target:raise Problem('Escolha um item atual do mapa.')
                start=req.get('start_s');end=req.get('end_s')
                for value in (start,end):
                    if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0):raise Problem('Tempo inválido.')
                if end is not None and (start is None or end<start):raise Problem('O fim deve vir depois do início.')
                duration=d.get('transcription',{}).get('duration_s')
                if duration and start is not None and start>duration+1:raise Problem('O início ultrapassa a duração do vídeo.')
                if d['kind']=='photo' and (start is not None or end is not None):raise Problem('Referências de fotos não possuem tempo de vídeo.')
                r={'id':old['id'] if old else str(uuid.uuid4()),'target_id':target['id'],'target_name':target['name'],'target_kind':target['kind'],'start_s':start,'end_s':end,'quote':str(req.get('quote',''))[:3000],'note':str(req.get('note',''))[:3000],'matched_phrase':str(req.get('learn_phrase','')).strip()[:300],'origin':'manual','status':'confirmed','updated':now()}
                if old:refs.remove(old)
                refs.append(r)
                if req.get('learn_phrase'):changes.append(feedback_update(state,r,True,req['learn_phrase']))
            else:
                prior=old['status'];old['status']='confirmed' if action=='accept' else 'rejected';old['updated']=now()
                # Rejected references are tombstones so automatic runs cannot restore them.
                if prior!=old['status'] and old.get('matched_phrase'):changes.append(feedback_update(state,old,action=='accept'))
            changes.insert(0,{**e,'expected_rev':e['rev'],'data':d})
            self.repository.change(changes,'Galeria: revisar referência e aprendizado local')
            return self.status()

    def classifier(self,req):
        from server import Problem
        with self.store.lock:
            state=self.store.state(True);entity,data=model(state)
            if req.get('expected_rev')!=(entity['rev'] if entity else 0):raise Problem('O classificador mudou. Recarregue.',409)
            valid={t['id'] for t in catalogue(state)}
            if 'enabled' in req:
                if not isinstance(req['enabled'],bool):raise Problem('Estado inválido.')
                data['enabled']=req['enabled']
            if 'disabled_targets' in req:
                ids=req['disabled_targets']
                if not isinstance(ids,list) or any(t not in valid for t in ids):raise Problem('Alvo inválido.')
                data['disabled_targets']=ids
            if req.get('action')=='alias':
                phrase=str(req.get('phrase','')).strip()
                if req.get('target_id') not in valid or len(phrase)<2 or len(phrase)>300:raise Problem('Informe expressão e item do mapa válidos.')
                data.setdefault('aliases',[]).append({'id':str(uuid.uuid4()),'target_id':req['target_id'],'phrase':phrase,'enabled':True,'source':'manual'})
            if req.get('action')=='remove_alias':data['aliases']=[a for a in data.get('aliases',[]) if a['id']!=req.get('alias_id')]
            self.repository.change([{'id':MODEL_ID,'kind':'source','layer_id':None,'expected_rev':entity['rev'] if entity else 0,'data':data}],'Galeria: configurar classificador local')
            if not data.get('enabled',True):
                for job in self.jobs():
                    if job['status']=='running':job['cancel_requested']=True;self.write_job(job)
            return self.status()

    def index_item(self,id):
        with self.store.lock:
            state=self.store.state(True);e=next(e for e in state['entities'] if e['id']==id and not e['deleted'])
            if not model(state)[1].get('enabled',True):return
            d=copy.deepcopy(e['data']);d['references']=merge_references(d.get('references',[]),detect(e,state));d['classifier_indexed_at']=now()
            if d!=e['data']:self.repository.change([{**e,'expected_rev':e['rev'],'data':d}],'Galeria: indexar menções locais com tempos')

    def index_batch(self,ids):
        with self.store.lock:
            state=self.store.state(True);byid={e['id']:e for e in state['entities'] if not e['deleted']};changes=[]
            if not model(state)[1].get('enabled',True):return
            for id in ids:
                e=byid.get(id)
                if not e:continue
                d=copy.deepcopy(e['data']);d['references']=merge_references(d.get('references',[]),detect(e,state));d['classifier_indexed_at']=now()
                changes.append({**e,'expected_rev':e['rev'],'data':d})
            self.repository.change(changes,'Galeria: indexar referências de áudio e GPS em lote')

    def start(self,req):
        from server import Problem
        action=req.get('action','classify')
        if action not in ('import','scan','classify','reindex','pipeline','visual','privacy'):raise Problem('Trabalho inválido.')
        if action=='visual' and (not 1<=float(req.get('sampling_step_s',4))<=3600 or not 1<=int(req.get('max_frames',120))<=500):raise Problem('Amostragem visual inválida.')
        with self.lock:
            if any(j['status']=='running' for j in self.jobs()):raise Problem('Já existe um trabalho em andamento.',409)
            _,settings=model(self.store.state(True))
            if action in ('classify','reindex','pipeline') and not settings.get('enabled',True):raise Problem('Ative o classificador antes de executar.')
            job={'id':str(uuid.uuid4()),'action':action,'status':'running','started':now(),'done':0,'total':0,'message':'Preparando trabalho local…','errors':[],'results':[]}
            self.write_job(job);threading.Thread(target=self.run,args=(job,req),daemon=True).start()
            return job

    def cancel(self,req):
        from server import Problem
        with self.connect() as db:
            row=db.execute('SELECT payload FROM jobs WHERE id=?',(req.get('id'),)).fetchone()
        if not row:raise Problem('Trabalho inexistente.',404)
        job=json.loads(row[0]);job['cancel_requested']=True;self.write_job(job)
        return job

    def cancelled(self,job):
        with self.connect() as db:r=db.execute('SELECT payload FROM jobs WHERE id=?',(job['id'],)).fetchone()
        return json.loads(r[0]).get('cancel_requested',False) if r else False

    def run(self,job,req):
        if job['action'] in ('visual','privacy'):
            from gallery_visual_service import run
            return run(self,job,req)
        try:
            action=job['action']
            if action in ('import','pipeline'):
                archives=list((self.root/'fotos/entrada').glob('*.zip'));job['total']=len(archives)
                for p in archives:
                    if self.cancelled(job):break
                    job['message']='Separando e verificando '+p.name;self.write_job(job)
                    try:
                        report=import_zip(p,self.root);job['results'].append({'archive':p.name,'files':len(report['files']),'deleted':report['deleted']})
                    except Exception as error:job['errors'].append({'item':p.name,'error':str(error)})
                    job['done']+=1;self.write_job(job)
            if action in ('import','pipeline','scan') and not self.cancelled(job):
                job['message']='Catalogando arquivos e metadados…';self.write_job(job)
                result=self.repository.scan();job['imported']=result['imported'];job['errors']+=result['errors']
            if action in ('classify','pipeline','reindex') and not self.cancelled(job):
                items=[e for e in self.repository.list()['items'] if (e['data']['kind']=='video' or action=='reindex') and (not req.get('media_ids') or e['id'] in req['media_ids'])]
                job.update(total=len(items),done=0)
                if action=='reindex':
                    items.sort(key=lambda e:e['data']['kind']!='video')
                    for offset in range(0,len(items),100):
                        if self.cancelled(job):break
                        batch=items[offset:offset+100];job['message']='Indexando áudio e GPS · lote '+str(offset//100+1);self.write_job(job)
                        self.index_batch([e['id'] for e in batch]);job['done']+=len(batch);self.write_job(job)
                for item in ([] if action=='reindex' else items):
                    if self.cancelled(job):break
                    job['message']='Analisando '+item['data']['name'];self.write_job(job)
                    try:
                        if item['data']['kind']=='video' and action!='reindex' and (req.get('force') or item['data'].get('transcription',{}).get('status') not in ('transcribed','no_audio','no_speech')):
                            self.repository.transcribe({'id':item['id'],'expected_rev':item['rev']})
                        self.index_item(item['id'])
                    except Exception as error:job['errors'].append({'item':item['data']['name'],'error':str(error)})
                    job['done']+=1;self.write_job(job)
            job.update(status='cancelled' if self.cancelled(job) else 'completed',finished=now(),message='Trabalho concluído. Revise as referências.' if not self.cancelled(job) else 'Cancelado entre arquivos; resultados concluídos preservados.')
        except Exception as error:job.update(status='failed',finished=now(),message=str(error))
        self.write_job(job)
