import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from tatil.filming import FilmingStore


class FilmingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);root=Path(self.temp.name);self.uploads=root/'uploads';self.uploads.mkdir();self.store=FilmingStore(root/'filming',self.uploads)
        self.req=dict(title='Circulação do Bloco A',route_kind='trajectory',base=dict(id='base',project_id='p',map_revision=3),external_reference='A-20261109')
    def test_idempotent_mission_and_conflict(self):
        a=self.store.save_mission(self.req);self.assertEqual(a,self.store.save_mission(self.req));self.assertEqual(a['origin'],'retrospective_agreement')
        with self.assertRaises(ValueError):self.store.save_mission({**self.req,'route_kind':'circuit'})
    @patch('tatil.filming.probe',return_value=dict(duration_seconds=10))
    def test_receive_multiple_parts_and_deduplicate(self,probe):
        m=self.store.save_mission(self.req);uploads=['a'*64+'.mp4','b'*64+'.mov']
        for u in uploads:(self.uploads/u).write_bytes(b'fixture')
        req=dict(uploads=uploads,capture_date='2026-11-09',note='duas partes')
        e=self.store.receive(m['id'],req);self.assertEqual(self.store.receive(m['id'],req),e);self.assertIsNone(e['telemetry']);self.assertIsNone(e['closure_confirmed']);self.assertEqual(len(e['media']),2)
        self.assertEqual(len(self.store.summary()['executions']),1)
        review=dict(revision=0,decision='accepted',coverage='partial',closure_confirmed=False,coordinator='Pessoa',note='Incompleto')
        reviewed=self.store.review(e['id'],review);self.assertEqual(reviewed['coverage'],'partial')
        with self.assertRaises(ValueError):self.store.review(e['id'],review)
        with self.assertRaises(ValueError):self.store.receive(m['id'],{**req,'note':'diferente'})
        self.store.attach(e['id'],dict(segment_id='s',segment_revision=2,base_id='base',upload=uploads[0],interval_ms=[0,5000],tile_cm=25),dict(run_id='run',counts=dict(direcional=10)))
        self.assertEqual(self.store.detail(e['id'])[0]['analyses'][0]['segment_id'],'s')
        self.assertEqual(self.store.detail(e['id'])[0]['decision'],'pending')
        self.assertEqual(len(self.store.detail(e['id'])[0]['reviews']),1)
    def test_missing_video_and_unknown_mission(self):
        m=self.store.save_mission(self.req)
        with self.assertRaises(ValueError):self.store.receive(m['id'],dict(uploads=['a'*64+'.mp4']))
        with self.assertRaises(ValueError):self.store.detail('absent')
    @patch('tatil.filming.probe',return_value=dict(duration_seconds=10))
    def test_same_video_allowed_in_different_missions(self,probe):
        a=self.store.save_mission(self.req);b=self.store.save_mission({**self.req,'title':'Bloco B','external_reference':'B'})
        u='a'*64+'.mp4';(self.uploads/u).write_bytes(b'fixture')
        self.assertNotEqual(self.store.receive(a['id'],dict(uploads=[u]))['id'],self.store.receive(b['id'],dict(uploads=[u]))['id'])

if __name__=='__main__':unittest.main()
