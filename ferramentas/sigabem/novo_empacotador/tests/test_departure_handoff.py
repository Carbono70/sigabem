"""Source-pinned handoff keeps every segment and attributes coverage exactly once."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.narrative import compose_narrative,validate_narrative
from novo_empacotador.departure_handoff import FORMAT
from novo_empacotador.reviewing import departure_context
from novo_empacotador.adaptation import adapt
from test_distance_narration import document
from test_actions import source_shape
from test_scripting import add_text,make_candidate


def material():
 points=[[0,0],[.0001,0],[.0001,.0001],[.0002,.0001],[.0002,.0002],[.0003,.0002],[.0003,.0003],[.0004,.0003],[.0004,.0004]]
 source=source_shape(points=points)
 add_text(source,'departure',target='o',purpose='exit_guidance',text='Saia pela porta e siga até o ponto comum de partida.',review_status='approved',fact_check_status='confirmed',reviewed_by='Revisor sintético',reviewed_at='2026-11-23T12:00:00+00:00')
 candidate=make_candidate(source,document());plan=prepare_action_plan(candidate,source,native_selection_version=2)
 route=plan['routes'][0];first=route['sections'][0]['actions'][0];text=next(t for t in route['native_texts']['inventory'] if t['selected'] and t['purpose']=='exit_guidance')
 binding={'format':FORMAT,'route_id':route['route_id'],'departure_token':departure_context(route)['token'],
  'text_id':text['entity_id'],'text_revision':text['text_revision'],'text_hash':text['text_hash'],
  'convergence_node_id':first['end_node'],'covered_action_ids':[first['id']],
  'incoming_oriented_segment':copy.deepcopy(first['oriented_segments'][-1]),'actor':'Integração sintética',
  'reason':'O texto sintético cobre o primeiro movimento até o ponto comum.','created_at':'2026-11-23T12:00:00+00:00'}
 return source,candidate,plan,binding

class DepartureHandoffTests(unittest.TestCase):
 def setUp(self):self.source,self.candidate,self.plan,self.binding=material()
 def story(self,binding=None):return compose_narrative(self.candidate,self.plan,method_version='narrative/4',departure_handoffs=[binding or self.binding])
 def test_coverage_moves_to_native_prose_without_changing_plan_or_path(self):
  before=copy.deepcopy((self.candidate,self.plan));story=self.story();aid=self.binding['covered_action_ids'][0]
  events=story['routes'][0]['events'];covered=[e for e in events if aid in e['action_ids']]
  self.assertEqual(len(covered),1);self.assertEqual(covered[0]['kind'],'native_text');self.assertEqual(covered[0]['stage'],'before_route')
  self.assertFalse(any(e['kind']=='initial_orientation_pending' for e in events));self.assertTrue(any(p['code']=='departure_handoff_requires_editorial_and_field_review' for p in story['routes'][0]['pending']))
  self.assertEqual((self.candidate,self.plan),before);self.assertTrue(validate_narrative(story,self.plan,self.candidate));self.assertFalse(story['operational'])
 def test_next_turn_starts_at_common_point_and_keeps_incoming_geometry(self):
  story=self.story();turn=next(e for e in story['routes'][0]['events'] if e['kind']=='distance_anchored_turn')
  self.assertIn(turn['text'],['Neste ponto, vire à esquerda.','Neste ponto, vire à direita.','Neste ponto, siga em frente.'])
  self.assertEqual(turn['evidence']['incoming_oriented_segment'],self.binding['incoming_oriented_segment']);self.assertFalse(turn['evidence']['checkpoint_between'])
 def test_old_method_and_unbound_route_do_not_change(self):
  before=compose_narrative(self.candidate,self.plan,method_version='narrative/3');self.story()
  self.assertEqual(before,compose_narrative(self.candidate,self.plan,method_version='narrative/3'))
  with self.assertRaises(ConfigurationError):compose_narrative(self.candidate,self.plan,method_version='narrative/3',departure_handoffs=[self.binding])
 def test_stale_text_context_node_direction_and_extra_approval_are_rejected(self):
  for changes in ({'text_hash':'wrong'},{'text_revision':99},{'departure_token':'wrong'},{'convergence_node_id':'wrong'},{'incoming_oriented_segment':{'segment_id':'e0','direction':'reverse'}},{'covered_action_ids':[]},{'approved':True},{'created_at':'2026-11-23'}):
   with self.subTest(changes=changes),self.assertRaises(ConfigurationError):self.story({**self.binding,**changes})
 def test_duplicate_or_empty_bindings_are_rejected(self):
  for bindings in ([],[self.binding,self.binding]):
   with self.assertRaises(ConfigurationError):compose_narrative(self.candidate,self.plan,method_version='narrative/4',departure_handoffs=bindings)
 def test_unreviewed_native_text_is_not_accepted(self):
  text=next(t for t in self.plan['routes'][0]['native_texts']['inventory'] if t['entity_id']==self.binding['text_id']);text['record']['fact_check_status']='unverified'
  with self.assertRaises(ConfigurationError):self.story()
 def test_prefix_warning_or_composite_cannot_be_silently_dropped(self):
  section=self.plan['routes'][0]['sections'][0]
  section['warning_clips']=[{'event':{'offset':0}}]
  with self.assertRaises(ConfigurationError):self.story()
  section['warning_clips']=[]
  section['action_clips']=[{'action_ids':self.binding['covered_action_ids']}]
  with self.assertRaises(ConfigurationError):self.story()
 def test_adapter_preserves_coverage_lineage_and_requires_consumer_validation(self):
  story=self.story();result=adapt(self.candidate,self.plan,story,self.source,method_version='adaptation/5')
  self.assertEqual(result['departure_handoffs'],[self.binding]);self.assertEqual(result['source_events'],story['routes'])
  self.assertTrue(result['coverage']['complete']);self.assertTrue(any(b['code']=='departure_handoff_consumer_validation_required' for b in result['blockers']))
  self.assertEqual(result['manifest_fields']['routes'][0]['oriented_path'],self.candidate['package']['pairs'][0]['routes'][0]['oriented_segments'])
  with self.assertRaises(ConfigurationError):adapt(self.candidate,self.plan,story,self.source,method_version='adaptation/4')
 def test_forged_native_coverage_is_rejected(self):
  story=self.story();event=next(e for e in story['routes'][0]['events'] if e['action_ids']==self.binding['covered_action_ids']);event['evidence'].pop('departure_handoff')
  with self.assertRaises(ConfigurationError):validate_narrative(story,self.plan,self.candidate)
