"""Durable local bulk run: privacy videos, visual photos/videos, integrity report."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import urllib.request
from gallery_vision import VERSION,mask_signature,atomic_json

def now():return datetime.now(timezone.utc).isoformat()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workspace',type=Path,required=True);args=parser.parse_args()
    workspace=args.workspace.resolve();root=workspace/'dados/repositorio-midias';folder=root/'lote-visual-completo';folder.mkdir(exist_ok=True)
    report_path=folder/'progresso.json';baseline_path=folder/'originais.json';database=workspace/'dados/editor/project.sqlite3'
    def entities():
        with sqlite3.connect(database) as db:return [{'id':r[0],'kind':r[1],'data':json.loads(r[2])} for r in db.execute('SELECT id,kind,data FROM entities WHERE deleted=0')]
    current=entities();media=[e for e in current if e['data'].get('type')=='media_repository']
    if not baseline_path.exists():
        originals=[]
        for e in media:
            h=e['data']['media_hash'];path=workspace/'dados/editor/media'/h;stat=path.stat();originals.append({'id':e['id'],'hash':h,'name':e['data']['name'],'kind':e['data']['kind'],'bytes':stat.st_size,'mtime_ns':stat.st_mtime_ns})
        atomic_json(baseline_path,{'at':now(),'originals':originals,'map_photos':[e for e in current if e['kind']=='photo']})
    report=json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {'started':now(),'phases':[]}
    def write(**changes):report.update(changes,updated=now());atomic_json(report_path,report)
    def api(route,payload=None):
        data=json.dumps(payload).encode() if payload is not None else None
        headers={'Content-Type':'application/json'}
        if payload is not None:headers['X-Local-Token']=json.load(urllib.request.urlopen('http://127.0.0.1:8792/api/state',timeout=120))['token']
        request=urllib.request.Request('http://127.0.0.1:8792/api/'+route,data=data,headers=headers)
        with urllib.request.urlopen(request,timeout=180) as response:return json.load(response)
    def job_status(id):
        with sqlite3.connect(root/'gallery-jobs.sqlite3') as db:row=db.execute('SELECT payload FROM jobs WHERE id=?',(id,)).fetchone()
        return json.loads(row[0]) if row else None
    plans=[('privacy','video'),('visual','photo'),('visual','video')]
    write(status='running',total_media=len(media),photos=sum(e['data']['kind']=='photo' for e in media),videos=sum(e['data']['kind']=='video' for e in media))
    try:
        for index,(action,kind) in enumerate(plans):
            phase=next((p for p in report['phases'] if p['index']==index),None)
            if phase and phase.get('status')=='completed':continue
            if phase and phase.get('job_id'):job=job_status(phase['job_id'])
            else:job=None
            if not job or job['status'] in ('interrupted','failed'):
                job=api('gallery/jobs',{'action':action,'kind':kind,'sampling_step_s':4,'max_frames':120})
                phase={'index':index,'action':action,'kind':kind,'job_id':job['id'],'status':'running'}
                report['phases']=[p for p in report['phases'] if p['index']!=index]+[phase]
            while job and job['status']=='running':
                phase.update(status=job['status'],done=job['done'],total=job['total'],message=job['message'],errors=job['errors']);write(current_phase=index)
                time.sleep(15);job=job_status(job['id'])
            if not job:raise RuntimeError('Registro de trabalho ausente.')
            phase.update(status=job['status'],done=job['done'],total=job['total'],message=job['message'],errors=job['errors']);write(current_phase=index)
            if job['status']=='cancelled':write(status='cancelled');return
            if job['status']!='completed':raise RuntimeError(job['message'])
        write(status='verifying',message='Verificando hashes dos originais e cópias de vídeo.')
        baseline=json.loads(baseline_path.read_text(encoding='utf-8'));mismatches=[]
        for item in baseline['originals']:
            path=workspace/'dados/editor/media'/item['hash']
            if not path.is_file():mismatches.append({'name':item['name'],'reason':'missing'});continue
            with path.open('rb') as source:actual=hashlib.file_digest(source,'sha256').hexdigest()
            if actual!=item['hash']:mismatches.append({'name':item['name'],'reason':'hash_mismatch'})
        import cv2
        fresh=entities();visual=0;detections=0;protected=0;video_errors=[]
        for e in fresh:
            d=e['data']
            if d.get('type')!='media_repository':continue
            if d.get('visual',{}).get('algorithm')==VERSION:visual+=1;detections+=len(d['visual']['detections'])
            if d['kind']!='video':continue
            signature=VERSION+'-'+mask_signature(d.get('privacy_masks',[]));path=root/'protegidos'/d['media_hash']/(signature+'.mp4')
            if not path.is_file():video_errors.append({'name':d['name'],'reason':'missing_current_copy'});continue
            cap=cv2.VideoCapture(str(path));ok,_=cap.read();frames=cap.get(cv2.CAP_PROP_FRAME_COUNT);cap.release()
            metadata=path.with_name(signature+'-video.json')
            details=json.loads(metadata.read_text(encoding='utf-8')) if metadata.exists() else {}
            if not ok or frames<1 or details.get('frames_processed',0)<frames or not details.get('every_output_frame_processed'):video_errors.append({'name':d['name'],'reason':'invalid_copy'})
            else:protected+=1
        errors=[error for p in report['phases'] for error in p.get('errors',[])];map_unchanged=baseline['map_photos']==[e for e in fresh if e['kind']=='photo']
        write(status='completed' if not (errors or mismatches or video_errors) and visual==len(media) and protected==report['videos'] else 'completed_with_errors',finished=now(),visual_media=visual,suggestions=detections,protected_videos=protected,originals_verified=len(baseline['originals'])-len(mismatches),original_errors=mismatches,video_errors=video_errors,map_photos_unchanged=map_unchanged,message='Lote concluído; sugestões e privacidade pendentes de revisão.')
    except Exception as error:write(status='failed',message=str(error));raise

if __name__=='__main__':main()
