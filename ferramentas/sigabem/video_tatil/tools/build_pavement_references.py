"""Curated initial visual examples. Labels are provisional visual interpretations,
not laboratory material tests or confirmations attributed to the user.
"""
import json,hashlib,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
    source=ROOT/'data/video-tatil/surrounding-floor';dest=ROOT/'data/video-tatil/models/pavement-references';dest.mkdir(exist_ok=True)
    samples=[('9d65',6.09,'left','concrete'),('9d65',57.025,'right','concrete'),('9d65',133.426,'left','concrete'),('c3e0',3.542,'left','concrete_blocks'),('c3e0',10.947,'right','concrete_blocks'),('c3e0',18.352,'left','stone_mosaic'),('c3e0',55.378,'right','stone_mosaic'),('c3e0',84.998,'left','stone_mosaic'),('9d65',146.16,'right','stone_setts')]
    records=[]
    for i,(prefix,t,side,label) in enumerate(samples):
        folder=next(p for p in source.iterdir() if p.name.startswith(prefix));prediction=next(json.loads(p.read_text(encoding='utf-8')) for p in (folder/'suggestions').glob('*.json') if json.loads(p.read_text(encoding='utf-8'))['algorithm']=='clip-pavement-v1')
        c=next(c for c in prediction['crops'] if c['seconds']==t and c['side']==side);raw=(folder/'suggestions'/c['crop']).read_bytes();name=f'{i:02}-{label}.jpg';(dest/name).write_bytes(raw)
        records.append(dict(file=name,sha256=hashlib.sha256(raw).hexdigest(),material=label,video_sha256=folder.name,seconds=t,box=c['box'],label_source='assistant_visual_interpretation',user_confirmed=False))
    (dest/'catalog.json').write_text(json.dumps(dict(version=1,examples=records,limitations='Exemplos provisórios conferidos visualmente; testar em vídeos independentes. Não representam composição física certificada.'),ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
