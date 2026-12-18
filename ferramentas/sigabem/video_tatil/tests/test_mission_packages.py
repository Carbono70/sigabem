import copy
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from mission_exchange import encode,decode,pack,unpack,digest,uid
from tatil.missions import MissionStore
from tatil.collection import validate_telemetry
from tatil.mission_repository import MissionRepository,BUCKET
from tests.test_missions import seed_map,evidence,photo


class PackagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.store=MissionStore(self.root/'missions');geo=seed_map(self.root/'map').geojson()
        f=next(x for x in geo['features'] if x['id']=='segment-demo');f2=copy.deepcopy(f);f2['id']='route/another';f2['properties']['_gragoata']['id']=f2['id'];f2['properties']['number']=261
        f3=copy.deepcopy(f);f3['id']='no-tactile';f3['properties']['_gragoata']['id']=f3['id'];f3['properties']['piso_tatil']=False
        geo['features'] += [f2,f3];self.base=self.store.import_map(encode(geo))
        self.req=dict(base_id=self.base['id'],title='Pacote sintético',operator={'name':'Agente','id':'agent'},segment_ids=['segment-demo','route/another'],checks=['inventory','condition'],contexts={'route/another':{'direction':'B-A'}},return_contact={'email':'contact@example.invalid'})
    def make(self):
        missions=self.store.save_batch(self.req)['missions'];raw=self.store.export_bundle([m['id'] for m in missions],self.req['title'])
        return [self.store.detail('mission',m['id']) for m in missions],raw
    def test_individual_atomic_selection_and_options(self):
        bad=copy.deepcopy(self.req);bad['contexts']['route/another']['direction']='X'
        with self.assertRaises(ValueError):self.store.save_batch(bad)
        self.assertEqual(self.store.summary()['missions'],[])
        with self.assertRaisesRegex(ValueError,'somente'):self.store.save_batch({**self.req,'segment_ids':['no-tactile']})
        batch=self.store.save_batch(self.req)
        self.assertEqual(len(batch['missions']),2)
        for m in batch['missions']:
            self.assertEqual(len(m['segments']),1);self.assertTrue(m['collection']['sensors']['altitude']);self.assertTrue(m['collection']['sensors']['steps'])
            self.assertFalse(m['capture_guidance']['sensors_blocking']);self.assertEqual(m['return_contact']['email'],'contact@example.invalid')
        with self.assertRaises(ValueError):self.store.save_mission(self.req)
    def test_batch_exceeds_old_100_and_visible_200_limits(self):
        base=copy.deepcopy(self.base);source=base['segments'][0];base['segments']=[]
        for n in range(252):base['segments'].append({**source,'id':f'route-{n}','number':str(n)})
        with self.store.db() as db:self.store.put(db,'base',base)
        batch=self.store.save_batch({**self.req,'segment_ids':[s['id'] for s in base['segments']],'contexts':{}})
        self.assertEqual(len(batch['missions']),252)
    def test_bundle_guides_reverse_roundtrip_and_stability(self):
        missions,raw=self.make();manifest,files=unpack(raw)
        self.assertEqual(manifest['module_version'],2)
        self.assertEqual(self.store.export_bundle([m['id'] for m in missions]),raw)
        self.assertEqual(self.store.bundle_bytes(manifest['package_id']),raw)
        for m in decode(files['missions.json']):
            coords=m['segments'][0]['geometry']['coordinates'];loc=m['locator']
            self.assertEqual(loc['start'],coords[0] if loc['direction']=='A-B' else coords[-1])
            with Image.open(io.BytesIO(files[loc['detail_file']])) as image:self.assertEqual(image.size,(960,680))
        other=MissionStore(self.root/'another');self.assertEqual(other.import_bundle(raw)['new'],2)
        self.assertEqual(other.summary()['missions'],[])
        other.import_bundle(raw,False);self.assertEqual(other.import_bundle(raw,False)['duplicates'],2)
        self.assertEqual(other.bundle_bytes(manifest['package_id']),raw)
        with self.assertRaisesRegex(ValueError,'imutável'):other.save_mission({**self.req,'id':missions[0]['id'],'revision':1})
    def test_overlapping_bundle_does_not_rewrite_mission(self):
        missions,raw=self.make();before=copy.deepcopy(missions[0]);single=self.store.export_mission(before['id'])
        self.assertEqual(self.store.detail('mission',before['id']),before)
        other=MissionStore(self.root/'another');other.import_bundle(single,False);self.assertEqual(other.import_bundle(raw,False)['new'],1)
    def test_tampered_direction_rejects_without_writes(self):
        missions,raw=self.make();man,files=unpack(raw);items=decode(files['missions.json']);items[1]['locator']['start']=items[1]['locator']['end'];files['missions.json']=encode(items)
        tampered=pack(man['project_id'],'missions','tactile',files,man['package_id'],man['created_at'],module_version=2)
        other=MissionStore(self.root/'another')
        with self.assertRaisesRegex(ValueError,'sentido'):other.import_bundle(tampered,False)
        self.assertFalse(other.summary()['missions']);self.assertFalse(other.summary()['bases'])
    def test_collection_email_and_unknown_requests(self):
        for invalid in ({'return_contact':{'email':'x@example.com\nBcc:other@example.com'}},{'collection':{'sensors':{'altitude':'yes'}}},{'collection':{'colors':{'yellow':True}}}):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):self.store.save_batch({**self.req,**invalid})
    def test_partial_package_results_missing_sensors_are_valid(self):
        missions,_=self.make();e=evidence(missions[0]);e['answers']['wetness']='mixed';e['answers']['start_alert']='absent'
        raw=pack(missions[0]['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),'media/inicio.png':photo(),'media/fim.png':photo()},module_version=2)
        self.assertEqual(self.store.receive(raw,False)['new'],1);self.assertEqual(self.store.receive(raw,False)['duplicates'],1)
        self.assertEqual(len(self.store.summary()['executions']),1);self.assertEqual(len(self.store.summary()['missions']),2)
    def test_negative_altitude_and_missing_steps_preserved(self):
        missions,_=self.make();e=evidence(missions[0]);e['sensors_file']='sensors/track.json'
        sensor=dict(schema_version=2,capabilities={'steps':dict(requested=True,available=False,permission='not_required',status='unavailable')},samples=[dict(elapsed_ms=0,altitude=dict(meters=-12.5,accuracy_m=30,source='geolocation',reference='wgs84_ellipsoid'))],steps=None)
        raw=pack(missions[0]['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),'media/inicio.png':photo(),'media/fim.png':photo(),'sensors/track.json':encode(sensor)},module_version=2)
        self.store.receive(raw,False);t=self.store.detail('execution',e['id'])['telemetry'];self.assertEqual(t['altitude_min_m'],-12.5);self.assertIsNone(t['steps'])
        sensor['samples'][0]['altitude']['accuracy_m']=-1
        with self.assertRaises(ValueError):validate_telemetry(sensor)
    def test_legacy_mission_preserved(self):
        m=self.store.save_mission({**self.req,'segment_ids':['segment-demo'],'contexts':{}})
        m.pop('module_version');m['segments']=self.base['segments'][:2]
        with self.store.db() as db:self.store.put(db,'mission',m)
        raw=self.store.export_mission(m['id']);man,files=unpack(raw)
        self.assertEqual(man['module_version'],1);self.assertEqual(len(decode(files['missions.json'])[0]['segments']),2)


class RepositoryTests(unittest.TestCase):
    setUp=PackagesTests.setUp
    make=PackagesTests.make
    def repo(self):
        (self.root/'staging').mkdir(exist_ok=True);repo=MissionRepository(self.root,self.store,self.root/'staging')
        repo.configure(dict(url='https://test.supabase.co',publishable_key='sb_publishable_test'));repo.session={'access_token':'TEST_ONLY'};return repo
    def test_no_privileged_keys_or_arbitrary_destinations(self):
        for config in [dict(url='http://localhost',publishable_key='sb_publishable_x'),dict(url='https://test.supabase.co',publishable_key='sb_secret_x')]:
            with self.assertRaises(ValueError):MissionRepository.validate_config(config)
    def test_publication_requires_server_receipt(self):
        _,raw=self.make();man,_=unpack(raw);repo=self.repo();calls=[]
        def request(path,data=None,**kwargs):
            calls.append(path)
            if path.endswith('reserve_tactile_upload'):
                return {**data['p_release'],'status':'reserved','upload_id':'upload-test','bucket':BUCKET,'object_path':'packages/demo/upload.zip'}
            if path.endswith('finalize_tactile_upload'):return dict(status='finalized',package_id=man['package_id'],sha256=digest(raw),bytes=len(raw))
            return {}
        with patch.object(repo,'request',side_effect=request):result=repo.publish(man['package_id'])
        self.assertEqual(result['status'],'finalized');self.assertIn('/storage/v1/object/'+BUCKET+'/packages/demo/upload.zip',calls)
        self.assertNotIn('TEST_ONLY',repo.path.read_text());self.assertIn('publication',self.store.detail('bundle',man['package_id']))
    def test_download_checks_hash_and_imports_only_on_confirmation(self):
        _,raw=self.make();man,_=unpack(raw);item=self.store.detail('bundle',man['package_id']);repo=self.repo()
        record=dict(package_id=item['id'],project_id=item['project_id'],title=item['title'],bytes=len(raw),sha256=digest(raw),mission_count=2,bucket=BUCKET,object_path='packages/demo/upload.zip')
        def request(path,data=None,**kwargs):
            if path.endswith('list_tactile_packages'):return [record]
            if path.startswith('/storage/v1/object/sign/') and kwargs.get('method')!='GET':return {'signedURL':'/object/sign/'+BUCKET+'/packages/demo/upload.zip?token=test'}
            self.assertFalse(kwargs['auth']);return raw
        with patch.object(repo,'request',side_effect=request):preview=repo.download(man['package_id'])
        self.assertEqual(preview['duplicates'],2);self.assertTrue((self.root/'staging'/(preview['upload_id']+'.zip')).exists())
        record['sha256']='0'*64
        with patch.object(repo,'request',side_effect=request),self.assertRaisesRegex(ValueError,'Hash'):repo.download(man['package_id'])

if __name__=='__main__':unittest.main()
