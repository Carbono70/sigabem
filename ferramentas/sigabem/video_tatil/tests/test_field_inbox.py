"""Field-return compatibility, including out-of-order corrections and local reads."""
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import imageio_ffmpeg
from mission_exchange import uid, unpack, encode, pack
from tatil.server import AppState
from tatil.video import probe, decode, file_hash, CREATE_NO_WINDOW
from tests.test_missions import seed_map, prepare, evidence, result_zip


class FieldInboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.folder=self.root/'medidas-campo';self.folder.mkdir()
        self.state=AppState(self.root/'video',self.folder);self.store=self.state.missions
        source=seed_map(self.root/'map')
        self.base,self.m,package=prepare(self.store,source.geojson())
        self.e=evidence(self.m);self.raw=result_zip(self.m,self.e)

    def tearDown(self):
        self.state.pool.shutdown(wait=True);self.tmp.cleanup()

    def test_folder_scan_stage_receive_duplicates_and_originals(self):
        a=self.folder/'retorno.zip';a.write_bytes(self.raw)
        (self.folder/'retorno-copia.zip').write_bytes(self.raw)
        (self.folder/'invalido.zip').write_bytes(b'broken')
        scan=self.state.inbox.scan();self.assertEqual(len(scan['files']),3)
        self.assertEqual(sum(bool(f.get('possible_copy')) for f in scan['files']),1)
        self.assertEqual(sum(bool(f.get('error')) for f in scan['files']),1)
        f=next(f for f in scan['files'] if f['name']==a.name)
        preview=self.state.inbox.stage(f['name'],f['revision']);self.assertEqual(preview['new'],1)
        self.store.receive(self.state.staging/(preview['upload_id']+'.zip'),False)
        self.assertEqual(self.store.receive(a,False)['duplicates'],1)
        self.assertEqual(a.read_bytes(),self.raw)
        self.assertTrue(next(f for f in self.state.inbox.scan()['files'] if f['name']==a.name)['received'])

    def test_local_paths_and_changed_files(self):
        for name in ('../retorno.zip','C:\\retorno.zip','/retorno.zip','x:y.zip'):
            with self.subTest(name=name),self.assertRaises(ValueError):self.state.inbox.stage(name,'0:0')
        f=self.folder/'retorno.zip';f.write_bytes(self.raw);old=self.state.inbox.revision(f)
        f.write_bytes(self.raw+b'x')
        with self.assertRaisesRegex(ValueError,'mudou'):self.state.inbox.stage(f.name,old)
        outside=self.root/'outside.zip';outside.write_bytes(self.raw)
        try:(self.folder/'linked.zip').symlink_to(outside)
        except OSError:pass
        else:
            with self.assertRaises(ValueError):self.state.inbox.path('linked.zip')

    def test_local_video_keeps_original_and_hash(self):
        f=self.folder/'video.webm';f.write_bytes(b'video fixture')
        imported=self.state.inbox.video(f.name,self.state.inbox.revision(f))
        self.assertEqual((self.state.uploads/imported['upload']).read_bytes(),f.read_bytes())
        self.assertTrue(imported['upload'].startswith(file_hash(f)))

    def test_correction_before_predecessor_is_preserved_and_reconciled(self):
        child={**self.e,'id':uid(),'supersedes_id':self.e['id'],'note':'Correção exportada sozinha'}
        self.store.receive(result_zip(self.m,child),False)
        got=self.store.detail('execution',child['id'])
        self.assertEqual(got['evidence']['supersedes_id'],self.e['id'])
        self.assertTrue(any('anterior ainda não recebida' in w for w in got['warnings']))
        self.store.receive(self.raw,False)
        parent=self.store.detail('execution',self.e['id'])
        self.assertEqual(parent['superseded_by'],child['id'])
        self.assertFalse(any('anterior ainda não recebida' in w for w in self.store.detail('execution',child['id'])['warnings']))
        self.assertEqual(self.store.receive(result_zip(self.m,child),False)['duplicates'],1)

    def test_correction_rejects_forks_cycles_and_later_wrong_context(self):
        child={**self.e,'id':uid(),'supersedes_id':self.e['id']}
        self.store.receive(result_zip(self.m,child),False)
        with self.assertRaisesRegex(ValueError,'já substituída'):
            self.store.receive(result_zip(self.m,{**child,'id':uid()}),False)
        with self.assertRaisesRegex(ValueError,'Ciclo'):
            self.store.receive(result_zip(self.m,{**self.e,'supersedes_id':child['id']}),False)
        other=self.store.duplicate_mission(self.m['id']);self.store.export_mission(other['id'])
        other=self.store.detail('mission',other['id'])
        with self.assertRaisesRegex(ValueError,'outro contexto'):
            self.store.receive(result_zip(other,{**evidence(other),'id':self.e['id']}),False)
        self.assertEqual(len(self.store.summary()['executions']),1)


class RecorderVideoTests(unittest.TestCase):
    def test_webm_without_duration_is_probed_and_decoded_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'recorder.webm'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=gray:s=160x120:r=10','-t','1.3','-c:v','libvpx-vp9','-deadline','realtime','-live','1',str(source)],check=True,capture_output=True,timeout=30,creationflags=CREATE_NO_WINDOW)
            before=file_hash(source);meta=probe(source)
            self.assertEqual(meta['duration_source'],'packet_timestamps')
            self.assertAlmostEqual(meta['duration_seconds'],1.3,delta=.15)
            frames,result=decode(source,Path(d)/'frames',meta)
            self.assertGreaterEqual(len(frames),2);self.assertEqual(file_hash(source),before)


if __name__=='__main__':unittest.main()
