"""Triage is source-bound and retains oriented contexts without approving them."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.narrative_audit import audit,render
from test_distance_narration import material

class NarrativeAuditTests(unittest.TestCase):
 def setUp(self):
  self.candidate,self.plan=material();self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3')
 def report(self):return audit(self.candidate,self.plan,self.story)
 def test_preserves_sources_and_counts_every_pending_occurrence(self):
  before=copy.deepcopy((self.candidate,self.plan,self.story));r=self.report()
  self.assertEqual((self.candidate,self.plan,self.story),before)
  self.assertEqual(r['counts']['checkpoint_occurrences'],sum(e['kind']=='checkpoint_pending' for route in self.story['routes'] for e in route['events']))
  self.assertEqual(r['counts']['initial_orientation_occurrences'],len(self.plan['routes']))
  self.assertFalse(r['approval_granted']);self.assertFalse(r['operational'])
 def test_final_checkpoint_does_not_become_generic_distance_closing(self):
  r=self.report();final=[g for g in r['checkpoints'] if g['context']['outgoing'] is None]
  self.assertTrue(final)
  self.assertTrue(all(g['context']['category']=='destination_requires_closing' for g in final))
  self.assertFalse(any(o['distance_closing_candidate'] for g in final for o in g['occurrences']))
 def test_rejected_source_description_is_retained_not_interpreted_as_landmark(self):
  self.plan['routes'][0]['sections'][0]['checkpoint']['native_candidates']=[{'entity_id':'no-landmark','reference_description':'Não há marco perceptível.','issues':['physical_reference_review_pending']}]
  self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3');r=self.report()
  rows=[o for g in r['checkpoints'] for o in g['occurrences'] if o['ineligible_references']]
  self.assertTrue(rows);self.assertEqual(rows[0]['ineligible_references'][0]['reference']['reference_description'],'Não há marco perceptível.')
  self.assertFalse(rows[0]['distance_closing_approved']);self.assertIn('Não há marco perceptível.',render(r))
 def test_derived_feature_is_a_selection_candidate_not_automatic_text(self):
  self.plan['routes'][0]['sections'][0]['checkpoint']['derived_feature_reference']={'reference_until':'até o final da rampa'}
  self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3');r=self.report()
  groups=[g for g in r['checkpoints'] if g['context']['category']=='reference_available_requires_selection']
  self.assertTrue(groups);self.assertFalse(groups[0]['occurrences'][0]['distance_closing_candidate'])
 def test_no_handoff_inferred_from_prose(self):
  self.plan['routes'][0]['native_texts']['inventory'].append({'selected':True,'purpose':'exit_guidance','entity_id':'synthetic','entity_revision':1,'text_revision':1,'text_hash':'x','scope':'access','record':{'text':'Siga até a bifurcação.'}})
  self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3')
  self.assertEqual(self.report()['departure_handoffs'],[])
 def test_convergence_evidence_identifies_prefix_without_skipping_actions(self):
  route=self.plan['routes'][0];movement=next(a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse')
  route['native_texts']['inventory'].append({'selected':True,'purpose':'exit_guidance','entity_id':'synthetic','entity_revision':1,'text_revision':1,'text_hash':'x','scope':'access','record':{'evidence_refs':[{'convergence_node_id':movement['end_node']}]}})
  self.story=compose_narrative(self.candidate,self.plan,method_version='narrative/3');r=self.report();h=r['departure_handoffs'][0]
  self.assertEqual(h['prefix_action_ids'],[movement['id']]);self.assertFalse(h['executable']);self.assertEqual(h['prefix_actual_length_m'],movement['length_m'])
  self.assertTrue(any(movement['id'] in e['action_ids'] for e in self.story['routes'][0]['events']))
 def test_stale_narrative_source_hash_is_rejected(self):
  self.story['action_plan_sha256']='wrong'
  with self.assertRaises(ConfigurationError):self.report()
