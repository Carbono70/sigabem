from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
from scipy.stats import theilslopes


def read_image(path):
    image = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Imagem ilegível: {path}")
    return image


def save_image(path, image, quality=90):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(path.suffix, image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tofile(str(path))


def project(matrix, points):
    return cv2.perspectiveTransform(np.float32([points]), np.asarray(matrix, float))[0]


def lane_features(image,hint=None):
    """Locate parallel longitudinal relief by shape, with no hue/saturation mask.

    Both bright and dark elongated ridges contribute. Absolute pavement colour
    is never a class label. This is a central, nearly overhead capture model.
    """
    h,w=image.shape[:2];s=h/1024
    gray=cv2.GaussianBlur(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),(0,0),max(.6,1.3*s))
    across=np.ones((1,max(9,int(41*s))),np.uint8)
    ridges=np.maximum(cv2.morphologyEx(gray,cv2.MORPH_TOPHAT,across),cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,across))
    ridges=cv2.morphologyEx(ridges,cv2.MORPH_OPEN,np.ones((max(15,int(45*s)),3),np.uint8))
    profile=gaussian_filter1d(ridges[int(h*.34):int(h*.73)].mean(0).astype(float),max(1,3*s))
    window=max(15,int(165*s));score=np.convolve(profile,np.ones(window)/window,'same')
    score[:int(w*.23)]=0;score[int(w*.8):]=0
    # An explicit user hint can disambiguate two plausible textured strips.
    # It cannot create relief or promote a region with weak structural evidence.
    selection=score;hint_used=False
    if hint:
        from .calibration import appearance
        similarity=appearance(image,hint)
        if similarity is not None:
            local=similarity[int(h*.34):int(h*.73)].mean(0);prior=np.convolve(local,np.ones(window)/window,'same')
            eligible=score>=float(score.max())*.75
            if eligible.any() and np.max(prior[eligible])>.25 and np.ptp(prior[eligible])>.08:
                selection=np.where(eligible,score*(1+1.3*prior),0);hint_used=True
    selected=int(np.argmax(selection))
    cx=selected;strength=float(score[cx]);outside=np.abs(np.arange(w)-cx)>125*s
    background=float(np.median(profile[outside])) if outside.any() else 0.
    weights=np.maximum(0,profile-background);weights[np.abs(np.arange(w)-cx)>125*s]=0
    if weights.sum()<1 or strength<3:return {'cx':w*.5,'support':0.,'width':0.,'contrast':0.}
    cumulative=np.cumsum(weights)/weights.sum();left=np.searchsorted(cumulative,.05);right=np.searchsorted(cumulative,.95)
    center=float(np.dot(weights,np.arange(w))/weights.sum())
    contrast=strength/max(1.,background)
    support=float(np.clip((strength-3)/30,0,1)*np.clip((contrast-1)/1.5,0,1))
    return {'cx':center,'support':support,'width':float((right-left)/s),'contrast':contrast,'hint_used':hint_used}


def lane_center(image,hint=None):
    features=lane_features(image,hint)
    return features['cx'],features['support']


def review_preview(strip,boundaries,labels):
    """Undo the internal traversal rotation before drawing upright annotations."""
    preview=cv2.rotate(strip,cv2.ROTATE_180);h,w=preview.shape[:2]
    for y in boundaries:cv2.line(preview,(0,round(h-1-y)),(w-1,round(h-1-y)),(20,180,240),1)
    for text,y,kind in labels:
        color=(35,150,35) if kind=='direcional' else (0,140,240)
        cv2.putText(preview,text,(4,round(h-1-y)),cv2.FONT_HERSHEY_SIMPLEX,.5,color,2,cv2.LINE_AA)
    return preview


def seam_profile(image, centers, slopes, halfwidth=65):
    """Black-hat profile sampled parallel to the physical transverse joints."""
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    bh = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, np.ones((35,3),np.uint8))
    y = np.arange(h, dtype=np.float32)
    cx = np.interp(y, [centers[0][1], centers[1][1]], [centers[0][0], centers[1][0]])
    tilt = np.interp(y, [centers[0][1], centers[1][1]], slopes)
    dx = np.arange(-halfwidth, halfwidth+1, dtype=np.float32)
    mx = (cx[:,None]+dx).astype(np.float32)
    my = (y[:,None]+tilt[:,None]*dx).astype(np.float32)
    values = cv2.remap(bh,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    return gaussian_filter1d(values.mean(1), 2.)


def count_strip(image, gates):
    a,b = [np.asarray(g) for g in gates]
    slopes = [(g[1,1]-g[0,1])/(g[1,0]-g[0,0]) for g in (a,b)]
    centers = [a[2],b[2]]
    profile = seam_profile(image,centers,slopes)
    lo, hi = centers[0][1], centers[1][1]
    peaks,props = find_peaks(profile,distance=85,prominence=10.)
    peaks = peaks[(peaks>lo+55)&(peaks<hi-55)]
    boundaries=[float(lo)]+peaks.tolist()+[float(hi)]
    return regularize_joints(boundaries,profile), profile


def regularize_joints(boundaries,profile):
    """Recover a weak joint or suppress a false crack using local plate spacing.

    The model only uses this short strip. It has no expected route total. A
    recovered boundary still needs a visible peak; gaps are never filled blindly.
    """
    ys=np.asarray(boundaries,float)
    if len(ys)<5:return ys.tolist()
    def expected(edges):
        lengths=np.diff(edges);mid=(edges[:-1]+edges[1:])/2;x=(mid-edges[0])/max(1,edges[-1]-edges[0]);z=np.log(lengths)
        fit=theilslopes(z,x);coef=[fit.slope,fit.intercept]
        return np.exp(np.polyval(coef,x))
    target=expected(ys)
    # Two unusually short intervals often arise from a crack or a vegetation edge.
    remove=[];merge_candidates=[]
    for i in range(len(target)-1):
        a,b=ys[i+1]-ys[i],ys[i+2]-ys[i+1];pitch=(target[i]+target[i+1])/2
        if a<pitch*.78 and b<pitch*.78 and a+b<pitch*1.5:merge_candidates.append(((a+b)/pitch,i+1))
    for score,index in sorted(merge_candidates):
        if all(abs(index-other)>1 for other in remove):remove.append(index)
    if remove:ys=np.delete(ys,remove)
    target=expected(ys);extra=[]
    weak,props=find_peaks(profile,distance=20,prominence=3.)
    for i,pitch in enumerate(target):
        lo,hi=ys[i],ys[i+1];gap=hi-lo
        if gap>pitch*1.65:
            candidates=weak[(weak>lo+gap*.32)&(weak<hi-gap*.32)]
            if len(candidates):extra.append(int(max(candidates,key=lambda y:profile[y])))
    return sorted(ys.tolist()+extra)
