"""Read-only map audit and draft package compiler. Never certifies field routes."""
from __future__ import annotations
import argparse, hashlib, heapq, html, itertools, json, math, sqlite3
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

BASE=Path(__file__).resolve().parent
POI_IDS={x:f'final/GRG-FINAL-POI-GRA-NO-00{n}' for x,n in zip('ABC',[3,4,5])}
FIELDS=('number','geometry','nodeA','nodeB','piso_tatil','tatil_direcional','tatil_alerta',
        'tatil_interrupcoes','estado','status','escada','rampa','rua','faixa_pedestre','acessivel','measured_length_m')

def distance(a,b):
    lon1,lat1,lon2,lat2=map(math.radians,[*a,*b])
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371008.8*2*math.asin(min(1,math.sqrt(h)))

def read_snapshot(db):
    # A consistent read transaction includes WAL contents, with writes prohibited by URI.
    with sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True) as conn:
        conn.execute('PRAGMA query_only=ON');conn.execute('BEGIN')
        project=conn.execute('SELECT id,name,revision FROM project').fetchone()
        raw=conn.execute('SELECT id,kind,layer_id,rev,data FROM entities WHERE deleted=0').fetchall()
    entities=[{'id':i,'kind':k,'layer':l,'rev':r,'data':json.loads(d)} for i,k,l,r,d in raw]
    nodes={e['id']:e['data']['coordinate'] for e in entities if e['kind']=='node' and 'coordinate' in e['data']}
    routes=[{'id':e['id'],'rev':e['rev'],**{f:e['data'].get(f) for f in FIELDS}} for e in entities
            if e['kind']=='feature' and e['layer']=='rotas' and e['data'].get('piso_tatil') is True]
    byid={e['id']:e for e in entities}
    pois=[]
    for letter,id_ in POI_IDS.items():
        if id_ not in byid:raise ValueError(f'Entrada {letter} ausente: {id_}')
        d=byid[id_]['data']
        pois.append({'id':letter,'source_id':id_,'name':d.get('display_name') or d.get('name'),
            'coordinates':d['geometry']['coordinates'],'active':d.get('poi_active'),
            'destination':d.get('poi_destination'),'tactile_access':d.get('tactile_paving','unknown'),
            'source_node_id':d.get('navigation_node_id') or d.get('node_id'),'description':d.get('description')})
    return {'project_id':project[0],'project_name':project[1],'revision':project[2],
            'pois':pois,'nodes':nodes,'segments':routes}

def build_graph(snapshot):
    """Explicit identity only. Micrometre tolerance validates references, never joins."""
    graph=defaultdict(list);coords={};issues=[];edges={}
    coordinate_nodes=defaultdict(list)
    for nid,coord in snapshot['nodes'].items():coordinate_nodes[tuple(coord)].append(nid)
    def endpoint(seg,key,coord):
        nid=seg.get(key)
        if nid:
            if nid not in snapshot['nodes'] or distance(snapshot['nodes'][nid],coord)>1e-6:
                issues.append({'segment_id':seg['id'],'number':seg.get('number'),'issue':'node_coordinate_mismatch','end':key})
                return None
            return 'node:'+nid
        issues.append({'segment_id':seg['id'],'issue':'endpoint_without_explicit_node','end':key})
        return 'unlinked:'+seg['id']+':'+key
    for seg in sorted(snapshot['segments'],key=lambda s:s['id']):
        geom=seg.get('geometry') or {}
        if geom.get('type')!='LineString' or len(geom.get('coordinates',[]))<2:continue
        if seg.get('escada') is True:
            issues.append({'segment_id':seg['id'],'number':seg.get('number'),'issue':'stairs_excluded'});continue
        points=geom['coordinates'];a=endpoint(seg,'nodeA',points[0]);b=endpoint(seg,'nodeB',points[-1])
        if not a or not b or a==b:continue
        length=sum(distance(x,y) for x,y in zip(points,points[1:]))
        coords[a]=points[0];coords[b]=points[-1];edges[seg['id']]={**seg,'a':a,'b':b,'length_m':length}
        # Both directions are a diagnostic hypothesis, never publication approval.
        graph[a].append((b,seg['id'],length));graph[b].append((a,seg['id'],length))
    return dict(graph),coords,edges,issues

def components(graph):
    result={};idx=0
    for start in graph:
        if start in result:continue
        idx+=1;q=deque([start]);result[start]=idx
        while q:
            for node,_,_ in graph[q.popleft()]:
                if node not in result:result[node]=idx;q.append(node)
    return result

def shortest(graph,start,end,banned_edges=frozenset(),banned_nodes=frozenset()):
    if start in banned_nodes or end in banned_nodes:return None
    queue=[(0,start,[],[start])];best={start:0}
    while queue:
        cost,node,edges,nodes=heapq.heappop(queue)
        if cost>best[node]:continue
        if node==end:return {'cost':cost,'edges':edges,'nodes':nodes}
        for nxt,e,w in graph.get(node,[]):
            if e in banned_edges or nxt in banned_nodes:continue
            new=cost+w
            if new<best.get(nxt,float('inf')):
                best[nxt]=new;heapq.heappush(queue,(new,nxt,edges+[e],nodes+[nxt]))
    return None

def alternatives(graph,start,end,k=3):
    """Yen loopless paths; no fabricated connections. Draft analysis only."""
    first=shortest(graph,start,end)
    if not first:return []
    paths=[first];candidates=[];seen={tuple(first['edges'])};serial=itertools.count()
    weights={e:w for adjacent in graph.values() for _,e,w in adjacent}
    for _ in range(k-1):
        last=paths[-1]
        for i,node in enumerate(last['nodes'][:-1]):
            root=last['edges'][:i];rootnodes=last['nodes'][:i+1]
            banned={p['edges'][i] for p in paths if len(p['edges'])>i and p['edges'][:i]==root}
            spur=shortest(graph,node,end,banned,set(rootnodes[:-1]))
            if not spur:continue
            seq=root+spur['edges'];key=tuple(seq)
            if key in seen:continue
            seen.add(key);cost=sum(weights[e] for e in root)+spur['cost']
            heapq.heappush(candidates,(cost,next(serial),{'cost':cost,'edges':seq,'nodes':rootnodes[:-1]+spur['nodes']}))
        if not candidates:break
        paths.append(heapq.heappop(candidates)[2])
    return paths

def compile_snapshot(snapshot):
    graph,coords,edges,issues=build_graph(snapshot);comps=components(graph)
    anchors={};anchor_report=[];explicit_anchors=set()
    for poi in snapshot['pois']:
        nearest=sorted(((distance(poi['coordinates'],pt),n) for n,pt in coords.items()))[:5]
        anchor_report.append({'poi':poi['id'],'source_id':poi['source_id'],
            'candidates':[{'node':n,'gap_m':round(d,3),'component':comps[n],
                           'segments':[edges[e]['number'] for _,e,_ in graph[n]]} for d,n in nearest]})
        if poi['active'] is not False and poi['destination'] is True:
            explicit='node:'+str(poi.get('source_node_id') or '')
            if explicit in coords:
                anchors[poi['id']]=(0,explicit);explicit_anchors.add(poi['id'])
                anchor_report[-1]['explicit_node']=explicit
                anchor_report[-1]['visual_offset_m']=distance(poi['coordinates'],coords[explicit])
            elif nearest:anchors[poi['id']]=nearest[0]
    routes=[];pairs=[]
    for origin,dest in itertools.permutations(snapshot['pois'],2):
        a,b=origin['id'],dest['id'];found=[]
        if a in anchors and b in anchors:
            found=alternatives(graph,anchors[a][1],anchors[b][1])
        pairs.append({'origin':a,'destination':b,'candidate_count':len(found),
            'status':('connected_explicit_entrances' if {a,b} <= explicit_anchors else 'draft_connections_unverified') if found else 'no_path_between_nearest_endpoints',
            'anchor_selection':{p:('explicit_poi_node' if p in explicit_anchors else 'nearest endpoint candidate only; access unverified') for p in [a,b]}})
        for idx,path in enumerate(found,1):
            sid=path['edges'];rid=f'{a}-{b}-{idx}'
            routes.append({'id':rid,'origin':a,'destination':b,'title':f'Alternativa {idx} para revisão',
                'status':'draft','eligible':False,'distance_m':round(path['cost'],1),
                'distance_method':('estimated_polyline_between_linked_entrances' if {a,b} <= explicit_anchors else 'estimated_polyline_excludes_unverified_entrance_gaps'),
                'estimated_time_minutes':None,'recommendation_reason':None,
                'overview':('Percurso entre entradas vinculadas à rede. Sentidos e referências de orientação ainda precisam de validação.' if {a,b} <= explicit_anchors else 'Candidato cartográfico. Vínculos das entradas, sentidos e referências ainda precisam de validação.')+' Não liberado para orientação.',
                'conditions':[{'code':'entrance_graph_links','status':'documented' if {a,b} <= explicit_anchors else 'unknown'},
                    {'code':'bidirectional_assumed_for_analysis','status':'unknown'},
                    {'code':'field_references_unverified','status':'unknown'}],
                'section_ids':[],'instruction_ids':[],'segment_ids':sid,
                'segment_numbers':[edges[e]['number'] for e in sid],
                'origin_gap_m':round(anchors[a][0],3),'destination_gap_m':round(anchors[b][0],3)})
    used={e for r in routes for e in r['segment_ids']}
    package={'format':'campus-accessible-navigation','schema_version':1,
        'package_id':f'gragoata-abc-r{snapshot["revision"]}-draft','package_version':f'0.1.{snapshot["revision"]}',
        'campus_id':'gragoata','source_revision':snapshot['revision'],
        'generated_at':datetime.now(timezone.utc).isoformat(),'publication_status':'draft',
        'pois':snapshot['pois'],'routes':routes,'sections':[],'instructions':[],'audio':[],
        'segments':[edges[e] for e in sorted(used)]}
    near_gaps=[]
    for a,b in itertools.combinations(coords,2):
        if comps[a]==comps[b]:continue
        gap=distance(coords[a],coords[b])
        if gap<0.10:
            near_gaps.append({'gap_m':gap,'possible_numeric_precision':gap<0.000001,'a':a,'b':b,'coordinates_a':coords[a],'coordinates_b':coords[b],
                'segments_a':[edges[e]['number'] for _,e,_ in graph[a]],
                'segments_b':[edges[e]['number'] for _,e,_ in graph[b]],
                'action':'Revisar conectividade no Mapa; não foi corrigida automaticamente.'})
    audit={'revision':snapshot['revision'],'tactile_segments':len(snapshot['segments']),
        'graph_edges':len(edges),'graph_nodes':len(graph),'components':len(set(comps.values())),
        'issues':issues,'entrances':anchor_report,'pairs':pairs,'near_disconnected_endpoints':sorted(near_gaps,key=lambda x:x['gap_m']),
        'limitations':['Vínculos explícitos são respeitados; não equivalem à aprovação das instruções de caminhada.',
            'Proximidade usada apenas para escolher âncoras de diagnóstico; não cria conectores.',
            'Conexões por nós explícitos consistentes; proximidade ou coincidência de coordenadas não cria conexão.',
            'Grafo analítico bidirecional. Nenhuma direção de circulação foi certificada.']}
    return package,audit

def map_svg(snapshot,package):
    selected={e for r in package['routes'] for e in r['segment_ids']}
    points=[p['coordinates'] for p in package['pois']]
    points += [p for s in snapshot['segments'] if s['id'] in selected for p in s['geometry']['coordinates']]
    lon0=sum(p[0] for p in points)/len(points);lat0=sum(p[1] for p in points)/len(points)
    def xy(p):return ((p[0]-lon0)*111195*math.cos(math.radians(lat0)),-(p[1]-lat0)*111195)
    pos=[xy(p) for p in points];xmin=min(p[0] for p in pos)-25;ymin=min(p[1] for p in pos)-15
    width=max(p[0] for p in pos)-xmin+25;height=max(p[1] for p in pos)-ymin+15
    svg=f'<svg role="img" aria-label="Recorte cartográfico de revisão dos acessos A, B e C; linha verde é caminho candidato, não aprovado" viewBox="{xmin} {ymin} {width} {height}">'
    svg+='<title>Mapa de revisão A–B–C</title>'
    for seg in snapshot['segments']:
        pts=[xy(p) for p in (seg.get('geometry') or {}).get('coordinates',[])]
        if not pts:continue
        color='#075e53' if seg['id'] in selected else '#b5bbb7'
        svg+='<polyline fill="none" stroke="'+color+'" stroke-width="0.7" points="'+' '.join(f'{x},{y}' for x,y in pts)+'" />'
        if seg['id'] in selected or seg.get('number') in [142,143,144,410,131,132]:
            x,y=pts[len(pts)//2];svg+=f'<text x="{x+0.5}" y="{y-0.5}" font-size="2.2">{seg.get("number")}</text>'
    for p in package['pois']:
        x,y=xy(p['coordinates']);svg+=f'<circle cx="{x}" cy="{y}" r="1.4" fill="#a34b19"/><text x="{x+2}" y="{y+1}" font-size="4" font-weight="bold">{p["id"]}</text>'
    return svg+'</svg>'

def report(package,audit,out,snapshot):
    esc=html.escape
    labels={'connected_explicit_entrances':'Entradas vinculadas — caminhos encontrados', 'draft_connections_unverified':'Caminhos encontrados — vínculos das entradas pendentes', 'no_path_between_nearest_endpoints':'Nenhum caminho encontrado'}
    rows=''.join(f'<tr><td>{r["origin"]} → {r["destination"]}</td><td>{r["candidate_count"]}</td><td>{esc(labels.get(r["status"],r["status"]))}</td></tr>' for r in audit['pairs'])
    anchors=''.join(f'<h3>Bloco {a["poi"]}</h3><p>{"Entrada vinculada explicitamente à rede." if a.get("explicit_node") else "Sem vínculo explícito: ponto próximo usado apenas para diagnóstico."}</p><details><summary>Pontos próximos (referência técnica)</summary><pre>{esc(json.dumps(a["candidates"],ensure_ascii=False,indent=2))}</pre></details>' for a in audit['entrances'])
    content=f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Diagnóstico A–B–C</title><style>body{{font:18px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px;color:#153d39}}table{{border-collapse:collapse}}td,th{{padding:12px;border:1px solid #aaa}}pre{{white-space:pre-wrap}}svg{{width:100%;height:auto;background:#f5f5ef}}a{{color:#075e53}}</style><h1>Diagnóstico dos Blocos A, B e C</h1><p>Revisão {audit['revision']}. Somente leitura. Nenhum trajeto liberado para orientação.</p><p>{audit['tactile_segments']} segmentos táteis no mapa; {audit['graph_edges']} aproveitados no grafo diagnóstico; {audit['components']} componentes.</p><h2>Alternativas candidatas</h2><p>Cada linha mostra um sentido de viagem. A busca apresenta até três caminhos distintos por sentido, sem afirmar que são todos os possíveis. Vínculos explícitos das entradas têm prioridade; na ausência deles, a proximidade serve apenas ao diagnóstico. As distâncias são estimadas pelo desenho. Conectividade não certifica condições físicas ou instruções de caminhada.</p><table><tr><th>Par</th><th>Candidatos</th><th>Estado</th></tr>{rows}</table><h2>Inspeção dos acessos</h2>{anchors}<h2>Pendências</h2><ul>'''+''.join('<li>'+esc(t)+'</li>' for t in audit['limitations'])+'</ul>'
    content+='<h2>Recorte para revisão</h2><p>Verde: segmentos utilizados pelos candidatos A–B–C; cinza: demais segmentos. Rótulos são números do Mapa. Não é orientação de caminhada.</p>'+map_svg(snapshot,package)
    content+='<h2>Extremos próximos, mas desconectados (&lt; 10 cm)</h2><p>O levantamento abaixo inclui o mapa inteiro. possible_numeric_precision indica diferença inferior a um micrômetro: não confundir com uma falha física. Conferir identidade topológica e nós compartilhados.</p><pre>'+esc(json.dumps(audit['near_disconnected_endpoints'],ensure_ascii=False,indent=2))+'</pre>'
    content+='<h2>Caminhos candidatos</h2>'+''.join('<p><b>'+esc(r['id'])+'</b>: '+str(r['distance_m'])+' m estimados pela geometria. Segmentos: '+', '.join(map(str,r['segment_numbers']))+'</p>' for r in package['routes'])
    (out/'diagnostico.html').write_text(content,encoding='utf-8')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--db',type=Path,default=BASE.parent/'data/project.sqlite3');parser.add_argument('--out',type=Path,default=BASE/'build');args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    snapshot=read_snapshot(args.db);package,audit=compile_snapshot(snapshot)
    for name,data in [('snapshot.json',snapshot),('campus-abc.json',package),('audit.json',audit)]:
        (args.out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    report(package,audit,args.out,snapshot)
    print(json.dumps({'revision':snapshot['revision'],'graph_edges':audit['graph_edges'],'components':audit['components'],
        'entrances':audit['entrances'],'pairs':audit['pairs'],'issues':len(audit['issues'])},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
