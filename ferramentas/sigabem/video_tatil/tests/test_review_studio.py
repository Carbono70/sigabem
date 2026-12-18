import unittest,numpy as np,cv2
from tatil.geometry_evidence import apply_review
from tatil.visual_motion import integrate_frames
class StudioTests(unittest.TestCase):
 def test_separate_angle_time_and_atomic_invalid(self):
  req=dict(kind='studio_junction',route_revision=1,index=0,passage_seconds=20,seconds=26,signed_turn_deg=90,lines=[])
  r=apply_review({},req,100,3,1);self.assertEqual(r['boundaries']['0']['seconds'],20);self.assertEqual(r['turns']['0']['seconds'],26)
  with self.assertRaises(ValueError):apply_review(r,dict(req,passage_seconds=30,signed_turn_deg=999),100,3,1)
  self.assertEqual(r['boundaries']['0']['seconds'],20)
 def test_undo_redo_reset(self):
  r=apply_review({},dict(kind='conditions',route_revision=0,values={'moisture':'wet'}),100,3,0)
  undone=apply_review(r,dict(kind='undo',route_revision=0),100,3,0);self.assertNotIn('conditions',undone)
  redone=apply_review(undone,dict(kind='redo',route_revision=0),100,3,0);self.assertEqual(redone['conditions']['moisture'],'wet')
  fresh=apply_review(redone,dict(kind='reset_review',route_revision=0),100,3,0);self.assertNotIn('conditions',fresh);self.assertEqual(fresh['undo_stack'],[])
 def test_planar_translation_metric(self):
  rng=np.random.default_rng(5);im=rng.integers(0,255,(300,300),dtype=np.uint8);im=cv2.GaussianBlur(im,(3,3),0)
  frames=[cv2.warpAffine(im,np.float32([[1,0,i*5],[0,1,0]]),(300,300)) for i in range(5)]
  r=integrate_frames(frames,np.arange(5)*.25,[[100,100],[200,100],[200,200],[100,200]],25)
  self.assertTrue(r['complete']);self.assertAlmostEqual(r['distance_m'],.05,delta=.005)
 def test_mixed_scale_length(self):
  from tatil.route_analysis import analyze_route
  leg=dict(segment_id='a',number=1,coordinates=[[0,0],[.001,0]],map_length_m=100)
  run=dict(run_id='test',settings={'tile_cm':30},counts={'direcional':10,'alerta':0,'indeterminado':0},blocks=[dict(id='T1',start_seconds=0,end_seconds=10,counts={'direcional':10,'alerta':0,'indeterminado':0})])
  report=analyze_route([leg],run,{'metadata':{'duration_seconds':10}},dict(scale_zones=[dict(id='z',seconds=5,end_seconds=10,tile_cm=25)]),None)
  self.assertAlmostEqual(report['rows'][0]['estimated_length_m'],2.75)
 def test_texture_loss_abstains(self):
  r=integrate_frames([np.zeros((300,300),np.uint8)]*3,[0,.25,.5],[[100,100],[200,100],[200,200],[100,200]],25)
  self.assertFalse(r['complete']);self.assertEqual(r['distance_m'],0)
if __name__=='__main__':unittest.main()
