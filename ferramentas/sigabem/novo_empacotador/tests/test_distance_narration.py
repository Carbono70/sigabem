"""Calculated movement drafts retain anchors, warnings and unresolved checkpoints."""
import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,configure
from novo_empacotador.distance_narration import rounded,settings
from novo_empacotador.narrative import compose_narrative,validate_narrative
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.workspace import Workspace
from test_actions import source_shape,fixture_toml
from test_scripting import editorial_config,make_candidate


def document():
 d=editorial_config();d['preparation']={'allow_metric_guidance':True}
 d['guidance']={'distance_rounding':{'step_m':5,'threshold_m':10}}
 d['editorial']['templates'].update(tactile_distance=['Siga pelo piso tátil por {distance}.'],turn_after_distance=['Ao concluir esse deslocamento, {action}.'],turn_at_section_start=['Neste ponto, {action}.'])
 return d


def material():
 points=[[0,0],[.0001,0],[.0001,.0001],[.0002,.0001],[.0002,.0002],[.0003,.0002],[.0003,.0003],[.0004,.0003],[.0004,.0004]]
 source=source_shape(points=points);d=document();candidate=make_candidate(source,d)
 return candidate,prepare_action_plan(candidate,source)


class DistanceNarrationTests(unittest.TestCase):
 def test_non_tactile_scope_reuses_tactile_phrase_without_losing_turns(self):
  d=document();d['guidance']['distance_scope']='non_tactile_only';d['editorial']['templates']['tactile_follow']=['Siga pelo piso tátil.']
  source=source_shape();candidate=make_candidate(source,d);plan=prepare_action_plan(candidate,source)
  story=compose_narrative(candidate,plan,method_version='narrative/5')
  events=[e for r in story['routes'] for e in r['events']]
  moves=[e for e in events if e['kind']=='tactile_follow_movement']
  self.assertTrue(moves);self.assertEqual({e['text'] for e in moves},{'Siga pelo piso tátil.'})
  self.assertFalse(any(e['kind']=='tactile_metric_movement' for e in events))
  self.assertFalse(any(e['kind']=='unresolved_action' for e in events));self.assertTrue(validate_narrative(story,plan,candidate))
 def test_non_tactile_scope_keeps_distance_outside_tactile_path(self):
  d=document();d['guidance']['distance_scope']='non_tactile_only';d['editorial']['templates']['tactile_follow']=['Siga pelo piso tátil.']
  source=source_shape(changes={3:{'piso_tatil':False,'vehicle_crossing':True}});candidate=make_candidate(source,d);plan=prepare_action_plan(candidate,source)
  story=compose_narrative(candidate,plan,method_version='narrative/5');events=[e for r in story['routes'] for e in r['events']]
  metric=[e for e in events if e['kind']=='metric_movement']
  self.assertTrue(metric);self.assertTrue(all('metro' in e['text'] for e in metric))
  self.assertTrue(any(e['kind']=='warning' for e in events));self.assertFalse(any(e['kind']=='tactile_metric_movement' for e in events))
 def test_invalid_distance_scope_is_rejected(self):
  d=document();d['guidance']['distance_scope']='typo'
  with self.assertRaises(ConfigurationError):configure(d)
 def test_rounding_matches_chosen_rule_without_changing_actual_values(self):
  parameters={'step_m':5,'threshold_m':10}
  for actual,expected,step in [(21.03,20,5),(19,20,5),(12.5,15,5),(10,10,5),(9.4,9,1),(2.835,3,1),(.7,.7,1)]:
   value,evidence=rounded(actual,parameters);self.assertEqual(value,expected);self.assertEqual(evidence['actual_length_m'],actual);self.assertEqual(evidence['rounding_step_m'],step)
 def test_invalid_rounding_settings_are_rejected(self):
  for parameters in ({'step_m':4,'threshold_m':10},{'step_m':True,'threshold_m':10},{'step_m':5,'threshold_m':9},{'step_m':5,'threshold_m':10,'extra':True}):
   d=document();d['guidance']['distance_rounding']=parameters
   with self.assertRaises(ConfigurationError):configure(d)
 def test_known_tactile_moves_and_turns_get_text_with_exact_action_coverage(self):
  candidate,plan=material();before=copy.deepcopy((candidate,plan));story=compose_narrative(candidate,plan,method_version='narrative/3')
  events=[e for r in story['routes'] for e in r['events']]
  self.assertTrue(any(e['kind']=='tactile_metric_movement' for e in events));self.assertTrue(any(e['kind']=='distance_anchored_turn' for e in events))
  self.assertFalse(any(e['kind']=='unresolved_action' for e in events));self.assertEqual((candidate,plan),before);self.assertTrue(validate_narrative(story,plan,candidate))
  for e in events:
   if e['kind']=='distance_anchored_turn':self.assertFalse(e['evidence']['physical_reference_invented']);self.assertIn('incoming_movement_id',e['evidence'])
   if e['kind']=='tactile_metric_movement':self.assertIn('actual_length_m',e['evidence']);self.assertTrue(e['evidence']['length_sources'])
  self.assertFalse(story['operational']);self.assertEqual(story['approval']['field'],'not_evaluated')
 def test_checkpoints_and_initial_heading_remain_pending(self):
  candidate,plan=material();story=compose_narrative(candidate,plan,method_version='narrative/3')
  kinds=[e['kind'] for r in story['routes'] for e in r['events']]
  self.assertIn('checkpoint_pending',kinds);self.assertIn('initial_orientation_pending',kinds)
 def test_legacy_method_does_not_fill_new_draft_instructions(self):
  candidate,plan=material();story=compose_narrative(candidate,plan,method_version='narrative/2')
  self.assertTrue(any(e['kind']=='unresolved_action' for r in story['routes'] for e in r['events']))
  self.assertFalse(any(e['kind']=='tactile_metric_movement' for r in story['routes'] for e in r['events']))
 def test_missing_template_never_creates_hidden_text_or_unanchored_turn(self):
  d=document();d['editorial']['templates'].pop('tactile_distance');source=source_shape();candidate=make_candidate(source,d);plan=prepare_action_plan(candidate,source)
  story=compose_narrative(candidate,plan,method_version='narrative/3')
  self.assertTrue(any(e['kind']=='unresolved_action' for r in story['routes'] for e in r['events']))
 def test_disabled_metric_guidance_keeps_unresolved_actions(self):
  d=document();d['preparation']['allow_metric_guidance']=False;source=source_shape();candidate=make_candidate(source,d);plan=prepare_action_plan(candidate,source)
  story=compose_narrative(candidate,plan,method_version='narrative/3')
  self.assertFalse(any(e['kind']=='tactile_metric_movement' for r in story['routes'] for e in r['events']))
 def test_unknown_direction_stays_pending(self):
  candidate,plan=material();turn=next(a for r in plan['routes'] for s in r['sections'] for a in s['actions'] if a['kind']=='turn')
  turn.update(classification='unknown',canonical_action=None);turn['geometry']['status']='unknown'
  story=compose_narrative(candidate,plan,method_version='narrative/3')
  event=next(e for r in story['routes'] for e in r['events'] if turn['id'] in e['action_ids']);self.assertIsNone(event['text'])
 def test_turn_with_broken_incoming_anchor_is_not_narrated(self):
  candidate,plan=material();turn=next(a for r in plan['routes'] for s in r['sections'] for a in s['actions'] if a['kind']=='turn');turn['incoming_segment_id']='foreign'
  story=compose_narrative(candidate,plan,method_version='narrative/3')
  self.assertIsNone(next(e for r in story['routes'] for e in r['events'] if turn['id'] in e['action_ids'])['text'])
 def test_warning_stays_before_movement_at_same_offset(self):
  d=document();source=source_shape(changes={3:{'piso_tatil':False,'vehicle_crossing':True}});candidate=make_candidate(source,d);plan=prepare_action_plan(candidate,source)
  story=compose_narrative(candidate,plan,method_version='narrative/3')
  for route in story['routes']:
   for i,e in enumerate(route['events']):
    if e['kind']=='warning':
     later=[j for j,x in enumerate(route['events']) if x['stage']=='section_movement' and x['section_id']==e['section_id'] and x['offset']==e['offset'] and x['action_ids']]
     self.assertTrue(all(i<j for j in later))
 def test_configuration_catalogue_does_not_read_map_or_candidate_files(self):
  with tempfile.TemporaryDirectory() as folder:
   w=Workspace(folder);(w.root/'maps/broken.json').write_text('invalid json');(w.root/'candidates/broken.json').write_text('invalid json')
   result=w.catalogue(kinds=('configurations',));self.assertEqual(result['issues'],[])
   self.assertEqual(len(w.catalogue()['issues']),2)
   with self.assertRaises(ConfigurationError):w.catalogue(kinds=('../outside',))

if __name__=='__main__':unittest.main()
