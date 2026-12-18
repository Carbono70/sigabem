import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from tatil.vision import *
R=Path(__file__).parents[2]/'audit/segmento-260-20261101'
G=json.loads((R/'count/geometry.json').read_text());truth=json.loads((R/'count/manual-count.json').read_text())
profiles=[]
for g in G:
 _,p=count_strip(read_image(R/f"count/strip-{g['chunk']:02d}.jpg"),g['gates']);profiles.append(p)
results=[]
for dist in [65,75,85,95,105]:
 for prom in [8,10,12,15,18,21]:
  counts=[]
  for p,g in zip(profiles,G):
   lo=g['gates'][0][2][1];hi=g['gates'][1][2][1]
   pk,_=find_peaks(p,distance=dist,prominence=prom);pk=pk[(pk>lo+dist*.65)&(pk<hi-dist*.65)];counts.append(len(pk)+1)
  results.append((sum(abs(n-t['count']) for n,t in zip(counts,truth)),sum(counts),dist,prom,[i for i,(n,t) in enumerate(zip(counts,truth)) if n!=t['count']]))
print(sorted(results)[:12])
np.savez(Path(__file__).parent/'profiles.npz',**{str(i):p for i,p in enumerate(profiles)})
