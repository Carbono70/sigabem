import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from tatil.pipeline import analyze
root=Path(__file__).parents[2]
source=Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'Downloads/IMG_8715.MOV'
last=[None]
def progress(stage,fraction):
 if stage!=last[0]:print(stage,flush=True);last[0]=stage
r,d=analyze(source,root/'data/video-tatil/runs',segment='260',progress=progress,force='--force' in sys.argv)
print(json.dumps({'result':str(d),'counts':r['counts'],'seconds':r['processing_seconds'],'warnings':r['warnings'],'review':sum(b['review_required'] for b in r['blocks']),'candidates':sum(b.get('candidate_tiles',0) for b in r['blocks']),'alerts':[(b['id'],b['counts'],b['pad']['dots']) for b in r['blocks'] if 'pad' in b]},ensure_ascii=False),flush=True)
