import copy,json,subprocess,sys,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.server import make_server
import test_cuts

class SavedNarrativesTests(unittest.TestCase):
 setUp=test_cuts.CutTests.setUp
 tearDown=test_cuts.CutTests.tearDown
 def materials(self):
  base=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(base['key']);r=base['action_plan']['routes'][0];s=r['sections'][0];a=s['actions'][0]
  review=self.w.revise_actions(base['key'],0,[dict(kind='action_text',route_id=r['route_id'],section_id=s['section_id'],action_id=a['id'],text='Texto sintético revisto.',presentation='at_action')],'Revisor','Teste de versões distintas')
  reviewed=self.w.prepare_narrative(base['key'],review['key']);return base,story,review,reviewed
 def test_exact_review_is_required_and_all_sources_remain_unchanged(self):
  base,story,review,reviewed=self.materials();before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')}
  for key,expected in ((None,story),(review['key'],reviewed)):
   history=self.w.narrative_history(base['key'],key);self.assertEqual(history['source'],dict(candidate_key=self.key,base_plan_key=base['key'],review_key=key));self.assertEqual([r['key'] for r in history['narratives']],[expected['key']]);self.assertFalse(history['sources_modified']);self.assertFalse(history['approval_granted']);self.assertFalse(history['issues']);self.assertEqual(self.w.narrative(expected['key']),expected)
  self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
 def test_multiple_methods_are_listed_without_selecting_or_creating_one(self):
  base=self.w.prepare_actions(self.key);one=self.w.prepare_narrative(base['key'],method_version='narrative/2');two=self.w.prepare_narrative(base['key'],method_version='narrative/3')
  rows=self.w.narrative_history(base['key'])['narratives'];self.assertEqual({r['key'] for r in rows},{one['key'],two['key']});self.assertEqual(len(rows),2)
  for row in rows:
   story=self.w.narrative(row['key'])['narrative'];self.assertEqual(row['events_without_text'],sum(not e.get('text') for r in story['routes'] for e in r['events']));self.assertEqual(row['departure_handoff_count'],0)
 def test_changed_cuts_do_not_mix_sources(self):
  base,story,review,reviewed=self.materials();cut=test_cuts.CutTests.change(self,offset=2);history=self.w.narrative_history(cut['action_plan_key']);self.assertEqual(history['narratives'],[])
  with self.assertRaises(ConfigurationError):self.w.narrative_history(cut['action_plan_key'],review['key'])
 def test_corrupt_records_are_reported_without_hiding_valid_ones(self):
  base=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(base['key']);broken=copy.deepcopy(story);broken['key']='b'*64;broken['narrative']=[]
  (self.w.root/'narratives'/('b'*64+'.json')).write_text(json.dumps(broken),encoding='utf-8');(self.w.root/'narratives'/('c'*64+'.json')).write_text('invalid json',encoding='utf-8')
  history=self.w.narrative_history(base['key']);self.assertEqual([r['key'] for r in history['narratives']],[story['key']]);self.assertEqual(len(history['issues']),2)
 def test_wrong_candidate_metadata_is_rejected(self):
  base=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(base['key']);path=self.w.root/'narratives'/(story['key']+'.json');story['candidate_key']='other';path.write_text(json.dumps(story),encoding='utf-8')
  with self.assertRaises(ConfigurationError):self.w.narrative(story['key'])
  history=self.w.narrative_history(base['key']);self.assertEqual(history['narratives'],[]);self.assertEqual(len(history['issues']),1)
 def test_http_get_and_query_validation(self):
  base,story,review,reviewed=self.materials();before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')};server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   url=f'http://127.0.0.1:{server.server_port}/api/narrative-history/'+base['key']
   for suffix,expected in (('',story['key']),('?review_key='+review['key'],reviewed['key'])):
    with urllib.request.urlopen(url+suffix) as response:data=json.load(response)
    self.assertEqual([r['key'] for r in data['narratives']],[expected])
   for suffix in ('?other=true','?review_key=','?review_key=x&review_key=y'):
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(url+suffix)
    self.assertEqual(error.exception.code,400)
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/saved-narratives.js') as response:self.assertEqual(response.status,200)
   self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
  finally:server.shutdown();server.server_close();thread.join(2)
 def test_controller_preserves_edits_and_ignores_old_responses(self):
  root=Path(__file__).resolve().parents[4];r=subprocess.run([str(root/'runtime/node/node.exe'),str(Path(__file__).with_name('saved-narratives-ui.cjs'))],capture_output=True,text=True,timeout=15);self.assertEqual(r.returncode,0,r.stdout+r.stderr)
