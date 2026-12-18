import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tatil.junction_learning import predict,sample_labels,train,descriptor
import cv2,numpy as np
class LearningTests(unittest.TestCase):
 def examples(self):
  return [dict(id=str(i),video='source',label=1,feature=[1.,0.],angle_bias=5+i) for i in range(3)]+[dict(id='n'+str(i),video='source',label=0,feature=[0.,1.]) for i in range(2)]
 def test_excludes_entire_video(self):
  r=predict([1.,0.],self.examples(),'source');self.assertEqual(r['eligible_examples'],0);self.assertFalse(r['detected'])
 def test_contrasting_examples_and_abstention(self):
  e=self.examples();self.assertTrue(predict([1.,0.],e,'new')['detected']);self.assertFalse(predict([0.,1.],e,'new')['detected']);self.assertFalse(predict([1.,0.],e[:3],'new')['detected']);self.assertEqual(predict([1.,0.],e,'new')['angle_bias_deg'],6)
 def test_inconsistent_angle_corrections_abstain(self):
  e=self.examples();e[0]['angle_bias']=60;self.assertNotIn('angle_bias_deg',predict([1.,0.],e,'new'))
 def test_current_labels_replace_old_times(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);media=root/'video';media.touch();state=SimpleNamespace(root=root);review={'boundaries':{'0':{'seconds':12}},'turns':{}}
   with patch('tatil.junction_learning.reviewed_sources',return_value=[('e','sha',media,review)]):
    self.assertEqual(sample_labels(state)[0]['seconds'],12);review['boundaries']['0']['seconds']=20;self.assertEqual(sample_labels(state)[0]['seconds'],20);review['decisions']={'boundary-0':'rejected'};self.assertEqual(sample_labels(state),[])
 def test_training_versions_and_no_training_accuracy(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);image=root/'test.png';cv2.imwrite(str(image),np.random.default_rng(5).integers(0,255,(160,100,3),dtype=np.uint8));state=SimpleNamespace(root=root,floor=SimpleNamespace(prepare=lambda p:{'id':'sha'},frame=lambda sha,t:image))
   labels=[dict(id=str(i),video='same',path=str(image),seconds=i,label=int(i<3),angle=None) for i in range(5)]
   with patch('tatil.junction_learning.sample_labels',return_value=labels):
    r=train(state);self.assertEqual(r['examples'],5);self.assertEqual(r['audit']['evaluated'],0);self.assertTrue((root/'junction-learning/versions'/(r['revision']+'.json')).exists());self.assertEqual(len(descriptor(image)),192);self.assertEqual(r['revision'],train(state)['revision'])
if __name__=='__main__':unittest.main()
