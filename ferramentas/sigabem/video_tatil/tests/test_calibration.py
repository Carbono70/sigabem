import io,json,tempfile,unittest
from pathlib import Path
import cv2,numpy as np
from PIL import Image
from tatil.calibration import store_reference,read_reference,update_reference,build_calibration,appearance,compare_reference
from tatil.vision import lane_features
from tatil.pipeline import classify_patch
from tatil.alerts import find_pad
from tatil.cache import reuse_preprocessing
from synthetic_video import make_world

def encoded(image):return cv2.imencode('.png',image)[1].tobytes()

def ambiguous_frame():
    image=np.full((1024,760,3),130,np.uint8)
    for left,base,relief in [(185,(20,20,85),(70,70,180)),(430,(85,25,15),(185,80,55))]:
        for y in range(0,1024,200):
            cv2.rectangle(image,(left,y),(left+190,y+199),base,-1)
            for x in [left+12,left+70,left+128]:cv2.rectangle(image,(x,y+10),(x+35,y+190),relief,-1)
            cv2.line(image,(left,y),(left+190,y),(5,5,5),4)
    return image

class CalibrationTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.world,self.end,self.start=make_world(16,'vermelho')
    def tearDown(self):self.temp.cleanup()
    def reference(self,kind='direcional'):
        crop=self.world[self.end:self.end+200,224:424] if kind=='direcional' else self.world[self.start:self.start+400,24:424]
        return store_reference(self.root,encoded(crop),'Exemplo.png',kind)
    def test_catalog_saved_and_reusable_per_type(self):
        item=self.reference();self.assertEqual(read_reference(self.root,item['id'])['kind'],'direcional')
        self.assertEqual(self.reference()['id'],item['id'])
        config=build_calibration({'direcional':{'colour':'vermelho','reference':item['id']}},self.root)
        self.assertIn('prototypes',config['direcional']['reference'])
        with self.assertRaises(ValueError):build_calibration({'alerta':{'reference':item['id']}},self.root)
    def test_snapshot_does_not_change_after_catalog_edit(self):
        item=self.reference();before=build_calibration({'direcional':{'reference':item['id']}},self.root);saved=json.dumps(before,sort_keys=True)
        update_reference(self.root,item['id'],{'crop':[.1,.1,.9,.9],'label':'Outro enquadramento'})
        after=build_calibration({'direcional':{'reference':item['id']}},self.root)
        self.assertEqual(json.dumps(before,sort_keys=True),saved);self.assertNotEqual(before,after)
    def test_invalid_crop_and_reference_are_rejected(self):
        item=self.reference()
        for crop in [[0,0,0,1],[-.1,0,1,1],[0,0,float('nan'),1],[True,0,1,1]]:
            with self.assertRaises(ValueError):update_reference(self.root,item['id'],{'crop':crop})
        with self.assertRaises(ValueError):build_calibration({'direcional':{'reference':'../../secret'}},self.root)
        with self.assertRaises(ValueError):store_reference(self.root,b'<html>not an image</html>','bad.png','direcional')
    def test_photo_exif_orientation_and_metadata_removed(self):
        raw=Image.new('RGB',(120,80),'red');exif=Image.Exif();exif[274]=6;buffer=io.BytesIO();raw.save(buffer,format='JPEG',exif=exif)
        item=store_reference(self.root,buffer.getvalue(),'rotated.jpg','direcional');self.assertEqual((item['width'],item['height']),(80,120))
        with Image.open(self.root/(item['id']+'.png')) as image:self.assertNotIn('exif',image.info)
    def test_explicit_colour_and_photo_disambiguate_two_structured_candidates(self):
        image=ambiguous_frame();red=lane_features(image,{'colour':'vermelho'});blue=lane_features(image,{'colour':'azul'})
        self.assertLess(red['cx'],380);self.assertGreater(blue['cx'],420);self.assertTrue(red['hint_used'])
        reference=self.reference();hint=build_calibration({'direcional':{'reference':reference['id']}},self.root)['direcional']
        photo=lane_features(image,hint);self.assertLess(photo['cx'],380)
    def test_colour_cannot_create_relief_or_define_class(self):
        image=np.full((1024,576,3),(0,0,150),np.uint8)
        self.assertEqual(lane_features(image,{'colour':'vermelho'})['support'],0.)
        self.assertIsNone(find_pad(image,{'colour':'vermelho'}));self.assertEqual(classify_patch(image)[0],'indeterminado')
        frame=self.world[self.end+200:self.end+1224];self.assertIsNone(find_pad(frame,{'colour':'vermelho'}))
    def test_empty_hints_are_same_as_automatic(self):
        frame=self.world[self.end+200:self.end+1224]
        self.assertEqual(lane_features(frame),lane_features(frame,{}));self.assertEqual(build_calibration({},self.root),{})

class PreparationCacheTests(unittest.TestCase):
    def test_reuses_only_matching_video_and_sampling(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);digest='a'*64;source=root/(digest[:16]+'-old');source.mkdir();frames=source/'frames';frames.mkdir()
            (source/'result.json').write_text(json.dumps({'algorithm':'shape-joints-v2.0','video':{'sha256':digest},'settings':{'sample_fps':2.}}))
            (frames/'decoded.json').write_text(json.dumps({'sample_fps':2.,'frames':1}));(frames/'frame-000000.jpg').write_bytes(b'image')
            target=root/'new';target.mkdir();self.assertIsNone(reuse_preprocessing(root,target,digest,4.));self.assertEqual(reuse_preprocessing(root,target,digest,2.),source.name)
            self.assertEqual((target/'frames/frame-000000.jpg').read_bytes(),b'image');self.assertFalse((target/'result.json').exists())

if __name__=='__main__':unittest.main()
