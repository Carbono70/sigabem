"""Immutable automatic baselines and human/automatic comparison. No external services."""
import json,secrets,time
from .video import atomic_json

def ensure_baseline(state,execution,mission,media,req):
    root=state.root/'review-baselines';root.mkdir(exist_ok=True)
    key=execution+'-'+media['sha256'];pointer=root/(key+'.json')
    if req.get('kind')!='reset_review' and pointer.exists():return
    from .route_analysis import build_report,analyze_route
    report=build_report(state,mission['id']);v=next(v for e in report['executions'] if e['execution']['id']==execution for v in e['videos'] if v['video']['sha256']==media['sha256'])
    run=state.load(v['run_id'])[0] if v.get('run_id') else None
    automatic=analyze_route(report['legs'],run,v['video'],{},None)
    epoch=secrets.token_hex(8);data=dict(epoch=epoch,created_at=time.time(),route_revision=mission.get('revision',0),video=media['sha256'],execution=execution,run_id=v.get('run_id'),boundaries=automatic['boundary_assignment'],rows=automatic['rows'],occurrences=v.get('occurrence_scan',{}).get('candidates',[]),algorithm=automatic['boundary_algorithm'])
    atomic_json(root/(key+'-'+epoch+'.json'),data);atomic_json(pointer,data)
    if req.get('kind')=='reset_review':req['_review_epoch']=epoch

def comparison(state,sha,review,execution_id=None):
    # A mission may reuse a video: select matching review epoch where possible.
    root=state.root/'review-baselines';files=list(root.glob((execution_id or '*')+'-'+sha+'.json'))
    if not files:return None
    candidates=[json.loads(p.read_text(encoding='utf-8')) for p in files]
    baseline=next((b for b in candidates if b['epoch']==review.get('review_epoch')),max(candidates,key=lambda b:b['created_at']))
    changes=[]
    for index,b in review.get('boundaries',{}).items():
        i=int(index)
        if i<len(baseline['boundaries']):changes.append(dict(index=i,automatic_seconds=baseline['boundaries'][i]['seconds'],human_seconds=b['seconds'],absolute_error_s=round(abs(b['seconds']-baseline['boundaries'][i]['seconds']),3)))
    return dict(epoch=baseline['epoch'],reviewed_junctions=len(changes),mean_temporal_error_s=round(sum(c['absolute_error_s'] for c in changes)/len(changes),3) if changes else None,junctions=changes,baseline_retained=True,unreviewed_is_not_confirmed=True)


def retire_feedback(state,execution,sha,epoch):
    """Retire prior labels after an explicitly requested fresh review."""
    import shutil
    target=state.root/'review-feedback-archive'/str(epoch)
    with state.lock:
        for file in (state.root/'review-learning').glob('*.json'):
            data=json.loads(file.read_text(encoding='utf-8'))
            if data.get('execution_id')!=execution or data.get('video')!=sha:continue
            target.mkdir(parents=True,exist_ok=True);shutil.copy2(file,target/file.name);file.unlink()
