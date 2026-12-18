import copy,json,subprocess,sys,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.review_queue import build,render
from novo_empacotador.server import make_server
from test_distance_narration import material
from test_departure_handoff import material as handoff_material
import test_cuts

class ReviewQueueTests(unittest.TestCase):
 def setUp(self):
  self.candidate,self.plan=material();self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3')
 def report(self):return build(self.candidate,self.plan,self.story)
 def test_read_only_deterministic_and_source_bound(self):
  before=copy.deepcopy((self.candidate,self.plan,self.story));r=self.report();self.assertEqual(r,self.report());self.assertEqual(before,(self.candidate,self.plan,self.story))
  self.assertEqual(r['key'],digest({k:v for k,v in r.items() if k!='key'}));self.assertEqual(r['narrative_sha256'],digest(self.story));self.assertFalse(r['operational']);self.assertFalse(r['sources_modified']);self.assertFalse(r['approval_granted'])
 def test_counts_exhaustive_events_and_each_pointer_matches(self):
  r=self.report();actual=sum(not e.get('text') for route in self.story['routes'] for e in route['events']);self.assertEqual(r['counts']['events_without_text'],actual)
  pointers=[]
  for g in r['groups']:
   self.assertEqual(g['occurrence_count'],len(g['occurrences']))
   for o in g['occurrences']:
    ptr=o['source_event']['pointer'];pointers.append(ptr);parts=ptr.split('/');event=self.story['routes'][int(parts[2])]['events'][int(parts[4])];self.assertIsNone(event['text']);self.assertEqual(digest(event),o['source_event']['sha256']);self.assertEqual(o['target']['route_id'],o['route_id'])
  self.assertEqual(len(pointers),len(set(pointers)))
 def test_destinations_keep_specific_category_and_are_not_distance_approved(self):
  r=self.report();dest=[g for g in r['groups'] if g['category']=='destination_requires_closing'];self.assertTrue(dest)
  for g in dest:
   self.assertFalse(g['approval_granted']);self.assertIsNone(g['context']['outgoing']);self.assertTrue(all(not o['distance_closing_approved'] for o in g['occurrences']))
 def test_departure_without_text_is_distinct_from_existing_prose(self):
  r=self.report();self.assertTrue(any(g['category']=='departure_missing_native_text' for g in r['groups']))
  _,candidate,plan,_=handoff_material();story=compose_narrative(candidate,plan,method_version='narrative/3');r=build(candidate,plan,story)
  self.assertTrue(any(g['category']=='departure_requires_orientation_binding' for g in r['groups']))
 def test_bound_handoff_is_not_reported_as_unbound(self):
  _,candidate,plan,binding=handoff_material();text=next(t for t in plan['routes'][0]['native_texts']['inventory'] if t['entity_id']==binding['text_id'])
  text['record']['evidence_refs']=[{'convergence_node_id':binding['convergence_node_id']}]
  # The exact source-pinned binding, not prose parsing, resolves this diagnostic.
  story=compose_narrative(candidate,plan,method_version='narrative/4',departure_handoffs=[binding]);r=build(candidate,plan,story)
  self.assertEqual(r['counts']['bound_departure_handoffs'],1);self.assertEqual(r['counts']['unbound_departure_handoffs'],0);self.assertEqual(r['counts']['initial_orientation_occurrences'],0)
 def test_other_unresolved_actions_are_counted_separately(self):
  story=compose_narrative(self.candidate,self.plan,method_version='narrative/2');r=build(self.candidate,self.plan,story)
  self.assertGreater(r['counts']['other_events_without_text'],0);self.assertEqual(r['counts']['other_events_without_text'],len(r['other_unresolved_events']))
  self.assertEqual(r['counts']['events_without_text'],sum(not e.get('text') for route in story['routes'] for e in route['events']))
 def test_stale_narrative_is_rejected(self):
  self.story['action_plan_sha256']='wrong'
  with self.assertRaises(ConfigurationError):self.report()
 def test_render_explains_grouping_is_not_collective_approval(self):
  text=render(self.report());self.assertIn('substituição coletiva',text);self.assertIn('orientações iniciais',text)
 def test_frontend_stale_responses_navigation_and_unsaved_edit_guards(self):
  root=Path(__file__).resolve().parents[4];r=subprocess.run([str(root/'runtime/node/node.exe'),str(Path(__file__).with_name('review-queue-ui.cjs'))],capture_output=True,text=True,timeout=15);self.assertEqual(r.returncode,0,r.stdout+r.stderr)

class ReviewQueueWorkspaceTests(unittest.TestCase):
 setUp=test_cuts.CutTests.setUp
 tearDown=test_cuts.CutTests.tearDown
 def test_http_reads_frozen_narrative_without_creating_workspace_records(self):
  base=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(base['key']);before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')}
  server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/narrative-review-queue/'+story['key']) as response:r=json.load(response)
   self.assertEqual(r['source']['narrative_key'],story['key']);self.assertEqual(r['source']['base_plan_key'],base['key']);self.assertIsNone(r['source']['review_key']);self.assertFalse(r['sources_modified'])
   self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})
   for asset in ('/review-queue.js','/'):
    with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}'+asset) as response:self.assertEqual(response.status,200)
  finally:server.shutdown();server.server_close();thread.join(2)
