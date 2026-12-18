import copy,json,subprocess,sys,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.server import make_server
import test_assessment,test_comparison

class SavedDossiersTests(unittest.TestCase):
 setUp=test_assessment.AssessmentTests.setUp
 tearDown=test_assessment.AssessmentTests.tearDown
 change=test_assessment.AssessmentTests.change
 save=test_assessment.AssessmentTests.save
 revised_report=test_comparison.ComparisonTests.revised_report
 def test_empty_history_does_not_create_archive(self):
  before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};r=self.w.dossier_history(self.report['key']);self.assertEqual(r['dossiers'],[]);self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_exact_assessment_selection_and_frozen_archive(self):
  plain=self.w.prepare_dossier(self.report['key']);assessed=self.save();reviewed=self.w.prepare_dossier(self.report['key'],assessed['key']);before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')}
  for key,expected in ((None,plain),(assessed['key'],reviewed)):
   r=self.w.dossier_history(self.report['key'],key);self.assertEqual([d['key'] for d in r['dossiers']],[expected['key']]);self.assertEqual(r['dossiers'][0]['file_count'],len(expected['manifest']['files'])+1);self.assertFalse(r['sources_modified']);self.assertFalse(r['approval_granted']);self.assertEqual(self.w.dossier(expected['key']),expected)
  self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_other_report_assessment_is_rejected(self):
  assessed=self.save();other=self.revised_report()
  with self.assertRaises(ConfigurationError):self.w.dossier_history(other['key'],assessed['key'])
 def test_comparison_selection_is_exact_and_destination_checked(self):
  other=self.revised_report();comparison=self.w.prepare_inspection_comparison(self.report['key'],other['key']);saved=self.w.prepare_dossier(other['key'],comparison_key=comparison['key'])
  self.assertEqual(self.w.dossier_history(other['key'])['dossiers'],[]);self.assertEqual(self.w.dossier_history(other['key'],comparison_key=comparison['key'])['dossiers'][0]['key'],saved['key'])
  with self.assertRaises(ConfigurationError):self.w.dossier_history(self.report['key'],comparison_key=comparison['key'])
 def test_bad_record_does_not_hide_valid_dossier(self):
  saved=self.w.prepare_dossier(self.report['key']);bad=copy.deepcopy(saved);bad['key']='b'*64;bad['manifest']['approval_granted']=True;(self.w.root/'dossiers'/('b'*64+'.json')).write_text(json.dumps(bad),encoding='utf-8');r=self.w.dossier_history(self.report['key']);self.assertEqual([x['key'] for x in r['dossiers']],[saved['key']]);self.assertEqual(len(r['issues']),1)
 def test_http_read_only_and_strict_query(self):
  saved=self.w.prepare_dossier(self.report['key']);before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   url=f'http://127.0.0.1:{server.server_port}/api/dossier-history/'+self.report['key']
   with urllib.request.urlopen(url) as response:r=json.load(response)
   self.assertEqual(r['dossiers'][0]['key'],saved['key'])
   for suffix in ('?unknown=true','?assessment_key=','?comparison_key=x&comparison_key=y'):
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(url+suffix)
    self.assertEqual(error.exception.code,400)
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/saved-dossiers.js') as response:self.assertEqual(response.status,200)
   self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
  finally:server.shutdown();server.server_close();thread.join(2)
 def test_controller_guards_and_preserves_test_history(self):
  root=Path(__file__).resolve().parents[4];r=subprocess.run([str(root/'runtime/node/node.exe'),str(Path(__file__).with_name('saved-dossiers-ui.cjs'))],capture_output=True,text=True,timeout=15);self.assertEqual(r.returncode,0,r.stdout+r.stderr)
