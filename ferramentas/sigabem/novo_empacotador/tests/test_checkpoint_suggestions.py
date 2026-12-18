import copy,json,sys,threading,unittest,urllib.request,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.checkpoint_suggestions import suggest
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.reviewing import materialize_review
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.server import make_server
from test_actions import source_shape
from test_scripting import make_candidate
from test_distance_narration import document
from test_reviewing import manual_review
import test_cuts

class FeatureCheckpointTests(unittest.TestCase):
 def setUp(self):
  source=source_shape(changes={3:{'rampa':True,'slope_direction':'forward'},4:{'escada':True,'step_count':5}})
  doc=document();doc['editorial']['templates'].update(checkpoint_reference=['Referência de chegada deste trecho: {reference}.'],continue_until=['Prossiga {reference_until}.'])
  self.candidate=make_candidate(source,doc);self.plan=prepare_action_plan(self.candidate,source)
 def test_suggestions_are_read_only_deterministic_and_never_grant_approval(self):
  before=copy.deepcopy(self.plan);result=suggest(self.plan);self.assertTrue(result['proposals']);self.assertEqual(result,suggest(self.plan));self.assertEqual(self.plan,before)
  self.assertFalse(result['approval_granted']);self.assertTrue(all(p['physical_approval_granted'] is False for p in result['proposals']))
 def test_all_four_native_feature_forms_have_exact_grammar(self):
  section=next(s for s in self.plan['routes'][0]['sections'] if s['checkpoint']['derived_feature_reference'])
  for noun in ('da rampa','da escadaria'):
   for relation,word in (('start','início'),('end','final')):
    ref=section['checkpoint']['derived_feature_reference'];ref.update(relation=relation,reference_of=noun,reference_until='até o '+word+' '+noun)
    proposed=next(p for p in suggest(self.plan)['proposals'] if p['change']['section_id']==section['section_id'])
    self.assertEqual(proposed['change']['reference_name'],'o '+word+' '+noun)
 def test_existing_manual_choice_or_closing_is_never_overwritten(self):
  section=next(s for s in self.plan['routes'][0]['sections'] if s['checkpoint']['derived_feature_reference'])
  for field,value in [('selected_reference',{'choice':'manual'}),('instruction',{'reference_name':'Minha referência'})]:
   plan=copy.deepcopy(self.plan);target=next(s for s in plan['routes'][0]['sections'] if s['section_id']==section['section_id']);target['checkpoint'][field]=value
   self.assertFalse(any(p['change']['section_id']==target['section_id'] for p in suggest(plan)['proposals']))
 def test_eligible_native_reference_keeps_editorial_choice_explicit(self):
  section=next(s for s in self.plan['routes'][0]['sections'] if s['checkpoint']['derived_feature_reference'])
  section['checkpoint']['native_candidates'].append({'entity_id':'synthetic-landmark','reference_description':'Referência explícita sintética.','issues':[]})
  self.assertFalse(any(p['change']['section_id']==section['section_id'] for p in suggest(self.plan)['proposals']))
 def test_route_destination_keeps_its_specific_closing_decision(self):
  route=self.plan['routes'][0];last=route['sections'][-1]
  ref=copy.deepcopy(next(s['checkpoint']['derived_feature_reference'] for s in route['sections'] if s['checkpoint']['derived_feature_reference']))
  last['checkpoint']['derived_feature_reference']=ref
  self.assertFalse(any(p['change']['section_id']==last['section_id'] for p in suggest(self.plan)['proposals']))
 def test_no_feature_or_inconsistent_feature_does_not_invent_landmark(self):
  plan=copy.deepcopy(self.plan)
  for route in plan['routes']:
   for section in route['sections']:section['checkpoint']['derived_feature_reference']=None
  self.assertEqual(suggest(plan)['proposals'],[])
  section=next(s for s in self.plan['routes'][0]['sections'] if s['checkpoint']['derived_feature_reference']);section['checkpoint']['derived_feature_reference']['reference_until']='até uma referência inventada'
  self.assertFalse(any(p['change']['section_id']==section['section_id'] for p in suggest(self.plan)['proposals']))
 def test_saved_drafts_reduce_gaps_without_altering_path_or_approvals(self):
  proposals=suggest(self.plan)['proposals'];changes=[p['change'] for p in proposals];effective=materialize_review(self.plan,self.candidate,manual_review(self.plan,self.candidate,changes))
  old=compose_narrative(self.candidate,self.plan,method_version='narrative/3');new=compose_narrative(self.candidate,effective,method_version='narrative/3')
  count=lambda story:sum(e['kind']=='checkpoint_pending' for r in story['routes'] for e in r['events'])
  self.assertEqual(count(old)-count(new),len(proposals));self.assertFalse(new['operational'])
  for before,after in zip(self.plan['routes'],effective['routes']):self.assertEqual([s['segment_ids'] for s in before['sections']],[s['segment_ids'] for s in after['sections']])
 def test_frontend_preserves_late_user_edits_and_does_not_save_automatically(self):
  root=Path(__file__).resolve().parents[4];result=subprocess.run([str(root/'runtime/node/node.exe'),str(Path(__file__).with_name('checkpoint-suggestions-ui.cjs'))],capture_output=True,text=True,timeout=15)
  self.assertEqual(result.returncode,0,result.stderr)

class FeatureCheckpointWorkspaceTests(unittest.TestCase):
 setUp=test_cuts.CutTests.setUp
 tearDown=test_cuts.CutTests.tearDown
 def test_read_only_http_supports_base_and_review_sources(self):
  base=self.w.prepare_actions(self.key);route=base['action_plan']['routes'][0];section=route['sections'][0];action=section['actions'][0]
  review=self.w.revise_actions(base['key'],0,[{'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Comando sintético revisado.','presentation':'at_action'}],'Revisor sintético','Verificar fonte da sugestão')
  before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')}
  server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   for key in (base['key'],review['key']):
    with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/checkpoint-suggestions/{key}') as response:value=json.load(response)
    self.assertEqual(value['source_key'],key);self.assertFalse(value['sources_modified']);self.assertFalse(value['approval_granted'])
   self.assertEqual({str(p):p.read_bytes() for p in self.w.root.rglob('*.json')},before)
  finally:server.shutdown();server.server_close();thread.join(2)
