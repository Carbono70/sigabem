"""Profile-3 interoperability, atomic failure, lineage and real video windows."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from mission_exchange import encode,decode,pack,unpack,uid,digest
from tatil.missions import MissionStore
from tatil.video import probe,decode as decode_video,file_hash,validate_window
from tatil.cache import reuse_preprocessing
from tatil.mission_modes import projection_id
from tatil.field_inbox import FieldInbox
from tatil.server import AppState
from tools.modes_examples import synthetic_map,request,evidence,result_zip,ROOT


class ModesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.store=MissionStore(self.root/'producer');self.base=self.store.import_map(encode(synthetic_map()))
    def create(self,capture='express',mode='sequence'):
        m=self.store.save_mission(request(self.base,capture,mode));raw=self.store.export_mission(m['id']);return self.store.detail('mission',m['id']),raw
    def test_four_modes_bundle_and_reverse_locator(self):
        ms=[self.store.save_mission(request(self.base,c,t)) for c in ('full','express') for t in ('single','sequence')]
        raw=self.store.export_bundle([m['id'] for m in ms]);man,files=unpack(raw);self.assertEqual(man['module_version'],3)
        other=MissionStore(self.root/'other');self.assertEqual(other.import_bundle(raw)['new'],4);self.assertFalse(other.summary()['missions'])
        other.import_bundle(raw,False);self.assertEqual(other.import_bundle(raw,False)['duplicates'],4)
        self.assertEqual(self.store.export_bundle([m['id'] for m in ms]),raw)
        for m in decode(files['missions.json']):
            self.assertEqual(m['locator'],m['locators'][0]);self.assertEqual(len(m['locators']),len(m['segments']))
            if len(m['segments'])==3:
                self.assertEqual(m['traversal'][1]['start_node_id'],'n1');self.assertEqual(m['locators'][1]['start'],m['segments'][1]['geometry']['coordinates'][-1])
            if m['capture_mode']=='express':self.assertEqual(m['profile']['required_media'],['video']);self.assertFalse(m['collection']['answers']['wetness'])
    def test_mission_bad_connections_duplicate_nodes_and_no_tactile(self):
        req=request(self.base)
        for change in [dict(segment_ids=['s1','s1']),dict(segment_ids=['s1','s3'],contexts={'s1':{'direction':'A-B'},'s3':{'direction':'A-B'}}),dict(contexts={'s1':{'direction':'A-B'},'s2':{'direction':'A-B'},'s3':{'direction':'A-B'}})]:
            with self.subTest(change=change),self.assertRaises(ValueError):self.store.save_mission({**req,**change})
        geo=synthetic_map();geo['features'][0]['properties'].pop('nodeA');base=self.store.import_map(encode(geo))
        with self.assertRaisesRegex(ValueError,'nós'):self.store.save_mission(request(base,'express','single'))
        self.assertFalse(self.store.summary()['missions'])
    def test_roundtrip_projects_intervals_and_slices_sensors_without_steps(self):
        m,_=self.create();e,files=evidence(m);raw=result_zip(m,e,files)
        before=copy.deepcopy(e);self.assertEqual(self.store.receive(raw)['new'],3);self.assertFalse(self.store.summary()['executions'])
        received=self.store.receive(raw,False);self.assertEqual(received['new'],3);self.assertEqual(self.store.receive(raw,False)['duplicates'],3)
        self.assertEqual(e,before);original=self.store.detail('capture',e['id']);self.assertEqual(original['evidence'],e)
        digests=set()
        for i in range(3):
            p=self.store.detail('execution',projection_id(e['id'],i));self.assertEqual(p['decision'],'pending');self.assertEqual(p['evidence']['video_intervals'][0]['start_ms'],i*2000)
            self.assertEqual(p['telemetry']['sample_count'],2);self.assertIsNone(p['telemetry']['steps']);digests.add(p['media'][0]['sha256'])
        self.assertEqual(len(digests),1);self.assertEqual(len(list(self.store.media.iterdir())),2)
    def test_corrupt_timeline_is_atomic(self):
        m,_=self.create();valid,files=evidence(m)
        def mutate_gap(e):e['segment_results'][1]['video_intervals'][0]['start_ms']+=1
        def mutate_skip(e):e['recordings'][0]['events'][1]['step_index']=2
        def mutate_time(e):e['recordings'][0]['events'][1]['elapsed_ms']=0
        def mutate_duplicate(e):e['recordings'][0]['events'][1]['id']=e['recordings'][0]['events'][0]['id']
        def mutate_take(e):e['segment_results'][0]['video_intervals'][0]['take_id']='wrong-take'
        def mutate_mode(e):e['capture_mode']='full'
        def mutate_revision(e):e['segment_results'][0]['segment_rev']=99
        def mutate_boolean(e):e['segment_results'][0]['video_intervals'][0]['start_ms']=False
        def mutate_answers(e):e['segment_results'][0]['answers']={'condition':'good'}
        for fn in [mutate_gap,mutate_skip,mutate_time,mutate_duplicate,mutate_take,mutate_mode,mutate_revision,mutate_boolean,mutate_answers]:
            bad=copy.deepcopy(valid);fn(bad)
            with self.subTest(fn=fn.__name__),self.assertRaises(ValueError):self.store.receive(result_zip(m,bad,files),False)
            self.assertFalse(self.store.summary()['executions']);self.assertFalse(list(self.store.media.iterdir()))
    def test_partial_interrupt_is_not_full_and_unvisited_not_projected(self):
        m,_=self.create();e,files=evidence(m);e['coverage']='partial';rec=e['recordings'][0]
        rec.update(duration_ms=3000,termination='interrupted');rec['events']=rec['events'][:2]+[dict(id='interrupted',type='interrupt',elapsed_ms=3000,step_index=1)]
        e['segment_results'][1]['video_intervals'][0]['end_ms']=3000;e['segment_results'][1]['coverage']='partial';e['segment_results'][2].update(video_intervals=[],coverage='unknown')
        sensor=decode(files[e['sensors_file']]);sensor['samples']=sensor['samples'][:4];files[e['sensors_file']]=encode(sensor)
        self.assertEqual(self.store.receive(result_zip(m,e,files),False)['new'],2)
        bad=copy.deepcopy(e);bad['id']=uid();bad['coverage']='full'
        with self.assertRaisesRegex(ValueError,'Cobertura raiz'):self.store.receive(result_zip(m,bad,files),False)
    def test_no_sensors_is_valid_and_wrong_sensor_clock_rejected(self):
        m,_=self.create();e,files=evidence(m);sensorfile=e['sensors_file'];sensor=decode(files[sensorfile]);sensor['samples'][0]['media_t_ms']=7000;files[sensorfile]=encode(sensor)
        with self.assertRaisesRegex(ValueError,'Amostra'):self.store.receive(result_zip(m,e,files))
        files.pop(e.pop('sensors_file'));self.assertEqual(self.store.receive(result_zip(m,e,files),False)['new'],3)
    def test_full_has_per_step_photos_and_no_orphans(self):
        m,_=self.create('full');e,files=evidence(m);self.assertEqual(self.store.receive(result_zip(m,e,files),False)['new'],3)
        for i in range(3):self.assertEqual(len(self.store.detail('execution',projection_id(e['id'],i))['media']),3)
        other=copy.deepcopy(e);other['segment_results'][1]['photo_ids']=[]
        with self.assertRaisesRegex(ValueError,'Foto sem vínculo'):self.store.receive(result_zip(m,other,files),False)
    def test_downgrade_and_capture_id_conflicts_rejected(self):
        m,_=self.create();e,files=evidence(m)
        raw=pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),**files},module_version=2)
        with self.assertRaisesRegex(ValueError,'downgrade'):self.store.receive(raw)
        self.store.receive(result_zip(m,e,files),False);bad={**e,'note':'changed'}
        with self.assertRaisesRegex(ValueError,'reutilizado'):self.store.receive(result_zip(m,bad,files),False)
    def test_correction_before_predecessor_and_fork(self):
        m,_=self.create();a,fa=evidence(m);b,fb=evidence(m);b['supersedes_id']=a['id']
        self.store.receive(result_zip(m,b,fb),False);self.store.receive(result_zip(m,a,fa),False)
        for i in range(3):self.assertEqual(self.store.detail('execution',projection_id(a['id'],i))['superseded_by'],projection_id(b['id'],i))
        c,fc=evidence(m);c['supersedes_id']=a['id']
        with self.assertRaisesRegex(ValueError,'bifurcação'):self.store.receive(result_zip(m,c,fc),False)
    def test_refused_take_preserved_but_not_analyzed(self):
        m,_=self.create();e,files=evidence(m);refused=copy.deepcopy(e['recordings'][0]);refused.update(take_id='refused',media_id='refused-video',accepted=False)
        for ev in refused['events']:ev['id']='discard-'+ev['id']
        e['recordings'].append(refused);e['media'].append(dict(id='refused-video',kind='video',file='media/refused.mp4'));files['media/refused.mp4']=files['media/accepted.mp4']
        self.store.receive(result_zip(m,e,files),False);capture=self.store.detail('capture',e['id']);self.assertEqual(len(capture['media']),2)
        for p in self.store.summary()['executions']:self.assertEqual([v['id'] for v in p['media']],['video-accepted'])
    def test_partial_correction_retires_all_old_steps_in_either_arrival_order(self):
        m,mission_zip=self.create();a,fa=evidence(m);b,fb=evidence(m);b['supersedes_id']=a['id'];b['coverage']='partial'
        b['recordings'][0]['events']=[b['recordings'][0]['events'][0],{**b['recordings'][0]['events'][-1],'step_index':0}]
        b['segment_results'][0]['video_intervals'][0]['end_ms']=6000
        for row in b['segment_results'][1:]:row.update(video_intervals=[],coverage='unknown')
        first=result_zip(m,a,fa);correction=result_zip(m,b,fb)
        for i,order in enumerate([(first,correction),(correction,first)]):
            consumer=MissionStore(self.root/f'order-{i}');consumer.import_bundle(mission_zip,False)
            for raw in order:consumer.receive(raw,False)
            for step in range(3):
                old=consumer.detail('execution',projection_id(a['id'],step));self.assertEqual(old['superseded_by_capture'],b['id'])
                self.assertEqual(old['superseded_by_kind'],'execution' if step==0 else 'capture')
                with self.assertRaisesRegex(ValueError,'substituída'):consumer.review(old['id'],dict(revision=old['revision']))
    def test_attachment_rejects_entire_video_or_other_window(self):
        m,_=self.create();e,files=evidence(m);self.store.receive(result_zip(m,e,files),False);p=self.store.detail('execution',projection_id(e['id'],1))
        result=dict(video={'sha256':p['media'][0]['sha256']},run_id='synthetic-run',counts=dict(direcional=0,alerta=0,indeterminado=0),algorithm='synthetic-test',settings={})
        with self.assertRaisesRegex(ValueError,'intervalo'):self.store.attach_analysis(p['id'],'video-accepted',result)
        result['settings']['interval_ms']=[2000,4000];self.store.attach_analysis(p['id'],'video-accepted',result)
    def test_server_dispatches_only_accepted_window_and_inbox_knows_capture(self):
        state=AppState(self.root/'isolated-service',self.root/'inbox');self.addCleanup(state.pool.shutdown)
        m,raw=self.create();state.missions.import_bundle(raw,False);e,files=evidence(m);raw=result_zip(m,e,files);state.missions.receive(raw,False)
        with patch.object(state,'start',side_effect=lambda data:data):
            payload=state.start_execution_video(projection_id(e['id'],1),'video-accepted',25)
        self.assertEqual(payload['interval_ms'],[2000,4000]);self.assertEqual(payload['expected_duration_ms'],6000)
        state.inbox.directory.mkdir();(state.inbox.directory/'synthetic.zip').write_bytes(raw);row=state.inbox.scan()['files'][0]
        self.assertTrue(row['received']);self.assertEqual(row['segments'],['1','2','3'])


class VideoWindowsTests(unittest.TestCase):
    def test_pipeline_uses_window_and_labels_absolute_source_times(self):
        from tests.synthetic_video import make_video
        from tatil.pipeline import analyze
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video=root/'floor.avi';make_video(video);before=file_hash(video)
            result,directory=analyze(video,root/'runs',segment='synthetic',interval_ms=[2000,8000],expected_duration_ms=10000)
            self.assertEqual(result['analysis_window']['duration_seconds'],6);self.assertEqual(result['decoding']['frames'],12)
            self.assertTrue(result['tiles'])
            for tile in result['tiles']:
                self.assertGreaterEqual(tile['time_seconds'],2);self.assertLess(tile['time_seconds'],8)
                self.assertAlmostEqual(tile['time_seconds'],tile['segment_time_seconds']+2)
            cached,same=analyze(video,root/'runs',segment='synthetic',interval_ms=[2000,8000],expected_duration_ms=10000)
            self.assertTrue(cached['cache_hit']);self.assertEqual(directory,same);self.assertEqual(file_hash(video),before)
    def test_real_decode_windows_match_source_and_remain_separate(self):
        video=ROOT/'field_assistant/fixtures-modes-media/synthetic-sequence.mp4';before=file_hash(video);meta=probe(video)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);full,_=decode_video(video,root/'full',meta,2);self.assertEqual(len(full),12)
            means=[]
            for i in range(3):
                frames,data=decode_video(video,root/f'part{i}',meta,2,interval_ms=[i*2000,(i+1)*2000]);self.assertEqual(len(frames),4)
                for f,g in zip(frames,full[i*4:(i+1)*4]):self.assertLess(np.abs(cv2.imread(str(f)).astype(float)-cv2.imread(str(g)).astype(float)).mean(),2)
                means.append(float(cv2.imread(str(frames[0])).mean()));self.assertEqual(data['interval_ms'],[i*2000,(i+1)*2000])
            self.assertEqual(len(set(means)),3)
        self.assertEqual(file_hash(video),before)
    def test_timing_mismatch_is_explicit(self):
        for interval,duration in [([0,6001],10000),([5000,7000],6000),([False,2000],6000),([2000,2000],6000)]:
            with self.subTest(interval=interval),self.assertRaises(ValueError):validate_window({'duration_seconds':6},interval,duration)
    def test_preprocessing_cannot_cross_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);sha='a'*64;prior=root/(sha[:16]+'-00000000');frames=prior/'frames';frames.mkdir(parents=True)
            (prior/'result.json').write_bytes(encode(dict(algorithm='shape-joints-v2.0',video={'sha256':sha},settings={'sample_fps':2,'interval_ms':[0,2000]})))
            (frames/'decoded.json').write_bytes(encode(dict(sample_fps=2,frames=2,interval_ms=[0,2000])))
            for i in range(2):(frames/f'frame-{i:06}.jpg').write_bytes(b'test')
            self.assertIsNone(reuse_preprocessing(root,root/'wrong',sha,2,[2000,4000]));self.assertFalse((root/'wrong').exists())
            self.assertEqual(reuse_preprocessing(root,root/'correct',sha,2,[0,2000]),prior.name)

if __name__=='__main__':unittest.main()
