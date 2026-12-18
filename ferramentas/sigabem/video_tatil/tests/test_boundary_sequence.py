import unittest
from tatil.boundary_alignment import associate_boundaries,consistency_warnings
from tatil.geometry_evidence import apply_review
class BoundarySequenceTests(unittest.TestCase):
 def test_shared_alert_not_reused_after_human_anchor(self):
  legs=[{'map_length_m':n} for n in (2,72,5.6,8.5)]
  result=associate_boundaries(legs,[],[{'seconds':t} for t in (57,143.5,150.5)],{'boundaries':{'0':{'seconds':58}}},51.5,160)
  self.assertEqual([x['seconds'] for x in result],[58,143.5,150.5])
 def test_missing_event_is_labelled_interpolation_not_duplicate(self):
  result=associate_boundaries([{'map_length_m':10} for _ in range(4)],[],[{'seconds':20}],{},0,40)
  self.assertEqual(len({x['seconds'] for x in result}),3)
  self.assertTrue(any(x['source']=='map_guided_interpolation' for x in result))
 def test_human_override_preserved_despite_implausibility(self):
  r=associate_boundaries([{'map_length_m':100},{'map_length_m':1}],[],[{'seconds':50}],{'boundaries':{'0':{'seconds':1}}},0,100)
  self.assertEqual(r[0]['seconds'],1)
  w=consistency_warnings([dict(number='229',map_length_m=72,estimated_length_m=.5,directional_nominal_m=.2,interval_seconds=[56.58,57])])
  self.assertEqual(len(w),1)
 def test_batch_atomic_and_invalidation(self):
  previous={'route_revision':1,'boundaries':{'0':{'seconds':10},'2':{'seconds':40}},'turns':{'0':{'measurement':{'signed_turn_deg':45}},'2':{'measurement':{'signed_turn_deg':20}}}}
  r=apply_review(previous,dict(route_revision=1,kind='boundary_batch',marks=[12,30]),100,4,1)
  self.assertEqual(r['boundaries']['0']['source'],'human_keyboard_sequence');self.assertEqual(r['boundaries']['2']['seconds'],40)
  self.assertNotIn('0',r['turns']);self.assertIn('2',r['turns']);self.assertEqual(previous['boundaries']['0']['seconds'],10)
  with self.assertRaises(ValueError):apply_review(previous,dict(route_revision=1,kind='boundary_batch',marks=[20,45]),100,4,1)
  with self.assertRaises(ValueError):apply_review(previous,dict(route_revision=1,kind='boundary_batch',marks=[30,20]),100,4,1)
 def test_batch_finish_and_single_segment(self):
  r=apply_review({},dict(route_revision=0,kind='boundary_batch',marks=[20,40],finish_seconds=80),100,3,0)
  self.assertEqual(r['finish']['seconds'],80)
  r=apply_review({},dict(route_revision=0,kind='boundary_batch',marks=[],finish_seconds=80),100,1,0)
  self.assertEqual(r['finish']['seconds'],80)
 def test_landmark_does_not_move_boundary(self):
  r=apply_review({'route_revision':0,'boundaries':{'0':{'seconds':57}}},dict(route_revision=0,kind='segment_landmark',index=1,seconds=58,reference='first_directional'),100,3,0)
  self.assertEqual(r['boundaries']['0']['seconds'],57);self.assertEqual(r['landmarks']['1']['seconds'],58)
 def test_changed_automatic_interval_reopens_saved_segment(self):
  from tatil.route_analysis import analyze_route
  legs=[dict(segment_id=str(i),number=str(i),coordinates=[[i*.0001,0],[(i+1)*.0001,0]],map_length_m=10) for i in range(3)]
  review={'boundaries':{'0':{'seconds':20}},'segments':{'2':{'interval_seconds':[60,100],'assessment':'reviewed','counts':{'direcional':500,'alerta':0,'indeterminado':0}}}}
  r=analyze_route(legs,None,{'sha256':'a'*64,'metadata':{'duration_seconds':100}},review,None)
  # Force an old interval that conflicts with the newly associated one.
  review['segments']['2']['interval_seconds']=[99,100]
  r=analyze_route(legs,None,{'sha256':'a'*64,'metadata':{'duration_seconds':100}},review,None)
  self.assertTrue(r['rows'][2]['review_stale']);self.assertIsNone(r['rows'][2]['estimated_counts'])
  self.assertEqual(next(q for q in r['validations'] if q['id']=='segment-2')['status'],'pending')
