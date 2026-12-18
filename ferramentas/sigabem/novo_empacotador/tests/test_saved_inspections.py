import copy,json,subprocess,sys,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.server import make_server
from novo_empacotador.config import ConfigurationError
import test_cuts

class SavedInspectionsTests(unittest.TestCase):
 setUp=test_cuts.CutTests.setUp
 tearDown=test_cuts.CutTests.tearDown
 def story(self):return self.w.prepare_narrative(self.w.prepare_actions(self.key)['key'])
 def test_empty_history_does_not_create_inspection(self):
  story=self.story();before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};r=self.w.inspection_history(story['key']);self.assertEqual(r['inspections'],[]);self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_exact_sources_and_report_are_preserved(self):
  story=self.story();report=self.w.prepare_inspection(story['key']);before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};r=self.w.inspection_history(story['key'])
  self.assertEqual(r['source'],{'narrative_key':story['key'],'narrative_sha256':story['sha256']});self.assertEqual(r['inspections'][0]['key'],report['key']);self.assertEqual(r['inspections'][0]['occurrences'],report['report']['counts']['occurrences']);self.assertEqual(self.w.inspection(report['key']),report);self.assertFalse(r['sources_modified']);self.assertFalse(r['approval_granted']);self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_saved_assessment_history_is_not_changed_or_recreated(self):
  story=self.story();report=self.w.prepare_inspection(story['key']);finding=report['report']['findings'][0]
  saved=self.w.revise_inspection(report['key'],0,[dict(finding_id=finding['id'],status='needs_change',note='Anotação sintética a preservar.',evidence=[])],'Revisor sintético','Teste de retomada')
  before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};self.w.inspection_history(story['key']);self.w.inspection(report['key']);self.assertEqual(self.w.inspection_review_history(report['key'])['latest_revision'],1);self.assertEqual(self.w.inspection_review(saved['key']),saved);self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_other_narrative_is_not_mixed(self):
  story=self.story();self.w.prepare_inspection(story['key']);base=self.w.prepare_actions(self.key);other=self.w.prepare_narrative(base['key'],method_version='narrative/2');self.assertNotEqual(story['key'],other['key']);self.assertEqual(self.w.inspection_history(other['key'])['inspections'],[])
 def test_historic_and_current_methods_remain_distinct(self):
  story=self.story();old=self.w._inspection_record(story['key'],'inspection/1');self.w._write('inspections',old['key'],old);new=self.w.prepare_inspection(story['key']);rows=self.w.inspection_history(story['key'])['inspections'];self.assertEqual({r['key'] for r in rows},{old['key'],new['key']});self.assertEqual({r['method_version'] for r in rows},{'inspection/1','inspection/2'})
 def test_corrupted_records_do_not_hide_valid_report(self):
  story=self.story();report=self.w.prepare_inspection(story['key']);bad=copy.deepcopy(report);bad['report']['findings'][0]['title']='Alterado';bad['key']='b'*64;(self.w.root/'inspections'/('b'*64+'.json')).write_text(json.dumps(bad),encoding='utf-8');(self.w.root/'inspections'/('c'*64+'.json')).write_text('invalid',encoding='utf-8');r=self.w.inspection_history(story['key']);self.assertEqual([x['key'] for x in r['inspections']],[report['key']]);self.assertEqual(len(r['issues']),2)
 def test_http_read_only(self):
  story=self.story();report=self.w.prepare_inspection(story['key']);before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/inspection-history/'+story['key']) as response:r=json.load(response)
   self.assertEqual(r['inspections'][0]['key'],report['key'])
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/saved-inspections.js') as response:self.assertEqual(response.status,200)
   self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
  finally:server.shutdown();server.server_close();thread.join(2)
 def test_controller_protects_edits_and_source_changes(self):
  root=Path(__file__).resolve().parents[4];r=subprocess.run([str(root/'runtime/node/node.exe'),str(Path(__file__).with_name('saved-inspections-ui.cjs'))],capture_output=True,text=True,timeout=15);self.assertEqual(r.returncode,0,r.stdout+r.stderr)
