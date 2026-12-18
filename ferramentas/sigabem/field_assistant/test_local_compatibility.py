"""Read-only dependency on the real local module, temporary stores only.
Run with video_tatil/.venv/Scripts/python.exe field_assistant/test_local_compatibility.py
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'video_tatil'))
from mission_exchange import unpack, pack, encode
from tatil.missions import MissionStore


class LocalCompatibility(unittest.TestCase):
    def test_current_local_roundtrip_and_deduplication(self):
        source=ROOT/'output/contrato-missoes-v2'
        mission=json.loads((source/'missao-exemplo/missions.json').read_text(encoding='utf-8'))[0]
        with tempfile.TemporaryDirectory() as temp:
            store=MissionStore(Path(temp))
            with store.db() as db: store.put(db,'mission',mission)
            first=store.receive(source/'retorno-exemplo.zip',False)
            second=store.receive(source/'retorno-exemplo.zip',False)
            self.assertEqual((first['new'],second['new'],second['duplicates']),(1,0,1))

    def test_future_unknown_version_is_refused(self):
        # The other chat is adding module v2 concurrently. Unknown versions must
        # still fail, and envelope acceptance alone is not domain integration.
        with self.assertRaisesRegex(ValueError,'Versão'):
            unpack(Path(__file__).with_name('fixtures')/'reject-module-version.zip')

    def test_legacy_multi_segment_with_opaque_ids_and_reverse(self):
        _,files=unpack(Path(__file__).with_name('fixtures')/'legacy-multisegment-v1.zip')
        m=json.loads(files['missions.json'])[0]
        s=m['segments'][1]
        self.assertIn('/',s['id'])
        e=dict(id='synthetic-execution-reverse',mission_id=m['id'],mission_revision=m['revision'],segment_id=s['id'],segment_rev=s['rev'],operator_id=m['operator']['id'],captured_at='2026-11-05T12:00:00-03:00',coverage='full',direction='B-A',answers=dict(wetness='unknown',wetness_detail='mixed'),media=[],occurrences=[],counts=None,measurements={},note='TESTE sem mídias; deve preservar pendências.')
        raw=pack(m['project_id'],'results','tactile',{'results.json':encode(dict(executions=[e]))})
        with tempfile.TemporaryDirectory() as temp:
            store=MissionStore(Path(temp))
            with store.db() as db:store.put(db,'mission',m)
            result=store.receive(raw,False)
            self.assertEqual(result['new'],1)
            self.assertEqual(len(result['executions'][0]['warnings']),3)
            saved=store.detail('execution',e['id'])['evidence']
            self.assertEqual(saved['segment_id'],s['id'])
            self.assertEqual(saved['coverage'],'full')
            self.assertEqual(saved['answers']['wetness_detail'],'mixed')

    def test_five_independent_returns_do_not_replicate_map(self):
        root=Path(__file__).with_name('fixtures-local-v2')
        mids={m['id'] for m in json.loads((root/'missions-20.json').read_text())}
        done=set()
        for p in sorted(root.glob('result-*-v2.zip')):
            with zipfile.ZipFile(p) as z:
                self.assertNotIn('map.geojson',z.namelist())
                data=json.loads(z.read('results.json'))['executions']
                self.assertEqual(len(data),1)
                self.assertEqual(data[0]['coverage'],'full')
                done.add(data[0]['mission_id'])
        self.assertEqual(len(done),5)
        self.assertEqual(len(mids-done),15)

    def test_actual_profile_two_fixtures_and_atomic_rejection(self):
        root=Path(__file__).with_name('fixtures-local-v2')
        with tempfile.TemporaryDirectory() as temp:
            store=MissionStore(Path(temp))
            raw=(root/'missions-20-v2.zip').read_bytes()
            store.import_bundle(raw,False)
            for name in ('reject-hash.zip','reject-module-version.zip','reject-two-segments-v2.zip'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    store.import_bundle((root/name).read_bytes(),False)
                self.assertEqual(store.import_bundle(raw,False)['duplicates'],20)
            for path in sorted(root.glob('result-*-v2.zip')):
                self.assertEqual(store.receive(path,False)['new'],1)
                self.assertEqual(store.receive(path,False)['duplicates'],1)

if __name__=='__main__':unittest.main(verbosity=2)
