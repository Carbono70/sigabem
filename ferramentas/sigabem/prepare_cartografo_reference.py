"""Download the exact public municipal tiles used by Cartógrafo, for offline use.
Does not open or modify the project database. Interrupted runs reuse verified files.
"""
import concurrent.futures
import hashlib
import io
import json
import math
from pathlib import Path
import time
import urllib.request
from PIL import Image

ROOT=Path(__file__).resolve().parent
DIRECTORY=ROOT/'audit/cartografo-reference-tiles'
SERVICE='https://geo.niteroi.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2019_mapservice/MapServer/tile'
BBOX=[-43.1359372,-22.9012157,-43.127569,-22.8955252]

def tile_range(level):
    x=lambda lon:math.floor((lon+180)/360*2**level)
    y=lambda lat:math.floor((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**level)
    return x(BBOX[0]),y(BBOX[3]),x(BBOX[2]),y(BBOX[1])

def fetch(tile):
    z,x,y=tile;key=f'{z}/{x}/{y}';path=DIRECTORY/f'{z}-{x}-{y}.png'
    for attempt in range(3):
        try:
            if path.exists():raw=path.read_bytes()
            else:
                req=urllib.request.Request(f'{SERVICE}/{z}/{y}/{x}',headers={'User-Agent':'GragoataLocalMap/1.0'})
                with urllib.request.urlopen(req,timeout=45) as response:raw=response.read(2*1024*1024)
            with Image.open(io.BytesIO(raw)) as image:
                if image.size!=(256,256) or image.format!='PNG':raise ValueError('Unexpected image format/size')
                image.verify()
            if not path.exists():path.write_bytes(raw)
            return {'key':key,'filename':path.name,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
        except Exception:
            if attempt==2:raise
            time.sleep(attempt+1)

if __name__=='__main__':
    DIRECTORY.mkdir(exist_ok=True)
    tiles=[];coverage={}
    for z in range(18,22):
        left,top,right,bottom=tile_range(z);coverage[str(z)]=[left,top,right,bottom]
        tiles.extend((z,x,y) for y in range(top,bottom+1) for x in range(left,right+1))
    print(f'Preparing {len(tiles)} municipal tiles at levels 18–21, with four concurrent requests.',flush=True)
    records=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(fetch,t):t for t in tiles}
        for i,future in enumerate(concurrent.futures.as_completed(futures),1):
            records.append(future.result())
            if i%100==0 or i==len(tiles):print(f'{i}/{len(tiles)} verified; {sum(r["bytes"] for r in records)/1048576:.1f} MiB',flush=True)
    manifest={'version':1,'profile':'cartografo-municipal-2019-offline','service':SERVICE,'source_projection':'EPSG:3857','bbox_epsg4326':BBOX,'min_zoom':18,'max_zoom':21,'tile_size':256,'coverage':coverage,'count':len(records),'bytes':sum(r['bytes'] for r in records),'tiles':sorted(records,key=lambda r:r['key'])}
    (ROOT/'audit/cartografo-reference-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k!='tiles'},ensure_ascii=False),flush=True)
