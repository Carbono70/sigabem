from shape_probe import *
import time
from scipy.spatial import cKDTree
for i in [0,1,30,60,108,110]:
 im=read_image(run/f'frames/frame-{i:06d}.jpg');h,w=im.shape[:2];gray=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),(0,0),1.5);started=time.perf_counter()
 circles=cv2.HoughCircles(gray,cv2.HOUGH_GRADIENT,1.5,18,param1=90,param2=40,minRadius=6,maxRadius=19)
 display=im.copy();c=[] if circles is None else circles[0]
 for x,y,r in c:cv2.circle(display,(round(x),round(y)),round(r),(0,255,0),2)
 print(i,len(c),round(time.perf_counter()-started,3),flush=True);save_image(out/f'circles-{i}.jpg',display)
