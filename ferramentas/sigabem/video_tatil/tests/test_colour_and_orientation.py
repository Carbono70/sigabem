import unittest
import cv2,numpy as np
from synthetic_video import make_world,PALETTES
from tatil.vision import lane_features,review_preview,count_strip
from tatil.pipeline import classify_patch,capture_quality
from tatil.alerts import find_pad,pad_grid

class ColourAndOrientationTests(unittest.TestCase):
    def test_different_colours_same_physical_inventory(self):
        for colour in PALETTES:
            with self.subTest(colour=colour):
                world,end,start=make_world(16,colour)
                frame=world[end+200:end+1224]
                features=lane_features(frame)
                self.assertAlmostEqual(features['cx'],324,delta=25)
                self.assertTrue(capture_quality([frame]*10)['usable'])
                self.assertEqual(classify_patch(world[end+10:end+190,245:395])[0],'direcional')
                # Directional surfaces of any colour must not become alerts.
                self.assertIsNone(find_pad(frame))
                pad_frame=world[start-500:start+524]
                pad=find_pad(pad_frame);self.assertIsNotNone(pad)
                self.assertEqual(pad_grid(pad_frame,pad)['count'],4)
                self.assertEqual(pad['detector'],'repeated_circular_relief')
                # Count a short physical strip, independently of the route total.
                crop=world[end:end+800,190:460];gates=[[[0,0],[269,0],[134,0]],[[0,799],[269,799],[134,799]]]
                self.assertEqual(len(count_strip(crop,gates)[0])-1,4)
    def test_preview_unrotates_pixels_before_labels(self):
        source=np.zeros((160,180,3),np.uint8);source[:80,:90]=[10,80,180];source[80:,90:]=[190,40,20]
        internal=cv2.rotate(source,cv2.ROTATE_180)
        preview=review_preview(internal,[],[])
        np.testing.assert_array_equal(preview,source)
    def test_plain_colours_do_not_create_a_lane_or_alert(self):
        for base,relief in PALETTES.values():
            image=np.full((1024,576,3),base,np.uint8)
            self.assertFalse(capture_quality([image]*10)['usable'])
            self.assertIsNone(find_pad(image))

if __name__=='__main__':unittest.main()
