import copy,hashlib,json,sys,unittest,threading,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.homologation import decode_preview
from novo_empacotador.config import ConfigurationError
import test_cuts

class TransportTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown
    def preview(self):
        plan=self.w.prepare_actions(self.key);narrative=self.w.prepare_narrative(plan['key']);return self.w.export_homologation(narrative['key'])
    def test_transport_reproduces_candidate_plan_and_native_projection_without_approval(self):
        preview=self.preview();decoded=decode_preview(preview)
        self.assertEqual(decoded['candidate'],self.w.candidate(self.key));self.assertTrue(decoded['map_view']['view_only']);self.assertFalse(preview['operational'])
        self.assertNotIn('editor_records',decoded['map_view']);self.assertEqual(preview,self.preview())
        self.assertEqual(decoded['map_view']['localities'],[])
    def test_float_text_remains_original_and_cross_hashes_are_pinned(self):
        preview=self.preview();artifact=preview['artifacts'][0];self.assertIn('80.0',artifact['json'])
        artifact['json']=' '+artifact['json'];artifact['sha256']=hashlib.sha256(artifact['json'].encode()).hexdigest()
        with self.assertRaises(ConfigurationError):decode_preview(preview)
    def test_invalid_hash_duplicate_role_and_operational_flag_are_rejected(self):
        for kind in ('hash','role','approved'):
            preview=self.preview()
            if kind=='hash':preview['artifacts'][0]['sha256']='0'*64
            elif kind=='role':preview['artifacts'][-1]=copy.deepcopy(preview['artifacts'][0])
            else:preview['operational']=True
            with self.subTest(kind=kind),self.assertRaises(ConfigurationError):decode_preview(preview)
    def test_http_export_matches_direct_transport(self):
        from novo_empacotador.server import make_server
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key']);expected=self.w.export_homologation(story['key'])
        server=make_server(self.w,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/homologation-preview/'+story['key']) as response:
                actual=json.load(response)
            self.assertEqual(actual,expected);self.assertEqual(decode_preview(actual)['candidate'],self.candidate)
        finally:server.shutdown();server.server_close();thread.join()
