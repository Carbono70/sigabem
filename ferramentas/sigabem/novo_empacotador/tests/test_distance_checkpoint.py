import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.actions import prepare_action_plan,validate_action_plan
from novo_empacotador.distance_checkpoint import context,materialize
from novo_empacotador.reviewing import materialize_review,normalize_change,edit_key
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.reapplication import analyze_reapplication
from test_reviewing import manual_review
from test_scripting import make_candidate,add_reference
from test_actions import source_shape
from test_distance_narration import document

class DistanceCheckpointTests(unittest.TestCase):
 def test_non_tactile_policy_rejects_tactile_distance_checkpoint_except_exit(self):
  candidate=copy.deepcopy(self.candidate);candidate['package']['configuration']['effective']['configuration']['guidance']['distance_scope']='non_tactile_only'
  entry={'change':self.change}
  with self.assertRaises(ConfigurationError):materialize(self.route,self.section,entry,candidate)
  route=copy.deepcopy(self.route);section=next(s for s in route['sections'] if s['section_id']==self.section['section_id'])
  movement=next(a for a in reversed(section['actions']) if a['kind']=='traverse')
  following=next(a for s in route['sections'] for a in s['actions'] if a['kind']=='traverse' and a['start_offset']==movement['end_offset'])
  following['mode']='metric_guidance'
  self.assertEqual(materialize(route,section,entry,candidate)['status'],'draft_requires_review')
 def setUp(self):
  self.source=source_shape();ref=add_reference(self.source,offset=4,scope='topology_and_route_logic')
  ref.update(reference_kind='operational',physical_passage_confirmed=False,review_status='draft',surface=None,reviewed_by=None,reviewed_at=None)
  ref['distance'].update(review_status='draft',source='map',uncertainty_m=None)
  self.doc=document();self.doc['editorial']['templates']['checkpoint_reference']=['Referência deste trecho: {reference}.']
  self.candidate=make_candidate(self.source,self.doc);self.plan=prepare_action_plan(self.candidate,self.source)
  self.route=self.plan['routes'][0];self.section=next(s for s in self.route['sections'][:-1] if s['checkpoint']['native_candidates'])
  ref=self.section['checkpoint']['native_candidates'][0];source={k:ref[k] for k in ('entity_id','entity_revision','source_sha256')}
  self.change=dict(kind='distance_checkpoint',route_id=self.route['route_id'],section_id=self.section['section_id'],source_reference=source,context_token=digest(context(self.route,self.section,source)),basis='user_confirmed_no_landmark',basis_note='Ausência de marco confirmada para este nó sintético.',reference_name='o ponto estimado ao final do último deslocamento')
 def effective(self,changes=None):
  return materialize_review(self.plan,self.candidate,manual_review(self.plan,self.candidate,changes or [self.change]))
 def test_preserves_movements_and_marks_distance_as_unapproved(self):
  effective=self.effective();section=next(s for s in effective['routes'][0]['sections'] if s['section_id']==self.section['section_id'])
  self.assertEqual(section['actions'],self.section['actions']);metric=section['checkpoint']['distance_instruction']
  self.assertFalse(metric['physical_approval_granted']);self.assertEqual(metric['status'],'draft_requires_review')
  self.assertNotIn('selected_reference',section['checkpoint']);self.assertNotIn('instruction',section['checkpoint'])
  self.assertEqual(metric['rounding']['actual_length_m'],context(self.route,self.section,self.change['source_reference'])['last_movement_length_m'])
  self.assertTrue(validate_action_plan(effective,self.candidate))
 def test_narrative_fills_one_checkpoint_without_replacing_movement(self):
  old=compose_narrative(self.candidate,self.plan,method_version='narrative/3');new=compose_narrative(self.candidate,self.effective(),method_version='narrative/3')
  before=old['routes'][0]['events'];after=new['routes'][0]['events']
  self.assertEqual(sum(e['kind']=='checkpoint_pending' for e in before)-sum(e['kind']=='checkpoint_pending' for e in after),1)
  self.assertEqual([e for e in before if e['action_ids']],[e for e in after if e['action_ids']])
  self.assertTrue(any(e['kind']=='checkpoint_reference' and self.change['reference_name'] in e['text'] for e in after))
  self.assertFalse(new['operational'])
 def test_rejects_stale_source_or_context_and_invalid_contract(self):
  cases=[{'context_token':'wrong'},{'basis':'inferred'},{'basis_note':''},{'reference_name':'Ponto.'},{'approved':True},{'source_reference':{**self.change['source_reference'],'entity_revision':True}},{'source_reference':{**self.change['source_reference'],'source_sha256':'wrong'}}]
  for delta in cases:
   with self.subTest(delta=delta),self.assertRaises(ConfigurationError):normalize_change(self.plan,{**self.change,**delta})
 def test_final_destination_is_not_replaced(self):
  with self.assertRaises(ConfigurationError):normalize_change(self.plan,{**self.change,'section_id':self.route['sections'][-1]['section_id']})
 def test_physical_and_metric_choices_share_one_key(self):
  self.assertEqual(edit_key(self.change),edit_key(dict(kind='checkpoint_choice',route_id=self.change['route_id'],section_id=self.change['section_id'])))
 def test_disabled_metric_guidance_and_unconfigured_rounding_are_rejected(self):
  for mutation in ('disabled','no_rounding'):
   saved=copy.deepcopy(self.candidate)
   d=self.candidate['package']['configuration']['effective']['configuration']
   if mutation=='disabled':d['preparation']['allow_metric_guidance']=False
   else:d['guidance'].pop('distance_rounding')
   with self.assertRaises(ConfigurationError):self.effective()
   self.candidate=saved
 def test_manual_movement_is_not_overwritten(self):
  action=next(a for a in reversed(self.section['actions']) if a['kind']=='traverse')
  edit=dict(kind='action_text',route_id=self.route['route_id'],section_id=self.section['section_id'],action_id=action['id'],text='Comando manual.',presentation='at_action')
  with self.assertRaises(ConfigurationError):self.effective([self.change,edit])
 def test_forged_metric_data_is_rejected(self):
  for value in ('wrong',{},None):
   plan=self.effective();next(s for s in plan['routes'][0]['sections'] if s['section_id']==self.section['section_id'])['checkpoint']['distance_instruction']=value
   with self.assertRaises(ConfigurationError):validate_action_plan(plan,self.candidate)
  plan=self.effective();next(s for s in plan['routes'][0]['sections'] if s['section_id']==self.section['section_id'])['checkpoint']['distance_instruction']['physical_approval_granted']=True
  with self.assertRaises(ConfigurationError):validate_action_plan(plan,self.candidate)
 def test_legacy_narrative_refuses_new_metric_contract(self):
  with self.assertRaises(ConfigurationError):compose_narrative(self.candidate,self.effective(),method_version='narrative/2')
 def test_reapplication_requires_explicit_rebinding(self):
  review=manual_review(self.plan,self.candidate,[self.change]);effective=materialize_review(self.plan,self.candidate,review)
  record={'key':'a'*64+'-r1','revision':1,'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}
  report=analyze_reapplication(record,self.plan,self.candidate,self.source,self.plan,self.candidate,self.source)
  self.assertEqual(report['counts']['conflict'],1)
  self.assertIn('distance_checkpoint_requires_explicit_rebinding',str(report))
