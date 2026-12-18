"""Local, unconfirmed visual turn proposals. No map geometry is accepted here."""
import math
import cv2
import numpy as np
from .curve_geometry import turn_measurement


def suggest_turn(path,corners=None):
    im=cv2.imdecode(np.fromfile(str(path),np.uint8),cv2.IMREAD_COLOR)
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY);height,width=gray.shape
    edges=cv2.Canny(cv2.GaussianBlur(gray,(5,5),0),45,120)
    quad=np.asarray(corners,dtype=np.float32) if corners is not None else None
    guessed=quad is None
    if guessed:
        candidates=[]
        contours,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            q=cv2.approxPolyDP(contour,.025*cv2.arcLength(contour,True),True).reshape(-1,2)
            if len(q)!=4 or not cv2.isContourConvex(q) or not 500<cv2.contourArea(q)<width*height*.15:continue
            lengths=[np.linalg.norm(q[(i+1)%4]-q[i]) for i in range(4)]
            if min(lengths)<15 or max(lengths)/min(lengths)>3:continue
            cx,cy=q.mean(axis=0)
            candidates.append((cv2.contourArea(q)/(1+abs(cx-width/2)/width+abs(cy-height*.6)/height),q))
        if not candidates:return dict(points=[],confidence='insufficient',reason='Nenhuma placa quadrangular foi localizada com estabilidade. Marque os quatro cantos de uma placa visível.')
        q=max(candidates,key=lambda x:x[0])[1].astype(np.float32)
        # Order clockwise in image coordinates, starting at top-left.
        center=q.mean(axis=0);q=q[np.argsort(np.arctan2(q[:,1]-center[1],q[:,0]-center[0]))];quad=np.roll(q,-np.argmin(q.sum(axis=1)),axis=0)
    if quad.shape!=(4,2) or not np.isfinite(quad).all() or not cv2.isContourConvex(quad):raise ValueError('Referência quadrada inválida.')
    target=np.array([[300,300],[400,300],[400,400],[300,400]],np.float32)
    matrix=cv2.getPerspectiveTransform(quad,target);inv=np.linalg.inv(matrix)
    rect=cv2.warpPerspective(gray,matrix,(700,700))
    lines=cv2.HoughLinesP(cv2.Canny(rect,60,160),1,np.pi/180,35,minLineLength=35,maxLineGap=10)
    groups=[]
    for line in ([] if lines is None else lines[:,0]):
        x,y,xx,yy=line;length=math.hypot(xx-x,yy-y);angle=math.atan2(yy-y,xx-x)%math.pi
        if min(x,y,xx,yy)<40 or max(x,y,xx,yy)>660:continue
        original=cv2.perspectiveTransform(np.asarray([[[x,y],[xx,yy]]],np.float64),inv)[0]
        if not all(0<=p[0]<width and 0<=p[1]<height for p in original):continue
        group=next((g for g in groups if abs((angle-g['angle']+math.pi/2)%math.pi-math.pi/2)<math.radians(10)),None)
        if group is None:groups.append(dict(angle=angle,score=length,lines=[line]))
        else:group['score']+=length;group['lines'].append(line)
    groups.sort(key=lambda g:g['score'],reverse=True)
    if len(groups)<2:return dict(points=quad.tolist(),confidence='insufficient',reason='Referência proposta; não foi possível separar duas direções. Marque as setas de entrada e saída.')
    first=groups[0];second=next((g for g in groups[1:] if math.radians(20)<abs((g['angle']-first['angle']+math.pi/2)%math.pi-math.pi/2)),None)
    if second is None:return dict(points=quad.tolist(),confidence='insufficient',reason='Apenas uma direção predominante. Marque entrada e saída; retas também precisam de conferência.')
    arrows=[]
    for g in (first,second):
        line=max(g['lines'],key=lambda q:math.hypot(q[2]-q[0],q[3]-q[1])).astype(float).reshape(2,2)
        if line[1,1]>line[0,1]:line=line[::-1]
        arrows.extend(cv2.perspectiveTransform(line[None],inv)[0].tolist())
    points=quad.tolist()+arrows
    if not all(0<=p[0]<width and 0<=p[1]<height for p in points):return dict(points=quad.tolist(),confidence='insufficient',reason='Direções candidatas fora da imagem. Marque setas visíveis.')
    try:measurement=turn_measurement(points)
    except ValueError:return dict(points=quad.tolist(),confidence='insufficient',reason='Geometria instável. Ajuste a referência e as setas.')
    return dict(points=points,measurement=measurement,confidence='low',requires_confirmation=True,reason='Hipótese visual: contornos e linhas podem pertencer às bordas das placas ou ao entorno. Confira a placa quadrada, a ordem entrada/saída e o sentido das duas setas. Não é um ângulo validado.',reference_guessed=guessed)

def suggest_centerlines(path):
    """Two local line hypotheses without requiring a square; projected angle only."""
    im=cv2.imdecode(np.fromfile(str(path),np.uint8),cv2.IMREAD_COLOR)
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY);h,w=gray.shape
    lines=cv2.createLineSegmentDetector().detect(gray)[0]
    if lines is None:return None
    candidates=[]
    for line in lines[:,0]:
        x,y,xx,yy=map(float,line);length=math.hypot(xx-x,yy-y)
        cx,cy=(x+xx)/2,(y+yy)/2
        if length<35 or not w*.18<cx<w*.82 or not h*.18<cy<h*.76:continue
        if yy>y:x,y,xx,yy=xx,yy,x,y
        candidates.append(dict(points=[[x/w,y/h],[xx/w,yy/h]],angle=math.atan2(yy-y,xx-x),length=length,cy=cy/h))
    if not candidates:return None
    def fit(group):
        if not group:return None
        seed=max(group,key=lambda c:sum(v['length'] for v in group if abs((v['angle']-c['angle']+math.pi/2)%math.pi-math.pi/2)<.18))
        aligned=[v for v in group if abs((v['angle']-seed['angle']+math.pi/2)%math.pi-math.pi/2)<.18]
        pts=np.asarray([p for v in aligned for p in v['points']],np.float32)*[w,h]
        vx,vy,cx,cy=map(float,cv2.fitLine(pts.astype(np.float32),cv2.DIST_L2,0,.01,.01).ravel())
        if vy>0:vx,vy=-vx,-vy
        length=min(h*.25,max(v['length'] for v in aligned))
        return [[float(np.clip((cx-vx*length/2)/w,0,1)),float(np.clip((cy-vy*length/2)/h,0,1))],[float(np.clip((cx+vx*length/2)/w,0,1)),float(np.clip((cy+vy*length/2)/h,0,1))]]
    entry=fit([v for v in candidates if v['cy']>.48]);exit=fit([v for v in candidates if v['cy']<=.55])
    if not entry or not exit:return None
    a=(np.asarray(entry[1])-entry[0])*[w,h];b=(np.asarray(exit[1])-exit[0])*[w,h]
    angle=math.degrees(math.atan2(-(a[0]*b[1]-a[1]*b[0]),float(a@b)))
    return dict(lines=entry+exit,projected_angle_deg=round(angle,1),confidence='low',source='local_line_groups',perspective_corrected=False,reason='Linhas centrais candidatas por agrupamento de traços. Ângulo projetado na imagem: ajustar o croqui para representar o chão; sombras e juntas podem confundir a proposta.')
