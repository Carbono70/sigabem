"""Local planar alignment. No accumulation into one unstable global panorama."""
import cv2,numpy as np
from functools import lru_cache
from .vision import read_image,save_image,project,lane_center,seam_profile


class Frames:
    def __init__(self,paths):self.paths=paths
    @lru_cache(maxsize=8)
    def __getitem__(self,i):return read_image(self.paths[i])
    def __len__(self):return len(self.paths)


def register(frames, progress=lambda *a:None, cancel=None):
    sift=cv2.SIFT_create(nfeatures=2400,contrastThreshold=.025)
    matcher=cv2.BFMatcher();matrices=[np.eye(3)];logs=[];previous=None
    for i in range(len(frames)):
        if cancel and cancel.is_set():raise InterruptedError('Processamento cancelado.')
        im=frames[i];h,w=im.shape[:2];gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
        mask=np.zeros((h,w),np.uint8);mask[int(h*.03):int(h*.83),int(w*.04):int(w*.95)]=255
        points,desc=sift.detectAndCompute(gray,mask)
        if previous is not None:
            pk,pd=previous;good=[]
            if desc is not None and pd is not None:
                good=[v[0] for v in matcher.knnMatch(desc,pd,k=2) if len(v)==2 and v[0].distance<.70*v[1].distance]
            H=None;inliers=0
            if len(good)>=12:
                a=np.float32([points[m.queryIdx].pt for m in good]);b=np.float32([pk[m.trainIdx].pt for m in good])
                H,ok=cv2.findHomography(a,b,cv2.USAC_MAGSAC,2.5,maxIters=3000,confidence=.995)
                inliers=int(ok.sum()) if ok is not None else 0
            reliable=H is not None and inliers>=25
            if reliable:
                corners=project(H,[[w*.2,h*.2],[w*.8,h*.2],[w*.8,h*.8],[w*.2,h*.8]])
                area=abs(cv2.contourArea(corners))/(w*h*.36)
                reliable=bool(.45<area<2.2 and np.isfinite(corners).all())
            matrices.append(H if reliable else np.full((3,3),np.nan))
            logs.append({'frame':i,'inliers':inliers,'matches':len(good),'reliable':reliable})
        previous=(points,desc)
        progress('Acompanhando o movimento',.25+.3*(i+1)/len(frames))
    return matrices,logs


def choose_gate(image,index,fps,hint=None):
    h,w=image.shape[:2];s=h/1024;cx,support=lane_center(image,hint)
    centers=[[cx,0],[cx,h-1]]
    profile=seam_profile(image,centers,[0,0],halfwidth=max(15,int(65*s)))
    score=profile*np.maximum(0,1-np.abs(np.arange(h)-h*.537)/(h*.254))
    score[:int(h*.41)]=0;score[int(h*.665):]=0
    y=float(np.argmax(score));slope=0.
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY);edges=cv2.Canny(gray,60,160)
    mask=np.zeros_like(edges);mask[max(0,int(y-25*s)):int(y+25*s),max(0,int(cx-100*s)):int(cx+100*s)]=255;edges &= mask
    lines=cv2.HoughLinesP(edges,1,np.pi/180,threshold=25,minLineLength=max(25,75*s),maxLineGap=18*s)
    choices=[]
    if lines is not None:
        for x0,y0,x1,y1 in lines.reshape(-1,4):
            if abs(x1-x0)>60*s and abs((y1-y0)/(x1-x0))<.24:
                sl=float((y1-y0)/(x1-x0));yy=float(y0+(cx-x0)*sl);choices.append((abs(yy-y),yy,sl))
    if choices:_,y,slope=min(choices)
    return {'frame':index,'time':index/fps,'cx':cx,'y':y,'slope':slope,'lane_support':support}


def make_strip(frames,matrices,g0,g1):
    first,last=g0['frame'],g1['frame'];h,w=frames[first].shape[:2];s=h/1024
    transforms=[np.eye(3)]
    for i in range(first+1,last+1):
        if not np.isfinite(matrices[i]).all():raise ValueError('Movimento sem correspondência suficiente.')
        transforms.append(transforms[-1]@matrices[i])
    allpoints=[]
    for T in transforms:allpoints.extend(project(T,[[w*.12,h*.15],[w*.88,h*.15],[w*.88,h*.90],[w*.12,h*.90]]))
    pts=np.asarray(allpoints);lo=np.floor(pts.min(0)-20*s).astype(int);hi=np.ceil(pts.max(0)+20*s).astype(int);size=hi-lo
    if size.min()<2 or size.max()>10000 or np.prod(size)>12_000_000:raise ValueError('Alinhamento excessivamente deformado; revise este trecho.')
    shift=np.array([[1,0,-lo[0]],[0,1,-lo[1]],[0,0,1.]])
    mosaic=np.zeros((size[1],size[0],3),np.uint8);best=np.zeros(size[::-1],np.float32)
    yy,xx=np.mgrid[:h,:w];weights=np.maximum(0,1-np.abs(yy-h*.508)/(h*.332)).astype(np.float32);weights[:,:int(w*.04)]=0;weights[:,int(w*.95):]=0
    for i,T in enumerate(transforms):
        warped=cv2.warpPerspective(frames[first+i],shift@T,tuple(size));q=cv2.warpPerspective(weights,shift@T,tuple(size));use=q>best;mosaic[use]=warped[use];best[use]=q[use]
    boundaries=[]
    for g,T in [(g0,transforms[0]),(g1,transforms[-1])]:
        cx,y,sl=g['cx'],g['y'],g['slope'];boundaries.append(project(shift@T,[[cx-120*s,y-120*s*sl],[cx+120*s,y+120*s*sl],[cx,y]]))
    centers=np.array([v[2] for v in boundaries]);x0=max(0,int(centers[:,0].min()-135*s));x1=min(size[0],int(centers[:,0].max()+135*s));y0=max(0,int(centers[:,1].min()-55*s));y1=min(size[1],int(centers[:,1].max()+55*s))
    if centers[1,1]>centers[0,1]-30*s:raise ValueError('Parada, retorno ou movimento insuficiente entre limites.')
    crop=mosaic[y0:y1,x0:x1];ch,cw=crop.shape[:2]
    R=np.array([[-1,0,cw-1],[0,-1,ch-1],[0,0,1.]])@np.array([[1,0,-x0],[0,1,-y0],[0,0,1.]])@shift
    out=cv2.rotate(crop,cv2.ROTATE_180)
    mapped=[]
    for g,T in [(g0,transforms[0]),(g1,transforms[-1])]:
        cx,y,sl=g['cx'],g['y'],g['slope'];mapped.append(project(R@T,[[cx-120*s,y-120*s*sl],[cx+120*s,y+120*s*sl],[cx,y]]).tolist())
    # Normalize portrait/landscape working coordinates to the same analysis scale.
    if s!=1:
        out=cv2.resize(out,None,fx=1/s,fy=1/s);mapped=(np.asarray(mapped)/s).tolist()
    return out,{'gates':mapped,'start_frame':first,'end_frame':last,'source_to_strip':[(np.diag([1/s,1/s,1])@R@T).tolist() for T in transforms]}
