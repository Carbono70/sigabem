"""Small offline PNG guides derived only from the georeferenced map snapshot."""
import io
import math
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from mission_exchange import digest, encode
from collections import OrderedDict
import threading

_overview_cache=OrderedDict()
_cache_lock=threading.RLock()


@lru_cache(maxsize=16)
def font(size):
    for path in ('C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(path).exists(): return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def coordinates(g):
    def walk(a):
        if isinstance(a[0], (int, float)): yield a
        else:
            for b in a: yield from walk(b)
    return list(walk(g['coordinates']))


def locator(base, segment, direction, directory):
    key = digest(encode([3, base['geojson'], segment, direction]))
    folder = Path(directory); folder.mkdir(parents=True, exist_ok=True)
    coords = segment['geometry']['coordinates']; a, b = coords[0], coords[-1]
    start, end = (a, b) if direction == 'A-B' else (b, a)
    meta = dict(coordinate_system='EPSG:4326', a=a, b=b, start=start, end=end,
                direction=direction, advisory_radius_m=25, gps_required=False,
                bounds=[min(c[0] for c in coords),min(c[1] for c in coords),max(c[0] for c in coords),max(c[1] for c in coords)])
    images = {}
    for mode in ('overview','detail'):
        path = folder/(key+'-'+mode+'.png')
        if not path.exists():
            raw = render(base, segment, direction, mode)
            # Identical concurrent previews may replace the same cache entry safely.
            from mission_exchange import uid
            temp = folder/(key+'-'+uid()+'.part');temp.write_bytes(raw);temp.replace(path)
        images[mode] = path
    return meta, images


def render(base, segment, direction, mode):
    width, height = 960, 680
    im = Image.new('RGB', (width,height), '#f1f5ef'); d = ImageDraw.Draw(im)
    pts = segment['geometry']['coordinates']
    reference = [p for s in base['segments'] for p in s['geometry']['coordinates']] if mode == 'overview' else pts
    minx,maxx = min(p[0] for p in reference),max(p[0] for p in reference)
    miny,maxy = min(p[1] for p in reference),max(p[1] for p in reference)
    cx,cy = (minx+maxx)/2,(miny+maxy)/2; cos = max(.01, math.cos(math.radians(cy)))
    spanx,spany = max((maxx-minx)*111320*cos,80),max((maxy-miny)*111320,80)
    if mode == 'detail': spanx+=60;spany+=60
    scale = min(790/spanx,440/spany)
    def point(p): return (width/2+(p[0]-cx)*111320*cos*scale,340-(p[1]-cy)*111320*scale)
    def line(ps, color, size): d.line([point(p) for p in ps], fill=color, width=size, joint='curve')
    cache_key=digest(encode(base['geojson'])) if mode=='overview' else None
    with _cache_lock:
        cached=_overview_cache.get(cache_key) if cache_key else None
    # Only the highlighted route differs across overview images. Reuse the map drawing.
    if cached is not None:im=cached.copy();d=ImageDraw.Draw(im)
    labels=[]
    for feature in ([] if cached is not None else base['geojson']['features']):
        g,prop = feature['geometry'],feature['properties']; kind = g['type']
        # Skip features outside this small detail window before drawing/text rasterization.
        ps=coordinates(g);pixels=[point(p) for p in ps]
        if max(p[0] for p in pixels)<0 or min(p[0] for p in pixels)>width or max(p[1] for p in pixels)<88 or min(p[1] for p in pixels)>582:continue
        if kind in ('Polygon','MultiPolygon'):
            polygons = [g['coordinates']] if kind=='Polygon' else g['coordinates']
            for polygon in polygons:
                d.polygon([point(p) for p in polygon[0]],fill='#dce4d8',outline='#bdcbb8')
                for hole in polygon[1:]: d.polygon([point(p) for p in hole],fill='#f1f5ef')
        elif kind in ('LineString','MultiLineString'):
            lines = [g['coordinates']] if kind=='LineString' else g['coordinates']
            for ps in lines: line(ps, '#b5c1b4', 3)
        elif kind=='Point':
            x,y=point(g['coordinates']); d.ellipse((x-3,y-3,x+3,y+3),fill='#788878')
        name=prop.get('name')
        if isinstance(name,str) and name.strip():
            ps=coordinates(g);x,y=point([sum(p[0] for p in ps)/len(ps),sum(p[1] for p in ps)/len(ps)])
            if 55<x<850 and 110<y<550: labels.append((x,y,name[:36]))
    occupied=[]
    for x,y,label in labels:
        if all(abs(x-xx)>150 or abs(y-yy)>25 for xx,yy in occupied):
            d.text((x,y),label,font=font(15),fill='#566650',stroke_width=2,stroke_fill='#f1f5ef');occupied.append((x,y))
    if cache_key and cached is None:
        with _cache_lock:
            _overview_cache[cache_key]=im.copy()
            while len(_overview_cache)>2:_overview_cache.popitem(last=False)
    line(pts,'#ffffff',13);line(pts,'#057c70',8)
    route=pts if direction=='A-B' else list(reversed(pts))
    # Arrow at the longest edge, following the intended walk.
    edges=[(point(a),point(b)) for a,b in zip(route,route[1:])]
    aa,bb=max(edges,key=lambda e:math.dist(*e));dx,dy=bb[0]-aa[0],bb[1]-aa[1];length=math.hypot(dx,dy)
    if length>1:
        ux,uy=dx/length,dy/length;x,y=(aa[0]+bb[0])/2,(aa[1]+bb[1])/2
        d.polygon([(x+ux*15,y+uy*15),(x-ux*10-uy*10,y-uy*10+ux*10),(x-ux*10+uy*10,y-uy*10-ux*10)],fill='#003c37')
    for label,p in [('A',pts[0]),('B',pts[-1])]:
        x,y=point(p);d.ellipse((x-14,y-14,x+14,y+14),fill='#ffffff',outline='#057c70',width=3)
        d.text((x,y),label,font=font(18),fill='#003c37',anchor='mm')
    # Draw title and footer last; long geometry never obscures them.
    d.rectangle((0,0,width,88),fill='#083f3a')
    d.text((28,18),'Segmento '+str(segment['number'])[:38],font=font(28),fill='white')
    d.text((28,54),('Visão geral' if mode=='overview' else 'Mapa de aproximação')+'  ·  '+direction.replace('-',' → '),font=font(18),fill='#d2eeea')
    d.rectangle((0,582,width,height),fill='white')
    start,end=('A','B') if direction=='A-B' else ('B','A')
    d.text((28,596),f'Início {start}  →  Final {end}  ·  confirme os marcos no local',font=font(21),fill='#083f3a')
    d.text((28,632),'Mapa r'+str(base['map_revision'])+' · Coordenadas WGS84 · GPS é apenas orientação aproximada',font=font(16),fill='#53645e')
    d.line([(915,163),(915,113)],fill='#083f3a',width=3);d.polygon([(915,104),(908,119),(922,119)],fill='#083f3a');d.text((915,181),'N',font=font(18),fill='#083f3a',anchor='mm')
    meters=min((1,2,5,10,20,50,100,200,500,1000,2000),key=lambda m:abs(m*scale-110))
    d.rectangle((25,526,215,578),fill='white');d.line([(40,550),(40+meters*scale,550)],fill='#083f3a',width=3)
    d.text((40,555),f'{meters} m (aprox.)',font=font(14),fill='#083f3a')
    out=io.BytesIO();im.save(out,'PNG');return out.getvalue()
