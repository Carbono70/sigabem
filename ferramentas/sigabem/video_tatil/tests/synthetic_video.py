"""Independent synthetic end-to-end fixture with a known physical inventory."""
from pathlib import Path
import cv2,numpy as np

PALETTES={'amarelo':((25,95,115),(60,170,195)),'vermelho':((20,20,85),(70,70,180)),'preto':((22,22,22),(90,90,90)),'cinza':((80,80,80),(170,170,170))}

def make_world(count=16,colour='amarelo'):
    base,relief=PALETTES[colour];tile=200
    rng=np.random.default_rng(7);height=count*tile+1600;width=576
    world=np.clip(140+rng.normal(0,7,(height,width,1)),0,255).astype(np.uint8);world=np.repeat(world,3,axis=2)
    for y in range(0,height,90):
        cv2.line(world,(0,y),(575,y),(70,75,75),3)
        for x in range(0,576,95):cv2.line(world,(x+(y//90%2)*40,y),(x+(y//90%2)*40,y+90),(60,65,65),3)
    end=600;start=end+count*tile
    for y in range(end,start,tile):
        cv2.rectangle(world,(224,y),(423,y+199),base,-1)
        for x in [238,298,358]:cv2.rectangle(world,(x,y+10),(x+38,y+189),relief,-1)
        cv2.line(world,(224,y),(423,y),(5,5,5),4)
    for ybase in [end-400,start]:
        cv2.rectangle(world,(24,ybase),(423,ybase+399),base,-1)
        for yy in [ybase,ybase+200]:
            for xx in [24,224]:
                for y in range(yy+20,yy+200,40):
                    for x in range(xx+20,xx+200,40):cv2.circle(world,(x,y),8,relief,-1)
        cv2.line(world,(224,ybase),(224,ybase+399),(5,5,5),4);cv2.line(world,(24,ybase+200),(423,ybase+200),(5,5,5),4)
    return world,end,start

def make_video(path,count=16,colour='amarelo'):
    world,end,start=make_world(count,colour)
    first=start-500;last=end-500;writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),12,(576,1024))
    if not writer.isOpened():raise RuntimeError('Não foi possível gerar o vídeo de teste.')
    for top in np.linspace(first,last,120):writer.write(world[int(top):int(top)+1024])
    writer.release();return {'direcional':count,'alerta':8}
