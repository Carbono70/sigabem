import unittest,tempfile,copy
from pathlib import Path
import cv2,numpy as np
from tatil.surrounding_floor import width_measurement,FloorStore
from tatil.video import atomic_json

class FloorTests(unittest.TestCase):
    def test_projective_width_and_laterals(self):
        real=np.array([[0,0],[25,0],[25,25],[0,25],[-50,12.5],[75,12.5]],np.float32)
        h=np.array([[2,.3,220],[.1,1.5,90],[.001,.002,1]],float)
        image=cv2.perspectiveTransform(real[None],h)[0]
        m=width_measurement(image.tolist(),25)
        self.assertAlmostEqual(m['width_cm'],125,places=1);self.assertAlmostEqual(m['left_margin_cm'],50,places=1);self.assertAlmostEqual(m['right_margin_cm'],50,places=1)
    def test_reject_non_transverse_and_bad_reference(self):
        p=[[100,100],[150,100],[150,150],[100,150],[0,125],[250,125]]
        for bad in [p[:5],[[100,100]]*6,p[:4]+[[0,125],[250,230]],p[:4]+[[120,125],[250,125]]]:
            with self.assertRaises(ValueError):width_measurement(bad,25)
        with self.assertRaises(ValueError):width_measurement(p,float('nan'))
    def test_review_unknown_material_no_measure_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=FloorStore(tmp);key='a'*64;folder=s.folder(key);folder.mkdir();atomic_json(folder/'source.json',dict(id=key,video=dict(duration_seconds=10),source_path='unused'))
            cv2.imwrite(str(folder/'frame-1.000.jpg'),np.zeros((300,400,3),np.uint8))
            req=dict(revision=0,seconds=1,material='unknown',adjacent_material='stone_mosaic',wetness='wet',conditions=['ponding'],notes='Imagem insuficiente',points=[])
            r=s.save(key,req);self.assertIsNone(r['review']['observations'][0]['measurement']);self.assertEqual(r['review']['observations'][0]['assessment_source'],'visual_review')
            with self.assertRaises(ValueError):s.save(key,req)
            req.update(revision=1,points=[[100,100],[150,100],[150,150],[100,150],[0,125],[250,125]],tile_cm=25)
            self.assertEqual(s.save(key,req)['review']['observations'][1]['measurement']['width_cm'],125)
            with self.assertRaises(ValueError):s.folder('../unsafe')

    def test_overall_independent_history_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=FloorStore(tmp);key='b'*64;folder=store.folder(key);folder.mkdir()
            atomic_json(folder/'source.json',dict(id=key,video=dict(duration_seconds=10),source_path='unused'))
            cv2.imwrite(str(folder/'frame-1.000.jpg'),np.zeros((300,400,3),np.uint8))
            req=dict(revision=0,material='concrete',adjacent_material='unknown',wetness='mixed',coverage='partial',variations='Transição aos 5 s',general_conditions='Desgaste pontual',notes='')
            first=store.save_overall(key,req)['review']
            self.assertEqual(first['observations'],[])
            with self.assertRaises(ValueError):store.save_overall(key,req)
            frame=dict(revision=1,seconds=1,material='asphalt',adjacent_material='unknown',wetness='dry',conditions=[],notes='',points=[])
            second=store.save(key,frame)['review']
            self.assertEqual(second['overall'],first['overall'])
            req.update(revision=2,material='mixed')
            third=store.save_overall(key,req)['review']
            self.assertEqual(third['observations'],second['observations'])
            self.assertEqual(len(third['overall_history']),2)
            self.assertEqual(store.detail(key)['review']['overall']['material'],'mixed')
            for change in [dict(material='invalid'),dict(notes='x'*4001),dict(coverage='invalid')]:
                with self.assertRaises(ValueError):store.save_overall(key,dict(req,revision=3,**change))

if __name__=='__main__':unittest.main()


