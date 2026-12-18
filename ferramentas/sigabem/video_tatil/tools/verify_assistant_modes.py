"""Independent receiver/decoder proof for real app exports using synthetic media."""
import argparse,json,tempfile
from pathlib import Path
import cv2,numpy as np
from mission_exchange import unpack,decode,digest
from tatil.missions import MissionStore
from tatil.video import probe,decode as decode_video,validate_window

ROOT=Path(__file__).resolve().parents[2]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--missions',type=Path,default=ROOT/'campus_app/preparador/verification/field-missions/synthetic-modes-v3.zip')
    parser.add_argument('--results',type=Path,default=ROOT/'field_assistant/app-20261106/tests/integration-results-modes')
    parser.add_argument('--report',type=Path,default=ROOT/'output/contrato-missoes-v3/assistant-receiver-independent.json')
    parser.add_argument('--first-step-location',action='store_true')
    parser.add_argument('--browser-report',type=Path)
    parser.add_argument('--declared-app-revision',default=None)
    args=parser.parse_args();source=args.missions.resolve();folder=args.results.resolve()
    browser_rows=json.loads(args.browser_report.read_text(encoding='utf-8'))['rows'] if args.browser_report else []
    expected=digest((ROOT/'field_assistant/fixtures-modes-media/synthetic-sequence.mp4').read_bytes())
    report=[];windows=set();source_paths=set()
    with tempfile.TemporaryDirectory(prefix='assistant-modes-receiver-') as temp:
        root=Path(temp);store=MissionStore(root/'receiver');store.import_bundle(source.read_bytes(),False)
        files=sorted(folder.glob('result-*.zip'));assert len(files)==4
        for file in files:
            raw=file.read_bytes();manifest,members=unpack(raw);original=decode(members['results.json'])['executions'][0]
            if browser_rows:
                browser=next(r for r in browser_rows if r['execution_id']==original['id'])
                assert browser['hash']==digest(raw) and browser['mission_id']==original['mission_id']
            locations=[r.get('location_check') for r in original['segment_results']]
            if args.first_step_location:
                assert locations[0]['manual_confirmed'] is True and locations[0]['status']=='unavailable'
                assert locations[0]['distance_m'] is None and locations[0]['accuracy_m'] is None
                assert all(loc is None for loc in locations[1:]),'Localização inicial propagada a outra etapa'
            preview=store.receive(raw);first=store.receive(raw,False);again=store.receive(raw,False)
            assert first['new']==preview['new']==len(original['segment_results'])
            assert again['new']==0 and again['duplicates']==first['new']
            capture=store.detail('capture',original['id']);assert capture['evidence']==original
            for result in first['executions']:
                item=store.detail('execution',result['id']);e=item['evidence'];interval=e['video_intervals'][0]
                assert item['decision']=='pending' and not item['integration'] and not item['reviews']
                assert e['segment_id']==original['segment_results'][item['step_index']]['segment_id']
                assert e.get('location_check')==locations[item['step_index']]
                if original['capture_mode']=='express':
                    assert e['answers']=={} and e['measurements']=={} and e['counts'] is None
                    assert all(medium['kind']=='video' for medium in item['media'])
                for medium in item['media']:
                    path,meta=store.media_file(item['id'],medium['id'])
                    assert digest(path.read_bytes())==digest(members[medium['file']])==meta['sha256']
                    if medium['kind']=='video':
                        assert meta['sha256']==expected;source_paths.add(path)
                        validate_window(probe(path),[interval['start_ms'],interval['end_ms']],e['recording']['duration_ms'])
                windows.add((interval['start_ms'],interval['end_ms']))
            report.append(dict(file=str(file.relative_to(ROOT)),zip_sha256=digest(raw),capture_mode=original['capture_mode'],traversal_mode=original['traversal_mode'],new=first['new'],reimport_new=again['new'],duplicates=again['duplicates'],location_check_steps=[i for i,loc in enumerate(locations) if loc is not None]))
        assert len(source_paths)==1 and sum(x['new'] for x in report)==8
        assert {(r['capture_mode'],r['traversal_mode']) for r in report}=={(c,t) for c in ('full','express') for t in ('single','sequence')}
        assert windows=={(0,6000),(0,2000),(2000,4000),(4000,6000)}
        video=next(iter(source_paths));metadata=probe(video)
        full,_=decode_video(video,root/'frames-all',metadata,2);assert len(full)==12
        frame_proof=[]
        for start,end in sorted(windows):
            frames,_=decode_video(video,root/f'frames-{start}-{end}',metadata,2,interval_ms=[start,end])
            reference=full[start//500:end//500];assert len(frames)==len(reference)
            errors=[float(np.abs(cv2.imread(str(a)).astype(float)-cv2.imread(str(b)).astype(float)).mean()) for a,b in zip(frames,reference)]
            assert max(errors)<2
            frame_proof.append(dict(interval_ms=[start,end],frames=len(frames),max_mean_pixel_difference=max(errors)))
        assert digest(video.read_bytes())==expected
        result=dict(passed=True,scope='Real app export pipeline with controlled recorder/clock and synthetic media; no physical-device or field-count validation.',declared_app_revision=args.declared_app_revision,first_step_location_checked=args.first_step_location,browser_report_hashes_checked=bool(browser_rows),temporary_databases_only=True,operational_import=False,map_integration=False,mission_zip_sha256=digest(source.read_bytes()),original_video_sha256=expected,video_stored_once=True,exports=report,decoder_windows=frame_proof)
    output=args.report.resolve();output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,exports=len(report),segment_records=sum(x['new'] for x in report),windows=frame_proof,report=str(output)),ensure_ascii=False))

if __name__=='__main__':main()
