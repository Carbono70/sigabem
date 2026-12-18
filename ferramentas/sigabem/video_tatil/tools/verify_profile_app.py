"""Independent proof of 27 app exports. All imports/reviews use temporary DBs."""
import json,tempfile
from pathlib import Path
from mission_exchange import encode,decode,digest,unpack
from tatil.missions import MissionStore
from tatil.walking import WalkingStore,validate_bundle,validate_results
from tatil.operator_profile import collector_summary

ROOT=Path(__file__).resolve().parents[2];source=ROOT/'field_assistant/profile-proof'
out=ROOT/'output/contrato-perfil-operador-v1/prova-app';out.mkdir(parents=True,exist_ok=True)
index=json.loads((source/'report.json').read_text(encoding='utf-8'))
tb=ROOT/'campus_app/preparador/verification/field-missions/synthetic-modes-v3.zip'
wb=next((ROOT/'campus_app/preparador/verification/walking/fixture/mission-exports').glob('walking-61a02*.zip'))
_,tf=unpack(tb);tm={m['id']:m for m in decode(tf['missions.json'])};wm={m['id']:m for m in validate_bundle(wb)['missions']}
video=(ROOT/'field_assistant/fixtures-modes-media/synthetic-sequence.mp4').read_bytes()
profiles={'absent':None,'email':{'email':'coletora@example.org'},'email-name':{'email':'coletora@example.org','name':'Coletora Sintética'}}
rows=[];projections=0
with tempfile.TemporaryDirectory(prefix='profile-app-independent-') as tmp:
    tactile=MissionStore(Path(tmp)/'tactile');tactile.import_bundle(tb,False);walking=WalkingStore(Path(tmp)/'walking')
    for entry in index['results']:
        p=source/entry['file'];raw=p.read_bytes();assert digest(raw)==entry['sha256'];manifest,files=unpack(raw)
        data=decode(files['results.json']);e=data['executions'][0];expected=profiles[entry['variant']]
        assert e.get('operator_profile')==expected and ('operator_profile' in e)==(expected is not None)
        is_tactile=entry['module']=='tactile3';store=tactile if is_tactile else walking;mission=(tm if is_tactile else wm)[e['mission_id']]
        assert e['operator_id']==mission['operator']['id']==entry['operator_id']
        if not is_tactile:
            parsed=validate_results(raw)
            for original in parsed['missions']:assert original==wm[original['id']]
        before=store.summary();preview=store.receive(raw,True);assert store.summary()==before
        received=store.receive(raw,False);repeated=store.receive(raw,False)
        assert received['new']>0 and repeated['new']==0 and repeated['duplicates']==received['new']
        children=[]
        for child in received['executions']:
            item=store.detail('execution',child['id']) if is_tactile else store.detail(child['id'])
            ev=item['evidence'];assert ev.get('operator_profile')==expected and ('operator_profile' in ev)==(expected is not None);assert ev['operator_id']==mission['operator']['id']
            for m in item['media'] if is_tactile else ev['media']:
                stored,meta=store.media_file(child['id'],m['id']);assert stored.read_bytes()==files[m['file']]
                if m['kind']=='video':assert stored.read_bytes()==video
            if is_tactile:
                store.review(child['id'],dict(revision=item['revision'],decision='approved',coordinator='Teste independente',note='Somente evidência sintética; nenhuma integração.',counts=None,changes={}))
                _,rf=unpack(store.review_package(child['id']));report=decode(rf['review.json'])
                assert report['mission']==mission and report['execution']['evidence'].get('operator_profile')==expected
                assert report.get('collector')==(collector_summary(ev) if expected else None)
            else:assert item['collector']==collector_summary(ev) and item['mission_recipient']==mission['operator']
            children.append(child['id'])
        if is_tactile:
            assert tactile.detail('capture',e['id'])['evidence']==e;assert tactile.detail('mission',mission['id'])==mission;projections+=len(children)
        rows.append(dict(file=entry['file'],sha256=digest(raw),module=entry['module'],variant=entry['variant'],execution_id=e['id'],operator_id=e['operator_id'],operator_profile=expected,new=received['new'],duplicates=repeated['duplicates'],projected_execution_ids=children))
    assert len(rows)==27 and sum(r['module']=='tactile3' for r in rows)==12 and sum(r['module']=='walking' for r in rows)==15
report=dict(passed=True,temporary_databases_only=True,actual_app_exports=True,synthetic_media=True,packages=27,tactile_captures=12,tactile_projections=projections,walking_executions=15,source_report_sha256=digest((source/'report.json').read_bytes()),mission_bundle_sha256={'tactile3':digest(tb.read_bytes()),'walking':digest(wb.read_bytes())},video_sha256=digest(video),results=rows)
(out/'receiver-independent.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='results'}))
