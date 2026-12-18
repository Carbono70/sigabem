"""Development-only comparison; ground truth is never used by the counter."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from tatil.vision import *
R=Path(__file__).parents[2]/'audit/segmento-260-20261101'
geo=json.loads((R/'count/geometry.json').read_text())
truth=json.loads((R/'count/manual-count.json').read_text())
result=[]
for g,t in zip(geo,truth):
    im=read_image(R/f"count/strip-{g['chunk']:02d}.jpg")
    ys,profile=count_strip(im,g['gates'])
    result.append({'chunk':g['chunk'],'auto':len(ys)-1,'expected':t['count'],'ys':[round(v) for v in ys]})
print(json.dumps({'sum':sum(r['auto'] for r in result),'wrong':[r for r in result if r['auto']!=r['expected']]},ensure_ascii=False))
(Path(__file__).parent/'seams-result.json').write_text(json.dumps(result,indent=2))
