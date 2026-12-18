"""Two-second synthetic video for byte-preservation tests; never field evidence."""
from pathlib import Path
import cv2
import numpy as np
out=Path(__file__).parent/'fixtures-local-v2'/'synthetic-original.mp4'
writer=cv2.VideoWriter(str(out),cv2.VideoWriter_fourcc(*'mp4v'),30,(320,240))
assert writer.isOpened()
for i in range(60):
    frame=np.full((240,320,3),32,dtype=np.uint8)
    cv2.putText(frame,'SYNTHETIC TEST',(20,100),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2)
    cv2.putText(frame,str(i),(120,160),cv2.FONT_HERSHEY_SIMPLEX,1,(60,200,255),2)
    writer.write(frame)
writer.release()
cap=cv2.VideoCapture(str(out));assert cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT))==60
cap.release();print(out,out.stat().st_size)
