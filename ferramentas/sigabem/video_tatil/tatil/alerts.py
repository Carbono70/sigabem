"""Alert candidates from repeated circular relief, independent of pavement hue."""
import cv2,numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree


def circular_groups(gray):
    """Require repeated circles along two axes, not just isolated round spots."""
    h,w=gray.shape;s=h/1024;gray=cv2.GaussianBlur(gray,(0,0),max(.6,s))
    background=cv2.GaussianBlur(gray,(0,0),max(2,5*s));groups=[]
    for response in (cv2.subtract(gray,background),cv2.subtract(background,gray)):
        _,binary=cv2.threshold(response,10,255,cv2.THRESH_BINARY)
        contours,_=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);dots=[]
        for c in contours:
            area=cv2.contourArea(c);per=cv2.arcLength(c,True);x,y,bw,bh=cv2.boundingRect(c)
            if 30*s*s<area<700*s*s and per and 4*np.pi*area/(per*per)>.45 and .6<bw/max(1,bh)<1.7:
                m=cv2.moments(c);dots.append((m['m10']/m['m00'],m['m01']/m['m00'],np.sqrt(area/np.pi)))
        if len(dots)<12:continue
        dots=np.asarray(dots);delta=dots[:,None,:2]-dots[None,:,:2];dx=np.abs(delta[:,:,0]);dy=np.abs(delta[:,:,1]);r=dots[:,2]
        similar=(r[:,None]/r[None,:]>.55)&(r[:,None]/r[None,:]<1.8)
        horizontal=(dx>20*s)&(dx<75*s)&(dy<dx*.22)&similar
        vertical=(dy>20*s)&(dy<75*s)&(dx<dy*.22)&similar
        good=horizontal.any(1)&vertical.any(1);points=dots[good]
        if len(points)<12:continue
        tree=cKDTree(points[:,:2]);unseen=set(range(len(points)))
        while unseen:
            todo=[unseen.pop()];indices=[]
            while todo:
                j=todo.pop();indices.append(j);neighbors=set(tree.query_ball_point(points[j,:2],90*s))&unseen;unseen-=neighbors;todo+=list(neighbors)
            if len(indices)<12:continue
            group=points[indices];span=np.ptp(group[:,:2],axis=0)
            if span[0]<w*.12 or span[1]<h*.07:continue
            # Pitch of neighbouring dots locates the outer border; it never
            # becomes a physical tile count. Tiles are split by joints later.
            delta=group[:,None,:2]-group[None,:,:2];a=np.abs(delta[:,:,0]);b=np.abs(delta[:,:,1]);dist=np.sqrt(a*a+b*b)
            axis=((a>20*s)&(a<75*s)&(b<a*.22))|((b>20*s)&(b<75*s)&(a<b*.22))
            nearest=np.min(np.where(axis,dist,np.inf),axis=1);pitch=float(np.median(nearest[np.isfinite(nearest)]))
            # Isolated paving marks can connect to the edge of a real pad.
            # Keep rows supported by several circles before estimating borders.
            row_density=np.exp(-.5*(b/max(1,pitch*.25))**2).sum(1)
            group=group[row_density>=max(2.6,float(row_density.max())*.35)]
            if len(group)>=12:groups.append((group,pitch))
    return groups


def snap_border(gray,guess,lo,hi,pitch):
    """Find a continuous transverse joint near the outer row of relief dots."""
    h,w=gray.shape
    if guess<=2 or guess>=h-2:return (0.,float(np.clip(guess,0,h-1))),0.
    lo=max(0,int(lo));hi=min(w,int(hi));xs=np.arange(lo,hi,2,dtype=np.float32)
    if len(xs)<5:return (0.,float(np.clip(guess,0,h-1))),0.
    ys=np.arange(max(0,int(guess-pitch*.75)),min(h,int(guess+pitch*.75)+1),dtype=np.float32)
    dark=cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,np.ones((17,1),np.uint8));mid=float(xs.mean());best=(-1,0.,guess)
    for slope in np.linspace(-.15,.15,21):
        mx=np.broadcast_to(xs[None,:],(len(ys),len(xs))).copy();my=(ys[:,None]+slope*(xs[None,:]-mid)).astype(np.float32)
        values=cv2.remap(dark,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        score=gaussian_filter1d(np.quantile(values,.35,axis=1),1.)
        score*=1-.15*np.abs(ys-guess)/max(pitch,1)
        index=int(np.argmax(score))
        if score[index]>best[0]:best=(float(score[index]),float(slope),float(ys[index]))
    strength,slope,y=best
    if strength<4:return (0.,float(np.clip(guess,0,h-1))),strength
    return (slope,y-slope*mid),strength


def find_pad(image,hint=None):
    h,w=image.shape[:2];gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY);groups=circular_groups(gray)
    if not groups:return None
    similarity=None
    if hint:
        from .calibration import appearance
        similarity=appearance(image,hint)
    def rank(item):
        points=item[0];score=len(points)
        if similarity is not None:
            xy=np.round(points[:,:2]).astype(int);score*=1+.5*float(similarity[np.clip(xy[:,1],0,h-1),np.clip(xy[:,0],0,w-1)].mean())
        return score
    points,pitch=max(groups,key=rank);xy=points[:,:2]
    left,top=xy.min(0)-pitch*.45;right,bottom=xy.max(0)+pitch*.45
    inset=(right-left)*.08
    top_line,top_strength=snap_border(gray,top,left+inset,right-inset,pitch)
    bottom_line,bottom_strength=snap_border(gray,bottom,left+inset,right-inset,pitch)
    left_line,_=snap_border(gray.T,left,top+pitch,bottom-pitch,pitch)
    right_line,_=snap_border(gray.T,right,top+pitch,bottom-pitch,pitch)
    mid_x=(left+right)/2;mid_y=(top+bottom)/2
    x=max(0,round(left_line[0]*mid_y+left_line[1]));x1=min(w,round(right_line[0]*mid_y+right_line[1])+1)
    y=max(0,round(top_line[0]*mid_x+top_line[1]));y1=min(h,round(bottom_line[0]*mid_x+bottom_line[1])+1)
    if x1-x<10 or y1-y<10:return None
    return {'bbox':[x,y,x1-x,y1-y],'area':float((x1-x)*(y1-y)),'top':top_line,'bottom':bottom_line,'dots':len(points),'clipped':bool(x<=2 or y<=2 or x1>=w-2 or y1>=h-2),'vertical_clipped':bool(top<=2 or bottom>=h-2),'border_strength':[round(top_strength,2),round(bottom_strength,2)],'detector':'repeated_circular_relief'}


def pad_grid(image,pad):
    """Estimate physical grid splits, never assume every pad is 2 by 2."""
    x,y,w,h=pad['bbox'];crop=image[y:y+h,x:x+w];gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    splits=[];strengths=[]
    for g in (gray,gray.T):
        gh,gw=g.shape;g=cv2.GaussianBlur(g,(0,0),1)
        dark=cv2.morphologyEx(g,cv2.MORPH_BLACKHAT,np.ones((1,17),np.uint8))
        yy=np.arange(int(gh*.08),int(gh*.92),3,dtype=np.float32)
        xx=np.arange(gw,dtype=np.float32);best=np.zeros(gw)
        for slope in np.linspace(-.22,.22,31):
            mx=(xx[None,:]+slope*(yy[:,None]-gh*.5)).astype(np.float32)
            my=np.broadcast_to(yy[:,None],mx.shape).copy()
            vals=cv2.remap(dark,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            best=np.maximum(best,np.quantile(vals,.45,axis=0))
        best=gaussian_filter1d(best,1)
        best[:int(gw*.17)]=0;best[int(gw*.83):]=0
        pk,props=find_peaks(best,distance=max(20,gw*.22),prominence=2,height=max(4,float(best.max())*.75))
        splits.append(pk.tolist());strengths.append(round(float(best.max()),2))
    cols,rows=len(splits[0])+1,len(splits[1])+1
    return {'columns':cols,'rows':rows,'count':cols*rows,'vertical_joints':splits[0],'horizontal_joints':splits[1],'grid_strength':strengths,'review_required':pad['clipped'] or pad['dots']<8}


def alert_groups(frames,fps,hint=None):
    found=[]
    for i in range(len(frames)):
        pad=find_pad(frames[i],hint)
        if pad is not None:found.append((i,pad))
    groups=[]
    for i,pad in found:
        if not groups or i-groups[-1][-1][0]>max(3,fps*1.5):groups.append([])
        groups[-1].append((i,pad))
    result=[]
    for group in groups:
        # Prefer large, fully framed pads. A clipped pad remains an explicit review item.
        i,pad=max(group,key=lambda item:(not item[1]['vertical_clipped'],item[1]['area']))
        grid=pad_grid(frames[i],pad)
        result.append({'frame':i,'time':i/fps,'first_frame':group[0][0],'last_frame':group[-1][0],**pad,**grid})
    return result
