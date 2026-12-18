"""Derived outdoor location regions. No changes to paths, graph or source footprints."""
import sys,json,math,re,hashlib,uuid,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'vendor/partition'))
from shapely.geometry import shape,mapping,box,Point,Polygon,MultiPolygon,LineString
from shapely.ops import transform,unary_union,polygonize
from shapely import make_valid, distance as distances
from shapely.prepared import prep
from pyproj import Transformer
XY=Transformer.from_crs(4326,31983,always_xy=True).transform
LL=Transformer.from_crs(31983,4326,always_xy=True).transform
LOCK=threading.Lock()
LAYER='particionamento';GEN='outdoor-partition-v1'
def config():
 raw=(ROOT/'criterios-particionamento.txt').read_bytes();c=json.loads(raw.decode('utf-8-sig'))
 for k in ['bem_proximo_m','proximo_m','grade_m','entre_blocos_distancia_maxima_m','entre_blocos_desvio_maximo_m']:
  if isinstance(c.get(k),bool) or not isinstance(c.get(k),(float,int)) or not math.isfinite(c[k]) or c[k]<=0:raise ValueError('Critério inválido: '+k)
 if not 1<=c['grade_m']<=10 or not c['bem_proximo_m']<c['proximo_m']<=100:raise ValueError('Grade deve ser de 1 a 10 m; 0 < bem próximo < próximo <= 100 m.')
 if c.get('versao')!=2 or not isinstance(c.get('nomes_por_id'),dict) or not isinstance(c.get('ignorar_edificacoes_ids'),list):raise ValueError('Formato dos critérios inválido.')
 for k in ['area_minima_referencia_m2','rua_meia_largura_m','proaes_margem_m','figueira_raio_m']:
  if isinstance(c.get(k),bool) or not isinstance(c.get(k),(int,float)) or not math.isfinite(c[k]) or c[k]<=0:raise ValueError('Critério inválido: '+k)
 if not re.fullmatch(r'#[0-9a-fA-F]{6}',c.get('cor','')):raise ValueError('Cor inválida.')
 if not isinstance(c.get('entradas_referencia'),dict) or any(not isinstance(v,str) or not v.strip() for v in c['entradas_referencia'].values()):raise ValueError('Lista de entradas inválida.')
 if not isinstance(c.get('entrada_raios_por_id',{}),dict) or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not 1<=v<=20 for v in c.get('entrada_raios_por_id',{}).values()):raise ValueError('Raio específico de entrada inválido.')
 if isinstance(c.get('entrada_raio_m'),bool) or not isinstance(c.get('entrada_raio_m'),(float,int)) or not 1<=c['entrada_raio_m']<=20:raise ValueError('Raio de entrada deve ser entre 1 e 20 m.')
 if not 0<c.get('orla_bem_proximo_m',0)<c.get('orla_proximo_m',0)<=100:raise ValueError('Raios da orla inválidos.')
 shore=LineString(c.get('orla_linha',[]))
 if shore.is_empty or not shore.is_valid or not shore.is_simple:raise ValueError('Linha da orla inválida.')
 if not isinstance(c.get('blocos_com_pilotis'),list) or any(not isinstance(x,str) or not re.fullmatch(r'Bloco [A-Z]',x) for x in c['blocos_com_pilotis']):raise ValueError('Lista de blocos com pilotis inválida.')
 if not isinstance(c.get('preencher_vazios_edificacoes_ids'),list):raise ValueError('Lista de interiores inválida.')
 if not isinstance(c.get('bem_proximo_por_referencia_m'),dict) or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<v<c['proximo_m'] for v in c['bem_proximo_por_referencia_m'].values()):raise ValueError('Faixa específica inválida.')
 if isinstance(c.get('bosque_margem_m'),bool) or not isinstance(c.get('bosque_margem_m'),(int,float)) or not 0<=c['bosque_margem_m']<=20:raise ValueError('Margem do bosque inválida.')
 if not isinstance(c.get('referencias_externas_ids',[]),list):raise ValueError('Lista de referências externas inválida.')
 if not isinstance(c.get('proximo_por_referencia_m',{}),dict) or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not c['bem_proximo_m']<v<=100 for v in c.get('proximo_por_referencia_m',{}).values()):raise ValueError('Alcance específico inválido.')
 return c,hashlib.sha256(raw).hexdigest()
def polygons(g):
 if g.is_empty:return []
 if isinstance(g,Polygon):return [g]
 if hasattr(g,'geoms'):return [p for x in g.geoms for p in polygons(x)]
 return []
def poly(g):return unary_union(polygons(make_valid(g)))
def short_name(name):
 m=re.search(r'\bBloco\s+([A-Z])\b',name,re.I)
 if m:return 'Bloco '+m[1].upper()
 for pattern,label in [('biblioteca central','Biblioteca Central'),('restaurante universit','Restaurante Universitário'),('iacs','IACS')]:
  if pattern in name.casefold():return label
 return name.strip()
def inputs(state,c):
 es={e['id']:e for e in state['entities'] if not e['deleted']};layers={i:e['data'] for i,e in es.items() if e['kind']=='layer'}
 def under(id,ancestor):
  seen=set()
  while id and id not in seen:
   if id==ancestor:return True
   seen.add(id);id=layers.get(id,{}).get('parent')
  return False
 campus=poly(transform(XY,shape(es['aoi/campus_gragoata']['data']['geometry'])))
 labels={}
 for e in es.values():
  if e['kind']=='label' and e['data'].get('feature_id') and e['data'].get('text'):labels.setdefault(e['data']['feature_id'],e['data']['text'])
 grouped={};covered=[];sources=[]
 for e in es.values():
  d=e['data'];g=d.get('geometry',{})
  if e['kind']!='feature' or g.get('type') not in ['Polygon','MultiPolygon'] or not under(e.get('layer_id'),'edificacoes'):continue
  if e['id'] in c['ignorar_edificacoes_ids']:continue
  geom=poly(transform(XY,shape(g)))
  if e['id'] in c.get('preencher_vazios_edificacoes_ids',[]):geom=unary_union([Polygon(p.exterior) for p in polygons(geom)])
  if geom.is_empty:continue
  sources.append({'id':e['id'],'rev':e['rev']})
  if layers.get(e['layer_id'],{}).get('purpose')=='covered_areas' or e['layer_id']=='edificacoes-pilotis-passagens-cobertas':covered.append((e['id'],geom));continue
  name=short_name(str(c['nomes_por_id'].get(e['id']) or labels.get(e['id']) or d.get('name') or 'Edificação sem identificação'))
  item=grouped.setdefault(name,{'name':name,'ids':[],'parts':[]});item['ids'].append(e['id']);item['parts'].append(geom)
 buildings=[{**v,'g':unary_union(v['parts'])} for _,v in sorted(grouped.items())]
 if not buildings:raise ValueError('Nenhuma edificação de referência disponível.')
 indoor=unary_union([b['g'] for b in buildings if not any(id in c.get('referencias_externas_ids',[]) for id in b['ids'])]);outside=poly(campus.difference(indoor))
 return outside,buildings,covered,sources,campus,indoor
def region_name(text):
 for noun in ['Biblioteca Central','Colméia','Educação Infantil Coluni (Creche UFF)','Galeria de Arte','Moradia Estudantil','Pista de Atletismo']:
  text=text.replace(' de '+noun,' à '+noun).replace(' ao '+noun,' à '+noun)
 for noun in ['IACS','Instituto de Ciências Humanas e Filosofia','Instituto de Educação Física','Novo Instituto de Biologia','Restaurante Universitário']:
  text=text.replace(' de '+noun,' ao '+noun)
 text=re.sub(r'^Entre Bloco ([A-Z]) e Bloco ([A-Z])$',r'Entre os Blocos \1 e \2',text)
 return text

def generate(state,c,chash):
 return generate_simple(state,c,chash)

def generate_simple(state,c,chash):
 outside,all_buildings,covered,sources,campus,indoor=inputs(state,c)
 es=[e for e in state['entities'] if not e['deleted']]
 refs=[b for b in all_buildings if (b['g'].area>=c['area_minima_referencia_m2'] or b['name'] in c['referencias_adicionais']) and not any(word.casefold() in b['name'].casefold() for word in c['nao_usar_referencia'])]
 if not refs:raise ValueError('Nenhuma referência principal disponível.')
 groups={};remaining=outside;special_report=[]
 def add(key,text,g):
  if not g.is_empty:groups.setdefault(key,{'text':text,'parts':[]})['parts'].append(g)
 def reserve(kind,text,ids,g):
  nonlocal remaining
  g=poly(g.intersection(remaining));add((kind,text,tuple(sorted(ids))),text,g);remaining=poly(remaining.difference(g));special_report.append({'kind':kind,'name':text,'ids':ids,'area_m2':g.area})
 shore=transform(XY,LineString(c['orla_linha']))
 reserve('shore_very_near','Bem próximo da orla',['aoi/campus_gragoata'],shore.buffer(c['orla_bem_proximo_m']))
 reserve('shore_near','Próximo da orla',['aoi/campus_gragoata'],shore.buffer(c['orla_proximo_m']))
 sources.append({'id':'aoi/campus_gragoata','rev':next(e['rev'] for e in es if e['id']=='aoi/campus_gragoata')})
 routes=[e for e in es if e['kind']=='feature' and e['data'].get('type')=='route']
 grove=[e for e in routes if not e['data'].get('rua') and e['data'].get('number') in c['bosque_segmentos']]
 lines=[transform(XY,shape(e['data']['geometry'])) for e in grove]
 rings=list(polygonize(unary_union(lines)))
 if not rings:
  closer=[e for e in routes if not e['data'].get('rua') and e['data'].get('number')==c['bosque_fechamento_segmento']]
  if len(closer)!=1:raise ValueError('Perímetro do bosque aberto: revisar segmentos de fechamento.')
  grove+=closer;lines += [transform(XY,shape(closer[0]['data']['geometry']))];rings=list(polygonize(unary_union(lines)))
 if len(rings)!=1:raise ValueError('Não foi possível identificar um único perímetro fechado para o Bosque dos Ipês.')
 reserve('grove','Bosque dos Ipês',[e['id'] for e in grove],rings[0].buffer(c['bosque_margem_m']))
 proaes=[b for b in all_buildings if b['name']=='Contêineres da PROAES']
 if len(proaes)!=1:raise ValueError('Referência conjunta dos contêineres da PROAES ausente.')
 reserve('proaes','Contêineres da PROAES',proaes[0]['ids'],proaes[0]['g'].convex_hull.buffer(c['proaes_margem_m']))
 for b in all_buildings:
  if any(id in c.get('referencias_externas_ids',[]) for id in b['ids']):reserve('outdoor_landmark',b['name'],b['ids'],b['g'])
 entries=[];entry_meta={};byid={e['id']:e for e in es}
 for id,text in sorted(c['entradas_referencia'].items()):
  e=byid.get(id)
  if not e or e['kind']!='feature' or e['data'].get('geometry',{}).get('type')!='Point':raise ValueError('Entrada ausente ou não pontual: '+id)
  d=e['data']
  if d.get('poi_active') is False:
   special_report.append({'kind':'entry','ids':[id],'name':text,'skipped':'inactive'});continue
  node=byid.get(d.get('navigation_node_id'))
  if d.get('navigation_node_id') and (not node or node['kind']!='node'):raise ValueError('Nó de entrada inválido: '+id)
  coordinate=node['data']['coordinate'] if node else d['geometry']['coordinates']
  anchor=transform(XY,Point(coordinate));entries.append(e);radius=c.get('entrada_raios_por_id',{}).get(id,c['entrada_raio_m'])
  meta={'entry_id':id,'anchor_source':'navigation_node' if node else 'poi_position_approximate','anchor_node_id':node['id'] if node else None,'anchor_coordinate':coordinate,'radius_m':radius,'availability':d.get('poi_active'),'physical_access_not_inferred':True}
  entry_meta[id]=meta
  if node:sources.append({'id':node['id'],'rev':node['rev']})
  reserve('entry',text,[id],anchor.buffer(radius));special_report[-1].update(meta)
 parking=[e for e in es if e['kind']=='feature' and e['layer_id']=='rotas-rua-estacionamento' and e['data'].get('geometry',{}).get('type') in ['Polygon','MultiPolygon']]
 for e in sorted(parking,key=lambda e:e['id']):
  g=poly(transform(XY,shape(e['data']['geometry'])));b=min(refs,key=lambda b:(g.distance(b['g']),b['name']));name=(e['data'].get('name') or '').casefold()
  if 'iacs' in name:b=next((r for r in refs if r['name']=='IACS'),b)
  elif 'galeria' in name:b=next((r for r in refs if 'Galeria' in r['name']),b)
  reserve('parking','Estacionamento próximo '+('à Galeria de Arte' if 'Galeria' in b['name'] else 'ao '+b['name']),[e['id']]+b['ids'],g)
 roads=[e for e in routes if e['data'].get('rua') and e['data'].get('rua_pavimentada') is True and not e['data'].get('rua_terra')];road_area=unary_union([transform(XY,shape(e['data']['geometry'])).buffer(c['rua_meia_largura_m']) for e in roads]).intersection(remaining)
 remaining=poly(remaining.difference(road_area))
 fig=[e for e in es if e['kind']=='feature' and e['data'].get('geometry',{}).get('type')=='Point' and 'figueira' in (e['data'].get('name') or '').casefold()]
 if len(fig)!=1:raise ValueError('Identifique uma única Figueira no mapa.')
 figpoint=transform(XY,shape(fig[0]['data']['geometry']))
 near5=unary_union([b['g'].buffer(c['bem_proximo_por_referencia_m'].get(b['name'],c['bem_proximo_m'])) for b in refs]).intersection(remaining)
 near20=unary_union([b['g'].buffer(c.get('proximo_por_referencia_m',{}).get(b['name'],c['proximo_m'])) for b in refs]).intersection(remaining)
 fig20=figpoint.buffer(c['figueira_raio_m']).intersection(remaining).difference(near5);fig5=Polygon();far=remaining.difference(near20).difference(fig20)
 bands=[('road',road_area),('very_near',near5),('near',near20.difference(near5).difference(fig20)),('fig5',fig5),('fig20',fig20.difference(fig5)),('far',far.difference(fig20))]
 blocks=[b for b in refs if re.fullmatch(r'Bloco [A-Z]',b['name'])];pairs=[]
 for i,a in enumerate(blocks):
  for b in blocks[i+1:]:
   gap=a['g'].distance(b['g'])
   if 0<gap<=c['entre_blocos_distancia_maxima_m']:pairs.append((a,b,gap,prep(unary_union([a['g'],b['g']]).convex_hull)))
 center=campus.centroid;step=c['grade_m'];bounds=outside.bounds;rg=[b['g'] for b in refs]
 def classify(p,band):
  ds=distances(rg,p);b=refs[min(range(len(refs)),key=lambda i:(ds[i],refs[i]['name']))]
  if band=='road':return ('road',b['name'],tuple(b['ids'])), 'Rua próxima '+('à Galeria de Arte' if 'Galeria' in b['name'] else 'ao '+b['name'])
  if band=='very_near':
   eligible=[i for i in range(len(refs)) if ds[i]<=c['bem_proximo_por_referencia_m'].get(refs[i]['name'],c['bem_proximo_m'])+1e-7]
   if eligible:b=refs[min(eligible,key=lambda i:(ds[i],refs[i]['name']))]
  if band=='very_near':return ('very_near',b['name'],tuple(b['ids'])), 'Bem próximo de '+b['name']
  if band in ['fig5','fig20']:return ('fig20','Figueira',(fig[0]['id'],)), 'Próximo à figueira'
  possible=[]
  for a,z,gap,hull in pairs:
   if hull.covers(p):
    da=p.distance(a['g']);dz=p.distance(z['g'])
    if max(da,dz)<=c['entre_blocos_distancia_maxima_m'] and da+dz<=gap+c['entre_blocos_desvio_maximo_m']:possible.append((da+dz,a,z))
  if possible:
   _,a,z=min(possible,key=lambda t:(t[0],t[1]['name'],t[2]['name']));text='Entre '+a['name']+' e '+z['name'];return ('between',text,tuple(a['ids']+z['ids'])),text
  if band=='near':
   eligible=[i for i in range(len(refs)) if ds[i]<=c.get('proximo_por_referencia_m',{}).get(refs[i]['name'],c['proximo_m'])+1e-7]
   if eligible:b=refs[min(eligible,key=lambda i:(ds[i]>c['proximo_m'],ds[i],refs[i]['name']))]
  if band=='near':return ('near',b['name'],tuple(b['ids'])), 'Próximo de '+b['name']
  if band in ['fig5','fig20']:return ('fig20','Figueira',(fig[0]['id'],)), 'Próximo à figueira'
  dx,dy=p.x-center.x,p.y-center.y;direction=('leste' if dx>=0 else 'oeste') if abs(dx)>abs(dy) else ('norte' if dy>=0 else 'sul')
  return ('sector',direction,('aoi/campus_gragoata',)), 'Setor '+direction+' do campus'
 for band,region in bands:
  if region.is_empty:continue
  prepared=prep(region);x0,y0,x1,y1=region.bounds
  if (x1-x0)*(y1-y0)/step**2>400000:raise ValueError('Grade excede 400 mil células.')
  for ix in range(math.floor(x0/step),math.ceil(x1/step)):
   for iy in range(math.floor(y0/step),math.ceil(y1/step)):
    cell=box(ix*step,iy*step,(ix+1)*step,(iy+1)*step)
    if not prepared.intersects(cell):continue
    for fragment in polygons(cell.intersection(region)):
     if fragment.area>0:
      key,text=classify(fragment.representative_point(),band);add(key,text,fragment)
 features=[];labels=[];geoms=[]
 for key,v in sorted(groups.items()):
  g=poly(unary_union(v['parts']));geoms.append(g);id='partition/'+str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps(key,ensure_ascii=False)));point=max(polygons(g),key=lambda x:x.area).representative_point()
  if key[0] in ['near','very_near'] and key[1] in c['blocos_com_pilotis']:v['text']=('Bem próximo' if key[0]=='very_near' else 'Próximo')+' do pilotis do '+key[1]
  v['text']=region_name(c.get('nomes_regioes_por_id',{}).get(id,v['text']))
  if key[0] in ['near','very_near'] and re.fullmatch(r'Bloco [A-Z]',key[1]) and key[1] not in c['blocos_com_pilotis']:v['text']=('Bem próximo' if key[0]=='very_near' else 'Próximo')+' ao '+key[1]
  d={'type':'polygon','name':v['text'],'geometry':mapping(transform(LL,g)),'style':{'color':c['cor'],'width':1.2,'dashed':True,'fill':'#ffffff00'},'generated_by':GEN,'algorithm_version':2,'region_kind':key[0],'reference_ids':list(key[2]),'source_revision':state['project']['revision'],'criteria_sha256':chash,'area_m2':g.area,'metric_crs':'EPSG:31983','classification_grid_m':step,'gnss_policy':'uncertainty_area_must_fit_region','navigation_approved':False}
  if key[0]=='road':d['road_source_ids']=[e['id'] for e in roads if transform(XY,shape(e['data']['geometry'])).buffer(c['rua_meia_largura_m']).intersects(g)]
  if key[0]=='entry':d['entry_reference']=entry_meta[key[2][0]]
  features.append({'id':id,'kind':'feature','layer_id':LAYER,'data':d});labels.append({'id':id+'/label','kind':'label','layer_id':LAYER,'data':{'type':'label','text':v['text'],'feature_id':id,'geometry':mapping(transform(LL,point)),'fontSize':11,'color':c['cor'],'generated_by':GEN,'source_revision':state['project']['revision']}})
 union=unary_union(geoms);gap=outside.difference(union).area;overlap=sum(g.area for g in geoms)-union.area;intrusion=union.intersection(indoor).area
 if max(gap,overlap,intrusion)>0.01:raise ValueError('Falha de cobertura ou sobreposição no particionamento.')
 report={'source_revision':state['project']['revision'],'criteria_sha256':chash,'regions':len(features),'labels':len(labels),'outside_area_m2':outside.area,'uncovered_m2':gap,'overlap_m2':max(0,overlap),'indoor_overlap_m2':intrusion,'sources':sources+[{'id':e['id'],'rev':e['rev']} for e in grove+roads+parking+fig+entries],'criteria':c,'algorithm':GEN,'algorithm_version':2,'landmarks':[{'name':b['name'],'ids':b['ids'],'area_m2':b['g'].area} for b in refs],'special_areas':special_report,'polygon_parts':sum(len(polygons(g)) for g in geoms),'region_areas':[{'id':e['id'],'name':e['data']['name'],'area_m2':e['data']['area_m2']} for e in features]}
 return json.loads(json.dumps(features+labels)),report

def update(store,expected_revision,Problem=None):
 if Problem is None:
  from server import Problem
 if not LOCK.acquire(False):raise Problem('Particionamento já está sendo atualizado.',409)
 try:
  state=store.state(True)
  if state['project']['revision']!=expected_revision:raise Problem('Mapa mudou. Atualize a página e tente novamente.',409)
  c,chash=config();objects,report=generate(state,c,chash);old={e['id']:e for e in state['entities']};layer=old.get(LAYER)
  data={**(layer['data'] if layer else {}),'name':'Particionamento','type':'mixed','purpose':'outdoor_partition','parent':None,'visible':True,'locked':False,'opacity':1,'order':9,'partition_report':report}
  changes=[{'id':LAYER,'kind':'layer','layer_id':None,'expected_rev':layer['rev'] if layer else 0,'data':data}]
  ids={e['id'] for e in objects}
  for e in objects:changes.append({**e,'expected_rev':old[e['id']]['rev'] if e['id'] in old else 0})
  for e in old.values():
   if not e['deleted'] and e['data'].get('generated_by')==GEN and e['id'] not in ids:changes.append({**e,'expected_rev':e['rev'],'deleted':True})
  # If user-created associations refer to generated regions that disappear, Store
  # validation blocks deletion; do not silently detach those associations.
  checkpoint=store.backup('antes de atualizar particionamento')
  result=store.operate({'id':str(uuid.uuid4()),'actor':'Ricardo / particionamento','session':'partition','description':'Atualizar particionamento externo por proximidade','expected_project_revision':expected_revision,'changes':changes})
  return {'revision':result['revision'],'operation_id':result['operation_id'],'checkpoint':checkpoint,'report':report}
 except ValueError as exc:raise Problem(str(exc),400)
 finally:LOCK.release()
