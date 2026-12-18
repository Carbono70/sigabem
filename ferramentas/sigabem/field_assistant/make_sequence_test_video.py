"""Generate synthetic sequence evidence; never reads or changes field captures."""
from pathlib import Path
import hashlib
import json
import subprocess
import cv2
import imageio_ffmpeg
import numpy as np

OUT = Path(__file__).parent / 'fixtures-modes-media'
OUT.mkdir(exist_ok=True)
target = OUT / 'synthetic-sequence.mp4'
command = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
           '-y', '-f', 'rawvideo', '-pixel_format', 'bgr24', '-video_size', '320x240',
           '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(target)]
process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
colours = [(150, 35, 25), (25, 130, 35), (25, 40, 160)]
for frame_no in range(180):
    step = frame_no // 60
    frame = np.full((240, 320, 3), colours[step], dtype=np.uint8)
    cv2.putText(frame, 'SYNTHETIC - NOT FIELD', (12, 40), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 1)
    cv2.putText(frame, f'STEP {step + 1}', (55, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 2)
    cv2.putText(frame, f'FRAME {frame_no:03}', (70, 190), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 1)
    process.stdin.write(frame.tobytes())
process.stdin.close()
error = process.stderr.read().decode('utf-8', errors='replace')
assert process.wait() == 0, error
cap = cv2.VideoCapture(str(target))
assert cap.isOpened() and round(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == 180
assert abs(cap.get(cv2.CAP_PROP_FPS) - 30) < .01
cap.release()
data = target.read_bytes()
oracle = dict(synthetic=True, file=target.name, sha256=hashlib.sha256(data).hexdigest(),
              bytes=len(data), duration_ms=6000, fps=30, frames=180,
              intervals=[dict(step=i + 1, start_ms=i * 2000, end_ms=(i + 1) * 2000) for i in range(3)])
(OUT / 'oracle.json').write_text(json.dumps(oracle, indent=2) + '\n', encoding='utf-8')
print(json.dumps(oracle))
