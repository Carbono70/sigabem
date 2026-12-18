import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import configure,ConfigurationError
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.narrative import compose_narrative,validate_narrative
from novo_empacotador.landmark_narration import EXAMPLE_PHRASES
from test_actions import source_shape
from test_distance_narration import document as old_document
from test_scripting import make_candidate


def document():
 d=old_document();d['guidance'].update(narration_style='landmark_sections',landmark_phrases=copy.deepcopy(EXAMPLE_PHRASES),distance_scope='non_tactile_only')
 d['editorial']['templates']['tactile_follow']=['Siga pelo piso tátil.']
 d['sections'].update(strategy='landmarks',landmarks_per_section=2)
 return d


def branch(source,node='n2',tactile=True,duplicate=False):
 key='branch-'+node;coords=source['nodes'][node];source['nodes'][key]=[coords[0]+.0001,coords[1]] if not duplicate else list(source['nodes']['n1'])
 edge=copy.deepcopy(source['segments'][0]);edge.update(id=key,nodeA=node,nodeB=key,piso_tatil=tactile)
 edge['geometry']={'type':'LineString','coordinates':[coords,source['nodes'][key]]}
 source['segments'].append(edge);source['editor_records'].append({'id':key,'kind':'feature','rev':1,'data':copy.deepcopy(edge)})


def story(source):
 for point in source['pois']:point['name']='Entrada '+point['id']
 c=make_candidate(source,document());p=prepare_action_plan(c,source);n=compose_narrative(c,p,method_version='narrative/6')
 return c,p,n,[e for r in n['routes'] for e in r['events']]


class LandmarkNarrationTests(unittest.TestCase):
 def test_bends_are_followed_not_spoken_as_unanchored_turns(self):
  source=source_shape(points=[[0,0],[.0001,0],[.0001,.0001],[.0002,.0001],[.0002,.0002],[.0003,.0002],[.0003,.0003],[.0004,.0003],[.0004,.0004]])
  c,p,n,events=story(source);text=' '.join(e['text'] or '' for e in events)
  self.assertNotIn('bifurcação',text);self.assertNotIn('vire',text);self.assertNotIn('Ao concluir',text)
  self.assertEqual(text.count('siga pelo piso tátil'),1);self.assertEqual(len(p['routes'][0]['sections']),1)
  self.assertFalse(any(e['kind']=='unresolved_action' for e in events));self.assertTrue(validate_narrative(n,p,c))
 def test_tactile_junction_gets_anchored_turn_and_real_checkpoint(self):
  source=source_shape(points=[[0,0],[.0001,0],[.0002,0],[.0002,.0001],[.0002,.0002],[.0002,.0003],[.0002,.0004],[.0002,.0005],[.0002,.0006]])
  branch(source);c,p,n,events=story(source);text=' '.join(e['text'] or '' for e in events)
  self.assertIn('até a próxima bifurcação',text);self.assertIn('Na bifurcação, vire à esquerda',text)
  self.assertEqual(sum(e['kind']=='checkpoint_reference' for e in events),2)
  self.assertFalse(any(e['kind']=='checkpoint_pending' for e in events));self.assertTrue(validate_narrative(n,p,c))
 def test_non_tactile_branch_does_not_become_tactile_fork(self):
  source=source_shape();branch(source,tactile=False);_,_,_,events=story(source)
  self.assertNotIn('bifurcação',' '.join(e['text'] or '' for e in events))
 def test_overlapping_geometry_is_not_a_new_physical_arm(self):
  source=source_shape();branch(source,duplicate=True);_,_,_,events=story(source)
  self.assertNotIn('bifurcação',' '.join(e['text'] or '' for e in events))
 def test_mismatched_branch_geometry_is_not_a_landmark(self):
  source=source_shape();branch(source);source['segments'][-1]['geometry']['coordinates'][0]=[20.,20.]
  _,_,_,events=story(source)
  self.assertNotIn('bifurcação',' '.join(e['text'] or '' for e in events))
 def test_two_references_are_combined_in_one_section_paragraph(self):
  source=source_shape(points=[[0,0],[.0001,0],[.0002,0],[.0002,.0001],[.0002,.0002],[.0002,.0003],[.0002,.0004],[.0002,.0005],[.0002,.0006]])
  branch(source,'n2');branch(source,'n5');c,p,n,events=story(source)
  paragraphs=[e for e in events if e['kind']=='landmark_guidance']
  self.assertEqual(len(paragraphs),2);self.assertIn('Nessa bifurcação',paragraphs[-1]['text'])
  self.assertEqual(sum('piso tátil' in e['text'] for e in paragraphs),1)
  self.assertTrue(validate_narrative(n,p,c))
 def test_gap_distances_and_warnings_are_retained(self):
  source=source_shape(changes={3:{'piso_tatil':False,'vehicle_crossing':True},4:{'piso_tatil':False}})
  c,p,n,events=story(source)
  self.assertTrue(any(e['kind']=='warning' for e in events))
  self.assertTrue(any(e['text'] and 'metros' in e['text'] for e in events if e['stage']=='section_movement'))
  self.assertTrue(validate_narrative(n,p,c));self.assertFalse(n['operational'])
 def test_incomplete_catalogue_is_rejected_without_fallback_prose(self):
  d=document();d['guidance']['landmark_phrases'].pop('junction_turn')
  with self.assertRaises(ConfigurationError):configure(d)
 def test_bad_turn_geometry_is_not_hidden_by_following_prose(self):
  source=source_shape();source['segments'][3]['geometry']['coordinates'][0]=[90.,80.]
  _,_,_,events=story(source)
  self.assertTrue(any(e['kind']=='unresolved_action' and e['text'] is None for e in events))
 def test_legacy_narration_remains_reproducible(self):
  source=source_shape();c=make_candidate(source,old_document());p=prepare_action_plan(c,source)
  a=compose_narrative(c,p,method_version='narrative/5');b=compose_narrative(c,p,method_version='narrative/5')
  self.assertEqual(a,b);self.assertTrue(any(e['kind']=='tactile_metric_movement' for r in a['routes'] for e in r['events']))
 def test_new_adaptation_reuses_only_factual_presentation_for_overview(self):
  from novo_empacotador.adaptation import adapt
  source=source_shape()
  for point in source['pois']:point['name']='Entrada '+point['id']
  d=document();d['presentation']={'include_section_count':True,'distance_rounding_m':10}
  c=make_candidate(source,d);p=prepare_action_plan(c,source);n=compose_narrative(c,p,method_version='narrative/6')
  presentation=next(e for e in n['routes'][0]['events'] if e['kind']=='route_presentation')
  new=adapt(c,p,n,source,method_version='adaptation/6');old=adapt(c,p,n,source,method_version='adaptation/4')
  self.assertEqual(new['manifest_fields']['routes'][0]['overview'],presentation['text'])
  self.assertEqual(new['manifest_fields']['routes'][0]['overview_source_event_id'],presentation['id'])
  self.assertEqual(old['manifest_fields']['routes'][0]['overview'],'')


if __name__=='__main__':unittest.main()
