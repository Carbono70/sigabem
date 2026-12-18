from shape_probe import *
from scipy.spatial import cKDTree
for i in [0,30,60,110]:
 im=read_image(run/f'frames/frame-{i:06d}.jpg');gray=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),(0,0),1.)
 dog=cv2.subtract(gray,cv2.GaussianBlur(gray,(0,0),5));_,binary=cv2.threshold(dog,10,255,cv2.THRESH_BINARY)
 contours,_=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);dots=[]
 for c in contours:
  area=cv2.contourArea(c);per=cv2.arcLength(c,True);x,y,w,h=cv2.boundingRect(c)
  if 30<area<700 and per and 4*np.pi*area/(per*per)>.45 and .6<w/max(1,h)<1.7:
   m=cv2.moments(c);dots.append((m['m10']/m['m00'],m['m01']/m['m00'],np.sqrt(area/np.pi)))
 dots=np.asarray(dots);display=im.copy();xy=dots[:,:2];delta=xy[:,None,:]-xy[None,:,:];dx=np.abs(delta[:,:,0]);dy=np.abs(delta[:,:,1]);r=dots[:,2]
 similar=(r[:,None]/r[None,:]>.55)&(r[:,None]/r[None,:]<1.8)
 horizontal=(dx>20)&(dx<65)&(dy<dx*.22)&similar
 vertical=(dy>20)&(dy<65)&(dx<dy*.22)&similar
 good=horizontal.any(1)&vertical.any(1);points=dots[good]
 for x,y,r in points:cv2.circle(display,(round(x),round(y)),round(r),(0,255,0),2)
 tree=cKDTree(points[:,:2]);unseen=set(range(len(points)));groups=[]
 while unseen:
  todo=[unseen.pop()];group=[]
  while todo:
   j=todo.pop();group.append(j);neighbors=set(tree.query_ball_point(points[j,:2],70))&unseen;unseen-=neighbors;todo+=list(neighbors)
  if len(group)>=10:
   p=points[group];box=[p[:,0].min()-20,p[:,1].min()-20,p[:,0].max()+20,p[:,1].max()+20];groups.append((len(p),box));cv2.rectangle(display,tuple(np.int32(box[:2])),tuple(np.int32(box[2:])),(255,0,0),2)
 print('groups',groups)
 print(i,len(dots));save_image(out/f'blobs-{i}.jpg',display);np.save(out/f'blobs-{i}.npy',dots)
