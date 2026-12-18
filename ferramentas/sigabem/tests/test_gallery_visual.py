import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gallery_vision import redact,protected_image,protected_video,mask_signature,safe_video_for_store
from gallery_visual_service import validate_box,privacy,review
from server import Problem,Store
from gallery_service import Gallery

class VisualTest(unittest.TestCase):
    def test_video_processes_each_output_frame_and_preserves_source(self):
        import cv2,numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.mp4';writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*'mp4v'),12,(128,128))
            for i in range(12):writer.write(np.random.default_rng(i).integers(0,255,(128,128,3),dtype=np.uint8))
            writer.release();original=source.read_bytes();calls=[]
            def detect(_,im):calls.append(1);return [[0,0,1,1]]
            fake=type('Detector',(),{'detect':detect})()
            with patch('gallery_vision.detector',return_value=fake):output,report=protected_video(root,source,'b'*64)
            cap=cv2.VideoCapture(str(output));count=0
            while True:
                ok,frame=cap.read()
                if not ok:break
                self.assertLess(float(frame.std()),10);count+=1
            cap.release();self.assertGreater(count,0);self.assertEqual(count,report['frames_processed']);self.assertEqual(count,len(calls));self.assertEqual(original,source.read_bytes())

    def test_redaction_preserves_original_and_outside_region(self):
        import numpy as np
        image=np.random.default_rng(1).integers(0,255,(100,100,3),dtype=np.uint8);original=image.copy()
        result=redact(image,[[.2,.2,.4,.4]])
        self.assertTrue(np.array_equal(image,original));self.assertTrue(np.array_equal(result[:20],original[:20]));self.assertFalse(np.array_equal(result[20:60,20:60],original[20:60,20:60]))

    def test_cache_separates_manual_masks_and_never_changes_source(self):
        import cv2,numpy as np,hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'original.jpg';cv2.imwrite(str(source),np.random.default_rng(2).integers(0,255,(100,100,3),dtype=np.uint8));before=source.read_bytes()
            fake=type('Detector',(),{'detect':lambda _,im:[]})()
            with patch('gallery_vision.detector',return_value=fake):
                a,_=protected_image(root,source,'a'*64);b,r=protected_image(root,source,'a'*64,[{'bbox':[0,0,1,1]}])
            self.assertNotEqual(a,b);self.assertNotEqual(a.read_bytes(),b.read_bytes());self.assertEqual(before,source.read_bytes());self.assertTrue(r['original_preserved'])

    def test_invalid_boxes_and_times_rejected(self):
        for box in ([0,0,0,1],[0,0,2,1],[float('nan'),0,1,1],[True,0,1,1]):
            with self.assertRaises(ValueError):validate_box(box)
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'editor');g=Gallery(store)
            (g.root/'videos/entrada/test.mp4').write_bytes(b'video');g.repository.scan();e=g.repository.list()['items'][0]
            with self.assertRaises(Problem):privacy(g,{'media_id':e['id'],'expected_rev':e['rev'],'action':'mask','bbox':[0,0,1,1],'start_s':2,'end_s':1})
            with self.assertRaises(Problem):review(g,{'media_id':e['id'],'expected_rev':e['rev'],'action':'save','category':'face','bbox':[0,0,1,1],'seconds':2,'end_s':1})
            with self.assertRaises(Problem):safe_video_for_store(store,e['data']['media_hash'])
            privacy(g,{'media_id':e['id'],'expected_rev':e['rev'],'action':'mask','bbox':[0,0,1,1],'start_s':0,'end_s':2})
            current=g.repository.list()['items'][0];self.assertEqual(current['data']['privacy_review']['status'],'pending')
            with self.assertRaises(Problem):privacy(g,{'media_id':e['id'],'expected_rev':e['rev'],'action':'mask','bbox':[0,0,1,1]})

if __name__=='__main__':unittest.main()
