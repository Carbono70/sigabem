"""Optional hints benchmark. Reference crops are explicitly from segment 260."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from tatil.vision import read_image,save_image
from tatil.calibration import store_reference,build_calibration
from tatil.pipeline import analyze
root=Path(__file__).parents[2];frames=root/'data/video-tatil/runs/b8f0d9099522c4b2-54616d54/frames'
samples=root/'output/referencias-piso-tatil';samples.mkdir(parents=True,exist_ok=True)
directional=read_image(frames/'frame-000030.jpg')[340:490,225:392]
alert=read_image(frames/'frame-000110.jpg')[395:590,210:416]
save_image(samples/'260-direcional-extraido-do-video.png',directional);save_image(samples/'260-alerta-extraido-do-video.png',alert)
catalog=root/'tmp/tatil-calibration-catalog';ids={}
for kind,name in [('direcional','260-direcional-extraido-do-video.png'),('alerta','260-alerta-extraido-do-video.png')]:
 item=store_reference(catalog,(samples/name).read_bytes(),name,kind);ids[kind]=item['id']
cases={'cores':{'direcional':{'colour':'amarelo'},'alerta':{'colour':'vermelho'}},'fotos':{kind:{'reference':rid} for kind,rid in ids.items()}}
source=Path.home()/'Downloads/IMG_8715.MOV';results=[]
for label,payload in cases.items():
 calibration=build_calibration(payload,catalog);t=time.perf_counter();r,d=analyze(source,root/'data/video-tatil/runs',segment='260',calibration=calibration)
 row={'case':label,'counts':r['counts'],'seconds':round(time.perf_counter()-t,3),'run':r['run_id'],'preprocessing_reused':r.get('preprocessing_reused_from'),'review':sum(b['review_required'] for b in r['blocks']),'warnings':r['warnings']}
 results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
(root/'tmp/tatil-calibration-benchmark.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
