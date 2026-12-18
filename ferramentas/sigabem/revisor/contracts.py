"""Validação espacial e identidade semântica; não modifica evidências recebidas."""
import copy
import hashlib
import json
import math

def check(ok, message):
    if not ok: raise ValueError(message)
def finite(x): return type(x) in (int,float) and math.isfinite(x)
def pair(p, normalized=False):
    return isinstance(p,list) and len(p)==2 and all(finite(v) and (not normalized or 0<=v<=1) for v in p)
def rings(polygons, normalized):
    check(isinstance(polygons,list) and 0<len(polygons)<=10000,'Polígonos inválidos.')
    count=0
    for poly in polygons:
        check(isinstance(poly,list) and len(poly)>0,'Polígono sem anéis.')
        for ring in poly:
            check(isinstance(ring,list) and len(ring)>=4 and all(pair(p,normalized) for p in ring) and ring[0]==ring[-1],'Anel inválido, aberto ou fora do referencial.')
            count+=len(ring); check(count<=200000,'Geometria excede limite de vértices.')

def validate_scheme(s):
    grid=s.get('grid',{}); extent=s.get('extent')
    check(isinstance(grid,dict) and type(grid.get('columns'))==int and type(grid.get('rows'))==int and 1<=grid['columns']<=100 and 1<=grid['rows']<=100 and grid.get('fixed') is True,'Grade fixa inválida.')
    check(isinstance(extent,list) and len(extent)==4 and all(finite(v) for v in extent) and extent[0]<extent[2] and extent[1]<extent[3],'Extensão inválida.')
    check(isinstance(s.get('coordinate_system'),dict) and isinstance(s.get('orientation'),dict),'Referencial incompleto.')
    check(s['orientation'].get('normalization_origin')=='top-left','Origem normalizada não suportada.')
    for field in ('segments','context_segments'):
        segments=s.get(field,[]); check(isinstance(segments,list) and len(segments)<=10000,'Segmentos inválidos.')
        ids=set()
        for seg in segments:
            check(isinstance(seg,dict) and isinstance(seg.get('segment_id'),str) and seg['segment_id'] not in ids,'ID de segmento inválido/duplicado.'); ids.add(seg['segment_id'])
            pts=seg.get('normalized_geometry')
            # Old proposal context branches may contain only original geometry.
            if pts is not None: check(isinstance(pts,list) and 2<=len(pts)<=200000 and all(pair(p,True) for p in pts),'Geometria normalizada inválida.')
            for key in ('ramp','tactile_paving','alert_surface'):
                if key in seg: check(seg[key] is None or type(seg[key])==bool,'Metadado booleano inválido: '+key)
            if 'slope_direction' in seg: check(seg['slope_direction'] in (None,'forward','reverse'),'Inclinação inválida.')
    buildings=s.get('buildings',[])
    check(isinstance(buildings,list) and len(buildings)<=10000,'Lista de prédios inválida.')
    if 'building_context_version' in s: check(type(s['building_context_version'])==int and s['building_context_version']==1,'Versão de contexto de prédios desconhecida.')
    if buildings: check(s.get('building_context_version')==1,'Prédios exigem building_context_version 1.')
    ids=set()
    for b in buildings:
        check(isinstance(b,dict) and isinstance(b.get('building_id'),str) and b['building_id'] and b['building_id'] not in ids,'Identidade de prédio inválida/duplicada.'); ids.add(b['building_id'])
        check(isinstance(b.get('name'),str),'Nome de prédio inválido.')
        g=b.get('original_geometry',{}); check(isinstance(g,dict) and g.get('type') in ('Polygon','MultiPolygon'),'Prédio sem silhueta original.')
        original=[g.get('coordinates')] if g['type']=='Polygon' else g.get('coordinates')
        normalized=b.get('normalized_polygons'); rings(original,False); rings(normalized,True)
        check(len(original)==len(normalized) and all(len(a)==len(b) and all(len(x)==len(y) for x,y in zip(a,b)) for a,b in zip(original,normalized)),'Silhueta normalizada perdeu polígonos/anéis/vértices.')

def semantic(a,source):
    """Ignore transport paths only. Unknown evidence stays unknown, never enriched."""
    value=copy.deepcopy(a)
    for field in ('photo_refs','audio_refs'):
        for ref in value.get(field,[]): ref.pop('path',None)
    context=value.get('context',{})
    if isinstance(context.get('scheme'),dict): context['scheme'].pop('path',None)
    # Export-level source can aggregate several captures; per-capture null wins.
    identity={k:context.get(ck,source.get(k)) for k,ck in [('package_id','package_id'),('version','package_version'),('campus_id','campus_id'),('source_revision','source_revision'),('sha256','source_sha256')]}
    return [value,identity]

def semantic_digest(a,source):
    return hashlib.sha256(json.dumps(semantic(a,source),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def audio_presentation(annotation,resources):
    if annotation.get('audio_refs'): return annotation['audio_refs']
    context=annotation['context']; result=[]; seen=set()
    for ref in [context.get('section'),*context.get('instructions',[])]:
        if not ref or not ref.get('audio_id'): continue
        identity=(ref['audio_id'],ref.get('audio_sha256'),ref.get('audio_text_hash'))
        if identity in seen: continue
        seen.add(identity)
        # No hash enrichment by id alone: two captures can share id, differ in bytes.
        result.append({'id':identity[0],'availability':'omitted','reason':'Áudio original não incluído no pacote do SigaBem.','text':ref.get('text') or '', 'sha256':identity[1], 'text_hash':identity[2]})
    return result
