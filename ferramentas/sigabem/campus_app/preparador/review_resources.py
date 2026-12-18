"""Optional review resources. No authorization, route or audio mutation."""
import copy,math
from core import encoded,digest,require,route_path

def settings(p):
    value=p.get('review_options',{})
    require(isinstance(value,dict),'Opções de revisão inválidas.')
    require(type(value.get('enabled',False)) is bool,'Inclusão de revisão inválida.')
    for key,limit in [('columns',26),('rows',100)]:
        require(type(value.get(key,8)) is int and 1<=value.get(key,8)<=limit,'Grade inválida: '+key)
    ids=value.get('route_ids',[r['id'] for r in p['routes']])
    require(isinstance(ids,list) and len(ids)==len(set(ids)) and all(i in {r['id'] for r in p['routes']} for i in ids),'Seleção de trajetos de revisão inválida.')
    return {'route_ids':ids,'enabled':value.get('enabled',False),'columns':value.get('columns',8),'rows':value.get('rows',8)}

def building_context(p,extent):
    snapshot=p['source']['snapshot']; buildings=snapshot.get('buildings')
    if buildings is None:
        # Recover only from the immutable, hash-checked import; never another map.
        from core import BASE,import_source
        file=BASE/'workspace/sources'/(p['source']['sha256']+'.source')
        if file.is_file():
            raw=file.read_bytes();require(digest(raw)==p['source']['sha256'],'Integridade da fonte de edificações inválida.')
            buildings=import_source(raw,p['source']['filename'])['snapshot'].get('buildings')
    if buildings is None:return [],['Fonte antiga sem contornos disponíveis; reimporte o mapa em novo projeto para incluir edificações.']
    xmin,ymin,xmax,ymax=extent;dx=max(xmax-xmin,.00001)*.15;dy=max(ymax-ymin,.00001)*.15
    require(isinstance(buildings,list) and len(buildings)<=2000,'Limite de 2000 edificações excedido.')
    selected=[];seen=set();total_vertices=0
    for b in buildings:
        require(isinstance(b,dict) and isinstance(b.get('id'),str) and bool(b['id'].strip()) and b['id'] not in seen,'Identificador de edificação vazio ou duplicado.')
        seen.add(b['id'])
        require(b.get('name') is None or isinstance(b['name'],str),'Nome de edificação inválido.')
        g=b.get('geometry',{});kind=g.get('type');polygons=[g.get('coordinates')] if kind=='Polygon' else g.get('coordinates') if kind=='MultiPolygon' else None
        require(isinstance(polygons,list) and 0<len(polygons)<=1000,'Contorno de edificação inválido: '+b['id'])
        vertices=[]
        for polygon in polygons:
            require(isinstance(polygon,list) and 1<=len(polygon)<=1000,'Polígono vazio: '+b['id'])
            for ring in polygon:
                require(isinstance(ring,list) and 4<=len(ring)<=10000,'Anel de edificação inválido: '+b['id'])
                require(all(isinstance(pt,list) and len(pt)==2 and all(type(v) in [int,float] and math.isfinite(v) for v in pt) for pt in ring),'Coordenadas de edificação inválidas.')
                total_vertices+=len(ring)
                require(total_vertices<=100000,'Limite de 100000 vértices de edificações excedido.')
                require(ring[0]==ring[-1],'Contorno de edificação não fechado: '+b['id']);vertices.extend(ring)
        bx0=min(pt[0] for pt in vertices);bx1=max(pt[0] for pt in vertices);by0=min(pt[1] for pt in vertices);by1=max(pt[1] for pt in vertices)
        if bx1>=xmin-dx and bx0<=xmax+dx and by1>=ymin-dy and by0<=ymax+dy:
            selected.append({'building_id':b['id'],'name':b.get('name'),'original_geometry':copy.deepcopy(g),'polygons':polygons,'vertices':vertices})
    return selected,[]

def scheme(p,r,m=None):
    cfg=settings(p);snapshot=p['source']['snapshot'];byid={s['id']:s for s in snapshot['segments']}
    path=route_path(p,r['origin'],r['destination'],r['segment_ids'])
    route_nodes={byid[x['id']].get(k) for x in path for k in ['nodeA','nodeB']};route_nodes.discard(None)
    context=[s for s in snapshot['segments'] if s['id'] not in r['segment_ids'] and (s.get('nodeA') in route_nodes or s.get('nodeB') in route_nodes)]
    require(len(context)<=2000,'Mais de 2000 ramos contextuais.')
    included=[byid[x['id']] for x in path]+context;points=[]
    for s in included:
        g=s.get('geometry',{});pts=g.get('coordinates',[])
        require(g.get('type')=='LineString' and 2<=len(pts)<=10000,'Geometria inválida no segmento '+str(s.get('number',s['id'])))
        require(all(isinstance(pt,list) and len(pt)==2 and all(type(v) in [int,float] and math.isfinite(v) for v in pt) for pt in pts),'Coordenadas inválidas.')
        points.extend(pts)
    xmin=min(pt[0] for pt in points);xmax=max(pt[0] for pt in points);ymin=min(pt[1] for pt in points);ymax=max(pt[1] for pt in points)
    buildings,building_warnings=building_context(p,[xmin,ymin,xmax,ymax])
    for b in buildings:points.extend(b['vertices'])
    xmin=min(pt[0] for pt in points);xmax=max(pt[0] for pt in points);ymin=min(pt[1] for pt in points);ymax=max(pt[1] for pt in points)
    # Deterministic padding only for degenerate extents; never clamp coordinates.
    if xmin==xmax:xmin-=.000001;xmax+=.000001
    if ymin==ymax:ymin-=.000001;ymax+=.000001
    def normalized(pts):
        out=[[(x-xmin)/(xmax-xmin),(ymax-y)/(ymax-ymin)] for x,y in pts]
        require(all(0<=v<=1 for pt in out for v in pt),'Geometria fora da extensão.');return out
    segments=[];warnings=building_warnings
    for item in path:
        s=byid[item['id']];name=str(s.get('number',s['id']))
        for key in ['rampa']:
            require(s.get(key) is None or type(s.get(key)) is bool,'Segmento '+name+': valor inválido para '+key+'. Use sim, não ou não informado.')
            if s.get(key) is None:warnings.append('Segmento '+name+': '+('piso tátil de alerta' if key=='tatil_alerta' else 'rampa')+' não informado. O dado permanece desconhecido; não significa ausência.')
        slope=s.get('slope_direction');require(slope in [None,'forward','reverse'],'Sentido de rampa inválido: '+name)
        if s.get('rampa') and slope is None:warnings.append('Segmento '+name+': sentido de subida da rampa desconhecido.')
        coords=s['geometry']['coordinates'];oriented=coords if item['forward'] else coords[::-1]
        segments.append({'segment_id':s['id'],'number':s['number'],'forward':item['forward'],'start_node_id':s['nodeA'] if item['forward'] else s['nodeB'],'end_node_id':s['nodeB'] if item['forward'] else s['nodeA'],'original_geometry':copy.deepcopy(s['geometry']),'oriented_geometry':{'type':'LineString','coordinates':oriented},'normalized_geometry':normalized(oriented),'stairs':s.get('escada'),'ramp':s.get('rampa'),'slope_direction':slope,'tactile_paving':s.get('piso_tatil')})
        # Retain explicit legacy metadata only; never infer a point alert from a segment.
        if type(s.get('tatil_alerta')) is bool:segments[-1]['alert_surface']=s['tatil_alerta']
    for a,b in zip(segments,segments[1:]):require(a['end_node_id']==b['start_node_id'],'Descontinuidade explícita do percurso.')
    branches=[]
    for s in context:
        branch={'segment_id':s['id'],'normalized_geometry':normalized(s['geometry']['coordinates']),'original_geometry':copy.deepcopy(s['geometry'])}
        for original,key in [('nodeA','start_node_id'),('nodeB','end_node_id')]:
            if s.get(original):branch[key]=s[original]
            else:warnings.append('Ramo '+str(s.get('number',s['id']))+': extremidade sem nó; não inferir conexão por proximidade.')
        branches.append(branch)
    names={x['id']:x['name'] for x in snapshot['pois']}
    if m:
        mr=next(x for x in m['routes'] if x['id']==r['id'])
        sections=[copy.deepcopy(s) for s in m['sections'] if s['id'] in mr['section_ids']]
        instructions=[copy.deepcopy(i) for i in m['instructions'] if i['id'] in mr['instruction_ids']]
        aids={x.get('audio_id') for x in sections+instructions}|{mr.get('overview_audio_id'),mr.get('farewell_audio_id')}
        audio=[copy.deepcopy(a) for a in m['audio'] if a['id'] in aids]
        require([i['id'] for i in instructions]==mr['instruction_ids'],'Ordem das instruções divergente.')
        require([sid for sec in sections for sid in sec['instruction_ids']]==mr['instruction_ids'],'Vínculos de trechos divergentes.')
        if instructions:require([i['segment_id'] for i in instructions]==r['segment_ids'],'Vínculos instrução/segmento divergentes.')
    else:
        sections=[{'id':s['id'],'title':s['title'],'text':s['text'],'instruction_ids':[r['id']+'-'+sid for sid in s['segment_ids']]} for s in r['sections']]
        instructions=[];audio=[]
    description='De '+names[r['origin']]+' até '+names[r['destination']]+'. Segmentos no sentido do percurso: '+', '.join(str(s['number']) for s in segments)+'. '
    for s in segments:
        description+='Segmento '+str(s['number'])+': nó '+s['start_node_id']+' até '+s['end_node_id']+'. '+('Rampa cadastrada. ' if s['ramp'] else '')+('Piso tátil cadastrado no segmento. ' if s['tactile_paving'] is True else '')
    description+=' Ramos contextuais: '+str(len(branches))+'. '+ ' '.join(s.get('text','') for s in sections)
    result={'schema_version':1,'scheme_id':r['id']+'-review','source':{'package_id':p['package_id'],'package_version':p['version'],'campus_id':snapshot['project_id'],'source_revision':snapshot['revision']},'route_id':r['id'],'coordinate_system':{'id':'EPSG:4326','axis_order':['longitude','latitude']},'extent':[xmin,ymin,xmax,ymax],'orientation':{'north':'up','normalization_origin':'top-left','route_direction':r['origin']+' -> '+r['destination']},'grid':{'columns':cfg['columns'],'rows':cfg['rows'],'fixed':True},'segments':segments,'context_segments':branches,'sections':sections,'instructions':instructions,'audio_refs':audio,'description':{'origin':names[r['origin']],'destination':names[r['destination']],'ordered_segment_numbers':[s['number'] for s in segments],'route_text':description,'notes':'Geometria e atributos do mapa; sem validação em campo. '+' '.join(warnings)}}
    result['buildings']=[{'building_id':b['building_id'],'name':b['name'],'original_geometry':b['original_geometry'],'normalized_polygons':[[normalized(ring) for ring in polygon] for polygon in b['polygons']]} for b in buildings]
    result['building_context_version']=1
    result['description']['notes']+=' Silhuetas cartográficas de '+str(len(buildings))+' edificações; não indicam entradas ou passagens.'
    result['scheme_version']='v1-'+digest(encoded(result))[:24]
    return result,warnings

def preview(p):
    result={'routes':[],'errors':[],'warnings':[]}
    settings(p)
    for r in p['routes']:
        try:
            s,w=scheme(p,r);result['routes'].append({'title':r['title'],'scheme':s});result['warnings'].extend(r['title']+': '+x for x in w)
        except (ValueError,KeyError,TypeError) as e:result['errors'].append(r['title']+': '+str(e))
    if not p['routes']:result['errors'].append('Crie ao menos um trajeto para gerar esquemas.')
    return result

def attach(p,m,files):
    if not settings(p)['enabled']:return
    for name in list(files):
        if name.startswith('review/'):del files[name]
    entries=[]
    for r in p['routes']:
        if r['id'] not in settings(p)['route_ids']:continue
        s,_=scheme(p,r,m);data=encoded(s);sha=digest(data);path='review/'+sha+'.json';files[path]=data
        entries.append({'route_id':r['id'],'scheme_id':s['scheme_id'],'scheme_version':s['scheme_version'],'path':path,'sha256':sha})
    require(bool(entries),'Crie trajetos antes de incluir recursos de revisão.')
    data=encoded({'schema_version':1,'schemes':entries});files['review/index.json']=data
    m['review_resources']={'schema_version':1,'capabilities':['review-scheme-v1','review-location-v1'],'index_path':'review/index.json','index_sha256':digest(data)}
