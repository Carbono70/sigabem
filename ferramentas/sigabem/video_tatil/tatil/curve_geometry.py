"""Assisted planar turn measurement, using one visible square as perspective reference."""
import math
import cv2
import numpy as np
from .surrounding_floor import require


def turn_measurement(points):
    p=np.asarray(points,dtype=float)
    require(p.shape==(8,2) and np.isfinite(p).all(),'Marque quatro cantos da placa e duas setas de dois pontos.')
    quad=p[:4].astype(np.float32)
    require(cv2.isContourConvex(quad) and cv2.contourArea(quad,oriented=True)>=100 and min(np.linalg.norm(quad[(i+1)%4]-quad[i]) for i in range(4))>=8,'Placa quadrada pequena ou inválida; marque os cantos em sentido horário.')
    target=np.array([[0,0],[1,0],[1,1],[0,1]],np.float32)
    def calculate(q):
        h=cv2.getPerspectiveTransform(q[:4].astype(np.float32),target)
        v=cv2.perspectiveTransform(q[4:].astype(np.float64).reshape(1,4,2),h)[0]
        require(np.isfinite(v).all() and np.max(np.abs(v))<10,'Linhas muito distantes da placa de referência.')
        a=v[1]-v[0];b=v[3]-v[2]
        require(min(np.linalg.norm(a),np.linalg.norm(b))>.3,'Marque linhas suficientemente longas.')
        return math.degrees(math.atan2(-(a[0]*b[1]-a[1]*b[0]),float(np.dot(a,b)))),v
    angle,rectified=calculate(p);samples=[];rng=np.random.default_rng(0)
    for _ in range(100):
        try:
            value,_=calculate(p+rng.uniform(-2,2,p.shape));samples.append((value-angle+180)%360-180)
        except ValueError:continue
    require(len(samples)>=80,'Marcação instável: aproxime a referência e refaça as linhas.')
    return dict(kind='turn',method='assisted_planar_turn_v1',signed_turn_deg=round(angle,2),convention='0 reto; positivo esquerda; negativo direita',click_sensitivity_deg=[round(angle+float(np.percentile(samples,n)),2) for n in (5,95)],points=p.tolist(),rectified_arrows=rectified.tolist(),limitations='Medida assistida, não detecção automática. As setas seguem o sentido do percurso, entrada e saída. Placa quadrada e linhas devem estar no mesmo plano. Sensibilidade a cliques ±2 px não é intervalo de confiança; lente e desnível não estão incluídos.')
