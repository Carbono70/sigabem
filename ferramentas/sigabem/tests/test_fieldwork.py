import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, uid, Problem
from fieldwork import Fieldwork, FieldError, pack, unpack, encode, now

A, B = [-43.132, -22.899], [-43.1318, -22.899]
PNG = bytes.fromhex('89504e470d0a1a0a') + b'test-image'


class FieldworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name)/'data')
        self.f = Fieldwork(self.store)
        self.route = uid()
        self.store.operate({'id':uid(),'changes':[dict(id=self.route,kind='feature',layer_id='rotas',data=dict(type='route',geometry=dict(type='LineString',coordinates=[A,B]),caminho=True,piso_tatil=True,acessivel=False))]})
        self.f.operator({'name':'Ana'})
        self.operator = self.records('operator')[0]['id']
        req=dict(campaign='Piloto',operator_ids=[self.operator],segment_ids=[self.route],mode='both',group_size=8)
        preview=self.f.prepare(req)
        self.f.prepare(dict(req,save=True,expected_revision=preview['revision']),True)
        self.mission=self.records('mission')[0]['data']['mission']

    def tearDown(self): self.temp.cleanup()
    def records(self, typ): return [e for e in self.f.list()['records'] if e['data']['field_type']==typ]
    def entity(self,id): return next(e for e in self.store.state(True)['entities'] if e['id']==id)
    def observation(self, **kw):
        return dict(id=uid(),mission_id=self.mission['id'],operator_id=self.operator,segment_id=self.route,segment_rev=1,captured_at=now(),answers=dict(exists='yes',alignment='yes',tactile='no',accessibility='clear',coverage='full'),note='Teste',**kw)
    def photo(self):
        id=uid()
        return dict(id=id,mission_id=self.mission['id'],operator_id=self.operator,segment_ids=[self.route],file='photos/'+id+'.png',longitude=A[0],latitude=A[1],accuracy_m=3,direction_deg=90,direction_source='manual',position_source='manual',north_reference='true',captured_at=now(),caption='Vista leste')
    def packet(self, obs=None, photos=None, project_id=None):
        files={'results.json':encode(dict(observations=obs or [],photos=photos or []))}
        for p in photos or []: files[p['file']]=PNG
        return pack(project_id or self.store.state()['project']['id'],'results',files)
    def receive(self, raw):
        p=self.f.receive_plan(raw)
        return self.f.receive(raw,dict(expected_revision=p['revision'],checksum=p['checksum']))
    def review(self,e,**kw):
        return self.f.review(dict(evidence_id=e['id'],expected_revision=self.store.state()['project']['revision'],action='accept',**kw))

    def test_export_offline_contains_snapshot_and_map(self):
        raw=self.f.export({'mission_ids':[self.mission['id']]})
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            m=json.loads(z.read('manifest.json'));ms=json.loads(z.read('missions.json'))
            self.assertEqual(m['kind'],'missions')
            self.assertEqual(ms[0]['segments'][0]['id'],self.route)
            self.assertEqual(ms[0]['segments'][0]['rev'],1)
            self.assertIn('map.geojson',m['checksums'])
        self.assertTrue(self.records('mission')[0]['data']['exported'])

    def test_operator_profile_preserved_and_duplicates_observations_photos(self):
        frozen=copy.deepcopy(self.mission)
        for profile in (None,{'email':'coletora@example.org'},{'email':'coletora@example.org','name':'Coletora Sintética'}):
            obs=self.observation();pic=self.photo()
            if profile is not None:obs['operator_profile']=copy.deepcopy(profile);pic['operator_profile']=copy.deepcopy(profile)
            raw=self.packet([obs],[pic]);before=self.store.state(True);self.f.receive_plan(raw);self.assertEqual(self.store.state(True),before)
            self.receive(raw);self.assertEqual(self.f.receive_plan(raw)['duplicate_records'],2)
            for typ,original in [('observation',obs),('field_photo',pic)]:
                received=next(e for e in self.records(typ) if e['data']['payload']['id']==original['id'])
                payload=received['data']['payload'];self.assertEqual(payload.get('operator_profile'),profile);self.assertEqual('operator_profile' in payload,profile is not None);self.assertEqual(payload['operator_id'],self.operator)
            if profile is not None:
                changed=copy.deepcopy(obs);changed['operator_profile']['email']='outra@example.org'
                with self.assertRaises(FieldError):self.f.receive_plan(self.packet([changed]))
        self.assertEqual(self.records('mission')[0]['data']['mission'],frozen)

    def test_invalid_operator_profile_rejected_before_any_writes(self):
        before=self.store.state(True)
        for profile in (None,{}, {'email':'bad'}, {'email':'ok@example.org','name':None}):
            for is_photo in (False,True):
                item=self.photo() if is_photo else self.observation();item['operator_profile']=profile
                raw=self.packet(photos=[item]) if is_photo else self.packet([item])
                with self.assertRaises(FieldError):self.f.receive_plan(raw)
                self.assertEqual(self.store.state(True),before)

    def test_receive_preserves_map_then_review_updates_with_history(self):
        before=copy.deepcopy(self.entity(self.route))
        self.receive(self.packet([self.observation()]))
        self.assertEqual(self.entity(self.route),before)
        self.review(self.records('observation')[0],attributes={'piso_tatil':False},validate=True)
        self.assertFalse(self.entity(self.route)['data']['piso_tatil'])
        self.assertEqual(self.entity(self.route)['data']['status'],'validado')
        self.assertEqual(len(self.records('review')),1)
        self.assertTrue(self.store.state()['backups'])

    def test_retry_deduplicates_across_packages(self):
        o,p=self.observation(),self.photo()
        self.receive(self.packet([o],[p]))
        r=self.receive(self.packet([o],[p]))
        self.assertTrue(r['duplicate'])
        self.assertEqual(len(self.records('observation')),1)
        self.assertEqual(len(self.records('field_photo')),1)

    def test_magnetic_bearing_is_preserved_without_false_map_azimuth(self):
        p=self.photo(); p.update(direction_source='sensor',north_reference='magnetic')
        self.receive(self.packet(photos=[p]))
        self.review(self.records('field_photo')[0])
        d=self.entity('field-image-'+p['id'])['data']
        self.assertIsNone(d['direction_deg'])
        self.assertEqual(d['source_metadata']['direction_deg'],90)
        self.assertEqual(d['source_metadata']['north_reference'],'magnetic')

    def test_changed_id_content_is_rejected(self):
        o=self.observation();self.receive(self.packet([o]));o['note']='Changed'
        with self.assertRaises(FieldError): self.f.receive_plan(self.packet([o]))

    def test_unknown_answers_do_not_become_false(self):
        o=self.observation();o['answers']=dict(exists='unknown',coverage='unknown')
        self.receive(self.packet([o]));self.review(self.records('observation')[0],attributes={})
        self.assertTrue(self.entity(self.route)['data']['piso_tatil'])

    def test_partial_cannot_validate_whole_segment(self):
        o=self.observation();o['answers']['coverage']='partial'
        self.receive(self.packet([o]))
        with self.assertRaises(FieldError): self.review(self.records('observation')[0],validate=True)
        self.assertEqual(len(self.records('review')),0)

    def test_changed_segment_requires_explicit_reconciliation(self):
        raw=self.packet([self.observation()]);e=self.entity(self.route)
        self.store.operate({'id':uid(),'changes':[dict(id=e['id'],expected_rev=e['rev'],data={**e['data'],'observacoes':'Editado depois'})]})
        self.assertTrue(self.f.receive_plan(raw)['warnings']);self.receive(raw)
        with self.assertRaises(FieldError):self.review(self.records('observation')[0],attributes={'piso_tatil':False})
        self.review(self.records('observation')[0],attributes={'piso_tatil':False},ack_changed=True)
        self.assertEqual(self.entity(self.route)['data']['observacoes'],'Editado depois')

    def test_import_stale_preview_does_not_apply(self):
        raw=self.packet([self.observation()]);p=self.f.receive_plan(raw);self.f.operator({'name':'Bruno'})
        with self.assertRaises(FieldError): self.f.receive(raw,dict(expected_revision=p['revision'],checksum=p['checksum']))
        self.assertFalse(self.records('observation'))

    def test_wrong_project_operator_and_segment_rejected(self):
        for field,value in [('operator_id','wrong'),('mission_id','wrong'),('segment_id','wrong'),('segment_rev',9)]:
            o=self.observation();o[field]=value
            with self.subTest(field=field),self.assertRaises(FieldError): self.f.receive_plan(self.packet([o]))
        with self.assertRaises(FieldError):self.f.receive_plan(self.packet([self.observation()],project_id='wrong'))

    def test_photo_preserves_camera_position_and_direction(self):
        p=self.photo();p['longitude']-=.0001;self.receive(self.packet(photos=[p]))
        self.assertFalse([e for e in self.store.state()['entities'] if e['kind']=='photo'])
        self.review(self.records('field_photo')[0])
        image=self.entity('field-image-'+p['id'])
        self.assertEqual(image['data']['geometry']['coordinates'],[p['longitude'],p['latitude']])
        self.assertEqual(image['data']['direction_deg'],90)
        self.assertEqual((self.store.media/image['data']['media_hash']).read_bytes(),PNG)

    def test_checksum_and_zip_paths(self):
        raw=self.packet([self.observation()])
        with zipfile.ZipFile(io.BytesIO(raw)) as z: files={n:z.read(n) for n in z.namelist()}
        files['results.json']+=b' '
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            for n,v in files.items():z.writestr(n,v)
        with self.assertRaises(FieldError):self.f.receive_plan(buf.getvalue())
        malicious=pack(self.store.state()['project']['id'],'results',{'results.json':encode({}),'../escape':b'bad'})
        with self.assertRaises(FieldError):unpack(malicious)

    def test_overlap_and_multiple_operators(self):
        self.f.operator({'name':'Bruno'});bruno=self.records('operator')[-1]['id']
        req=dict(campaign='Piloto',operator_ids=[bruno],segment_ids=[self.route],mode='validate')
        p=self.f.prepare(req);self.assertTrue(p['overlaps'])
        with self.assertRaises(FieldError):self.f.prepare(dict(req,expected_revision=p['revision']),True)
        self.f.prepare(dict(req,expected_revision=p['revision'],allow_overlap=True),True)
        ids=[e['id'] for e in self.records('mission')]
        with self.assertRaises(FieldError):self.f.export({'mission_ids':ids})
        self.assertEqual(len(self.records('mission')),2)

    def test_targets_locked_after_export(self):
        e=self.records('mission')[0];targets=copy.deepcopy(e['data']['mission']['photo_targets']);targets[0]['coordinate']=B
        self.f.update_targets(dict(mission_id=e['id'],expected_rev=e['rev'],photo_targets=targets))
        self.f.export({'mission_ids':[e['id']]});e=self.entity(e['id'])
        with self.assertRaises(FieldError):self.f.update_targets(dict(mission_id=e['id'],expected_rev=e['rev'],photo_targets=targets))

    def test_review_is_undoable(self):
        self.receive(self.packet([self.observation()]))
        result=self.review(self.records('observation')[0],attributes={'piso_tatil':False})
        self.store.undo(dict(operation_id=result['operation_id'],ack_validated=True))
        self.assertTrue(self.entity(self.route)['data']['piso_tatil'])
        self.assertFalse(self.records('review'))

    def test_photo_can_be_reviewed_again_after_undo(self):
        self.receive(self.packet(photos=[self.photo()]))
        evidence=self.records('field_photo')[0]
        first=self.review(evidence)
        self.store.undo(dict(operation_id=first['operation_id'],ack_validated=True))
        self.review(evidence)
        self.assertEqual(len([e for e in self.store.state()['entities'] if e['kind']=='photo']),1)

    def test_receive_after_undo_restores_same_evidence(self):
        raw=self.packet([self.observation()])
        first=self.receive(raw)
        self.store.undo(dict(operation_id=first['operation_id'],ack_validated=True))
        self.assertFalse(self.records('observation'))
        self.receive(raw)
        self.assertEqual(len(self.records('observation')),1)


if __name__=='__main__': unittest.main()
