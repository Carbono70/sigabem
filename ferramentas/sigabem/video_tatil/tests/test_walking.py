import copy,tempfile,unittest
from pathlib import Path
from mission_exchange import decode,encode,unpack,pack,uid
from tatil.walking import WalkingStore,make_mission,export_bundle,validate_bundle,validate_results
from tools.walking_examples import request,evidence,result_zip

class WalkingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.s=WalkingStore(self.root);self.m=make_mission(request(),'test-project',1);self.e,self.files=evidence(self.m);self.raw=result_zip(self.m,self.e,self.files)
    def test_four_modes_without_segments(self):
        for mode in ('accessible_path','general_circulation'):
            for closed in (True,False):
                m=make_mission(request(mode,closed),'test-project',1);b=validate_bundle(export_bundle([m],dict(type='FeatureCollection',features=[])));self.assertEqual(b['missions'],[m]);self.assertNotIn('segment_id',m)
    def test_preview_originals_idempotence(self):
        self.assertEqual(self.s.receive(self.raw)['new'],1);self.assertFalse(self.s.summary()['executions']);self.assertFalse((self.root/'originals').exists())
        self.s.receive(self.raw,False);self.assertEqual(self.s.receive(self.raw,False)['duplicates'],1)
        p,m=self.s.media_file(self.e['id'],self.e['recording']['media_id']);self.assertEqual(p.read_bytes(),self.files[m['file']]);self.assertFalse(self.s.detail(self.e['id'])['analysis']['map_applied'])
    def test_export_idempotent(self):
        m=self.s.save_mission(request(),'test-project',1);g=dict(type='FeatureCollection',features=[]);self.assertEqual(self.s.export_bundle([m['id']],g),self.s.export_bundle([m['id']],g))
    def test_partial_skip_blocked_without_gps(self):
        e,f=evidence(self.m,partial=True,sensors=False);report=validate_results(result_zip(self.m,e,f))['executions'][0]['analysis'];self.assertEqual([x['status'] for x in report['waypoint_results']],['blocked','visited']);self.assertFalse(report['observed']['gps_samples'])
    def test_partial_cannot_claim_complete(self):
        e,f=evidence(self.m,partial=True);e['status']='completed'
        with self.assertRaises(ValueError):validate_results(result_zip(self.m,e,f))
    def test_must_declare_arrival_and_start(self):
        for field,index,value in [('arrived',-1,False),('manual_confirmed',0,False)]:
            e=copy.deepcopy(self.e);e['events'][index][field]=value
            with self.assertRaises(ValueError):validate_results(result_zip(self.m,e,self.files))
    def test_conflict_atomic_and_review_preserved(self):
        self.s.receive(self.raw,False);self.s.review(self.e['id'],'rejected','Teste');self.s.receive(self.raw,False);self.assertEqual(self.s.detail(self.e['id'])['review']['status'],'rejected')
        e=copy.deepcopy(self.e);e['notes']='conflict'
        with self.assertRaises(ValueError):self.s.receive(result_zip(self.m,e,self.files),False)
        self.assertEqual(len(self.s.summary()['executions']),1)
    def test_missing_or_tampered_media(self):
        for files in ({},{**self.files,self.e['media'][0]['file']:b'bad'}):
            with self.assertRaises(ValueError):validate_results(result_zip(self.m,self.e,files))
    def test_operator_unknown_event_and_time(self):
        for change in ('operator','passage','time'):
            e=copy.deepcopy(self.e)
            if change=='operator':e['operator_id']='wrong'
            if change=='passage':e['events'][1]['point_id']='wrong'
            if change=='time':e['events'][1]['elapsed_ms']=-1
            with self.assertRaises(ValueError):validate_results(result_zip(self.m,e,self.files))
    def test_sensor_precision_required(self):
        files=self.files.copy();obj=decode(files[self.e['telemetry_file']]);del obj['samples'][0]['position']['accuracy_m'];files[self.e['telemetry_file']]=encode(obj)
        with self.assertRaises(ValueError):validate_results(result_zip(self.m,self.e,files))
    def test_no_orphan_photo_or_file(self):
        with self.assertRaises(ValueError):validate_results(result_zip(self.m,self.e,{**self.files,'extra.txt':b'bad'}))
    def test_invalid_planned_points(self):
        req=request();req['planned']['start']['coordinates']=[float('nan'),0]
        with self.assertRaises(ValueError):make_mission(req,'test-project',1)

    def test_same_execution_changed_telemetry_rejected_without_writes(self):
        self.s.receive(self.raw,False)
        before=self.s.detail(self.e['id']);blobs={p.name:p.read_bytes() for p in (self.root/'originals').iterdir()}
        files=self.files.copy();name=self.e['telemetry_file'];obj=decode(files[name]);obj['samples'][0]['position']['accuracy_m']=99;files[name]=encode(obj)
        changed=result_zip(self.m,self.e,files)
        for preview in (True,False):
            with self.assertRaisesRegex(ValueError,'conteúdo diferente'):self.s.receive(changed,preview)
        self.assertEqual(self.s.detail(self.e['id']),before)
        self.assertEqual({p.name:p.read_bytes() for p in (self.root/'originals').iterdir()},blobs)

    def legacy_record(self):
        self.s.receive(self.raw,False);item=self.s.detail(self.e['id']);item.pop('content_fingerprint')
        with self.s.db() as db:db.execute('UPDATE records SET body=? WHERE id=?',(encode(item),item['id']))
        return item

    def test_same_content_new_package_still_duplicate(self):
        self.s.receive(self.raw,False);self.s.review(self.e['id'],'rejected','Keep review')
        repacked=result_zip(self.m,self.e,self.files)
        self.assertEqual(self.s.receive(repacked,False)['duplicates'],1)
        self.assertEqual(self.s.detail(self.e['id'])['review']['status'],'rejected')

    def test_legacy_recovered_read_only_from_original_zip(self):
        old=self.legacy_record();snapshot=(self.root/'walking.sqlite3').read_bytes()
        self.assertEqual(self.s.receive(result_zip(self.m,self.e,self.files))['duplicates'],1)
        self.assertEqual((self.root/'walking.sqlite3').read_bytes(),snapshot)
        files=self.files.copy();obj=decode(files[self.e['telemetry_file']]);obj['capabilities']['new']='different';files[self.e['telemetry_file']]=encode(obj)
        for preview in (True,False):
            with self.assertRaisesRegex(ValueError,'conteúdo diferente'):self.s.receive(result_zip(self.m,self.e,files),preview)
        self.assertEqual(self.s.detail(self.e['id']),old)

    def test_legacy_missing_archive_is_not_silently_accepted(self):
        self.legacy_record()
        with self.s.db() as db:db.execute("DELETE FROM records WHERE kind='package'")
        with self.assertRaisesRegex(ValueError,'identidade legada'):self.s.receive(self.raw)

    def test_legacy_without_telemetry_uses_media_hashes(self):
        self.e,self.files=evidence(self.m,sensors=False);self.raw=result_zip(self.m,self.e,self.files);self.legacy_record()
        with self.s.db() as db:db.execute("DELETE FROM records WHERE kind='package'")
        self.assertEqual(self.s.receive(self.raw)['duplicates'],1)

    def test_telemetry_byte_change_even_same_json_is_conflict(self):
        self.s.receive(self.raw,False);files=self.files.copy();files[self.e['telemetry_file']]+=b'\n'
        with self.assertRaisesRegex(ValueError,'conteúdo diferente'):self.s.receive(result_zip(self.m,self.e,files))

    def test_legacy_ambiguous_originals_rejected(self):
        from mission_exchange import digest
        self.legacy_record();files=self.files.copy();files[self.e['telemetry_file']]+=b'\n';raw=result_zip(self.m,self.e,files);manifest,_=unpack(raw)
        # Reproduce the two archives an older receiver could have retained.
        (self.root/'originals'/digest(raw)).write_bytes(raw)
        with self.s.db() as db:self.s._put(db,'package','package:'+manifest['package_id'],dict(manifest_hash=digest(encode(manifest)),zip_sha256=digest(raw)))
        with self.assertRaisesRegex(ValueError,'identidade legada'):self.s.receive(self.raw)

if __name__=='__main__':unittest.main()
