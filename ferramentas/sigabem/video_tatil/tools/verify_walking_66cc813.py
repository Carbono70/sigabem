"""Independent receiver/media proof of app export 66cc813; temporary DB only."""
import json,tempfile,copy
from pathlib import Path
import cv2
from PIL import Image
from mission_exchange import encode,decode,digest,pack
from tatil.walking import validate_bundle,validate_results,WalkingStore

ROOT=Path(__file__).resolve().parents[2]
source=ROOT/'field_assistant/results-walking-66cc813'
out=ROOT/'output/contrato-caminhada-v1/prova-app-66cc813';out.mkdir(parents=True,exist_ok=True)
bundle=next((ROOT/'campus_app/preparador/verification/walking/fixture/mission-exports').glob('walking-61a02*.zip'))
missions={m['id']:m for m in validate_bundle(bundle)['missions']}
rows=[];seen=set();photo_count=0
with tempfile.TemporaryDirectory(prefix='walking-independent-66cc813-') as tmp:
    store=WalkingStore(Path(tmp)/'receiver')
    for p in sorted(source.glob('result-*.zip')):
        raw=p.read_bytes();parsed=validate_results(raw)
        for m in parsed['missions']:assert m==missions[m['id']]
        db=store.root/'walking.sqlite3';before=db.read_bytes();preview=store.receive(raw)
        assert db.read_bytes()==before
        imported=store.receive(raw,False);again=store.receive(raw,False)
        assert (preview['new'],imported['new'],again['new'],again['duplicates'])==(1,1,0,1)
        item=parsed['executions'][0];e=item['evidence'];seen.add(e['mission_id']);assert e['operator_id']==missions[e['mission_id']]['operator']['id']
        assert store.detail(e['id'])['evidence']==e and item['analysis']['planned']==missions[e['mission_id']]['planned']
        assert item['analysis']['map_applied'] is False and item['analysis']['accessibility_assessment'] is None
        media=[]
        for m in e['media']:
            path,meta=store.media_file(e['id'],m['id']);blob=path.read_bytes();assert blob==parsed['files'][m['file']]
            info=dict(kind=m['kind'],sha256=digest(blob),bytes=len(blob))
            if m['kind']=='video':
                assert info['sha256']=='1ce50edffd46f9de1692688a0709a67e15b8bc72af5263f44badcf7b97004d47' and len(blob)==31859
                cap=cv2.VideoCapture(str(path));fps=cap.get(cv2.CAP_PROP_FPS);frames=0
                while True:
                    ok,frame=cap.read()
                    if not ok:break
                    frames+=1
                cap.release();assert frames>0 and abs(frames/fps-6)<.1
                info.update(decoded_frames=frames,fps=fps,duration_s=frames/fps)
            else:
                with Image.open(path) as im:im.verify()
                photo_count+=1
            media.append(info)
        conflict_checked=False
        if e.get('telemetry_file'):
            files=parsed['files'].copy();files[e['telemetry_file']]+=b'\n'
            changed=pack(e['project_id'],'results','walking',files)
            try:store.receive(changed)
            except ValueError as exc:assert 'conteúdo diferente' in str(exc);conflict_checked=True
            else:raise AssertionError('Changed telemetry accepted')
        rows.append(dict(file=p.name,zip_sha256=digest(raw),execution_id=e['id'],mission_id=e['mission_id'],status=e['status'],media=media,waypoints=item['analysis']['waypoint_results'],telemetry_conflict_checked=conflict_checked))
    assert seen==set(missions) and len(rows)==5 and photo_count>=1
    assert any(r['status']=='partial' and any(w['status']=='blocked' for w in r['waypoints']) for r in rows)
report=dict(passed=True,app_version='66cc813',temporary_storage_only=True,mission_bundle_sha256=digest(bundle.read_bytes()),results=rows)
(out/'receiver-independent.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(passed=True,results=len(rows),photos=photo_count,report=str(out/'receiver-independent.json'))))
