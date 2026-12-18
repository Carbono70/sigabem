import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from tatil.vision import read_image,lane_features,save_image
from tatil.pipeline import capture_quality
from tatil.alerts import find_pad,pad_grid
from tatil.geometry import Frames
import cv2
root=Path(__file__).parents[2]
for key in ['b8f0d9099522c4b2-86c0ee5d','767ec658f94c3aa4-86c0ee5d','3090b8cd6a5620d9-fab3ccb6']:
 files=sorted((root/'data/video-tatil/runs'/key/'frames').glob('frame-*.jpg'))
 if not files:continue
 print(key,capture_quality(Frames(files)),flush=True)
 if key.startswith('b8'):
  for i in [0,30,60,110]:
   image=read_image(files[i]);pad=find_pad(image);print(i,lane_features(image),pad,pad_grid(image,pad) if pad else None,flush=True)
   if pad:
    x,y,w,h=pad['bbox'];cv2.rectangle(image,(x,y),(x+w,y+h),(0,255,0),2);save_image(root/f'tmp/tatil-shapes/pad-{i}.jpg',image)
