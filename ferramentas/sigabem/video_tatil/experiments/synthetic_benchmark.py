"""End-to-end checks; labels live here only, never in the production pipeline."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]));sys.path.insert(0,str(Path(__file__).parents[1]/'tests'))
from synthetic_video import make_video
from tatil.pipeline import analyze
root=Path(__file__).parents[2]/'tmp/tatil-synthetic';root.mkdir(parents=True,exist_ok=True)
out=[]
for colour in ['amarelo','vermelho','preto']:
 video=root/f'{colour}.avi';expected=make_video(video,16,colour);started=time.perf_counter()
 try:
  result,d=analyze(video,root/'runs',segment=f'TESTE-16-{colour}',force=True)
  item={'colour':colour,'expected':expected,'actual':result['counts'],'seconds':round(time.perf_counter()-started,2),'coverage_complete':result['coverage_complete'],'path':str(d)}
 except Exception as error:item={'colour':colour,'error':str(error)}
 out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True)
(root/'benchmark.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
