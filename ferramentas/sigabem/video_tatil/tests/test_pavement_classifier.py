import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from tatil.pavement_classifier import PavementClassifier,choose,crop_regions
from tatil.surrounding_floor import FloorStore
from tatil.video import atomic_json
from tatil.vision import save_image


class PavementTests(unittest.TestCase):
    def test_abstention_and_similarity_not_probability(self):
        self.assertEqual(choose({'concrete':.25,'asphalt':.249},100)['suggested_material'],'unknown')
        self.assertEqual(choose({'vegetation':.4,'concrete':.3},100)['suggested_material'],'unknown')
        self.assertEqual(choose({'concrete':.4,'asphalt':.3},2)['suggested_material'],'unknown')
        self.assertEqual(choose({'concrete':.4,'asphalt':.3},100)['suggested_material'],'concrete')
    def test_candidate_boxes_within_frame(self):
        im=np.zeros((960,540,3),np.uint8)
        for r in crop_regions(im):
            x0,y0,x1,y1=r['box'];self.assertTrue(0<=x0<x1<=540 and 0<=y0<y1<=960)
            self.assertEqual(r['scope'],'candidate_ground_unverified')
    def test_cache_review_and_correction_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=FloorStore(root);key='a'*64;folder=store.folder(key);folder.mkdir()
            atomic_json(folder/'source.json',dict(id=key,source_path='not-read',video=dict(duration_seconds=10)))
            im=np.random.default_rng(2).integers(0,255,(480,300,3),dtype=np.uint8);image=folder/'sample.jpg';save_image(image,im)
            classifier=PavementClassifier();prediction=choose({'concrete':.4,'asphalt':.3},100)
            with patch.object(store,'frame',return_value=image),patch.object(classifier,'load'),patch.object(classifier,'predict',side_effect=lambda images:[prediction.copy() for _ in images]) as predict:
                result=classifier.analyze(store,key,4);calls=predict.call_count
                self.assertEqual(classifier.analyze(store,key,4),result);self.assertEqual(predict.call_count,calls)
                c=result['crops'][0];original=(folder/'suggestions'/(result['id']+'.json')).read_bytes()
                req=dict(revision=0,seconds=c['seconds'],points=[],material='concrete_blocks',adjacent_material='unknown',wetness='unknown',conditions=[],notes='',automatic_review=dict(prediction_id=result['id'],crop_id=c['id'],decision='corrected'))
                saved=store.save(key,req)
                self.assertEqual(saved['review']['observations'][0]['material'],'concrete_blocks')
                self.assertEqual(saved['review']['observations'][0]['automatic_review']['suggested_material'],'concrete')
                self.assertEqual((folder/'suggestions'/(result['id']+'.json')).read_bytes(),original)
                with self.assertRaises(ValueError):store.save(key,{**req,'revision':1,'automatic_review':{**req['automatic_review'],'decision':'confirmed'}})
                with self.assertRaises(ValueError):store.save(key,{**req,'revision':1,'seconds':9})

if __name__=='__main__':unittest.main()
