import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
import cv2,numpy as np
from tatil.vision import read_image,save_image
root=Path(__file__).parents[2];run=root/'data/video-tatil/runs/b8f0d9099522c4b2-86c0ee5d'
out=root/'tmp/tatil-shapes';out.mkdir(parents=True,exist_ok=True)
def feature(im):
 gray=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),(0,0),1.3)
 h,w=gray.shape;s=h/1024
 k=np.ones((1,max(9,int(41*s))),np.uint8)
 ridge=np.maximum(cv2.morphologyEx(gray,cv2.MORPH_TOPHAT,k),cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,k))
 ridge=cv2.morphologyEx(ridge,cv2.MORPH_OPEN,np.ones((max(15,int(45*s)),3),np.uint8))
 return ridge
if __name__=='__main__':
 for i in [0,10,30,60,90,110]:
  im=read_image(run/f'frames/frame-{i:06d}.jpg');ridge=feature(im);h,w=ridge.shape
  profile=ridge[int(h*.34):int(h*.73)].mean(0);kernel=np.ones(165)/165;score=np.convolve(profile,kernel,'same');score[:int(w*.23)]=0;score[int(w*.8):]=0
  cx=np.argmax(score);print(i,int(cx),float(score[cx]))
  display=im.copy();display[ridge>12]=[0,255,0];cv2.line(display,(int(cx),0),(int(cx),h-1),(255,0,0),2);save_image(out/f'lane-{i}.jpg',display)
