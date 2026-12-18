"""Build an independent, reviewable vector proposal from COPIED references only."""
import json, math, random, uuid
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
W,H=1811,1376
def xy(p):
    lon,lat=p[:2];s=256*2**20
    return [round(((lon+180)/360*s-398645*256)/6400*W,3),round(((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*s-592825*256)/4864*H,3)]
def convert(c):
    return xy(c) if isinstance(c[0],(int,float)) else [convert(x) for x in c]
refs=json.loads((ROOT/'audit/referencias-extraidas.json').read_text(encoding='utf8'))
features=[]
def add(layer,name,points=None,**more):
    f={'id':str(uuid.uuid5(uuid.NAMESPACE_URL,'atelie-gragoata/'+name+'/'+str(len(features)))),'layer':layer,'name':name,'type':'polygon','rings':[points] if points else [],'status':'proposto','source':'Interpretação visual da ortofoto municipal 2019','style':{},**more}
    if f['type'] in ['line','curve']: f['points']=points
    features.append(f);return f
boundary=next(f for f in refs if f['layer']=='limite')
campus=convert(boundary['geometry']['coordinates'])
add('fundo','Terreno do campus',rings=campus,style={'fill':'#efece1','stroke':'#b4b3a5','strokeWidth':1.2},status='referência',source='Cópia do limite do campus')
for i,f in enumerate([f for f in refs if f['layer']=='edificacoes-contornos']):
    add('predios',f['name'] or f'Edificação {i+1}',rings=convert(f['geometry']['coordinates']),source='Cópia do contorno existente; revisão visual pendente',sourceId=f['id'],roof=True)

# Closed surfaces traced in the photographic reference coordinate system.
for name,pts in [
('Gramado da orla norte',[[138,457],[339,398],[596,320],[847,234],[1093,143],[1360,48],[1478,16],[1477,61],[1338,99],[1105,185],[870,265],[677,334],[593,354],[539,397],[358,451],[185,483]]),
('Gramado esportivo norte',[[1088,269],[1166,239],[1280,199],[1417,125],[1430,173],[1421,253],[1326,293],[1190,359],[1077,361]]),
('Gramado lateral da pista',[[843,292],[918,261],[1020,243],[1085,255],[1086,462],[1055,563],[1031,640],[966,702],[912,679],[843,641],[870,562],[857,369]]),
('Jardim da orla oeste',[[83,588],[104,526],[125,500],[162,487],[150,548],[157,627],[187,719],[184,777],[197,872],[176,943],[153,997],[133,1048],[111,1113],[72,1173],[47,1230],[11,1350],[12,1256],[53,1104],[95,938],[115,847],[118,744],[100,662]]),
('Jardins do IACS',[[167,535],[353,507],[378,558],[361,626],[335,685],[328,776],[267,811],[217,802],[198,718],[171,628]]),
('Jardim central da biblioteca',[[346,457],[414,439],[465,443],[527,428],[558,424],[565,581],[524,592],[491,615],[469,629],[405,647],[372,608],[373,547]]),
('Jardim da galeria',[[199,771],[259,772],[318,791],[362,836],[378,902],[350,946],[239,930],[196,888]]),
('Jardim do Santander',[[368,735],[411,730],[453,760],[478,806],[513,840],[492,893],[465,927],[408,928],[372,903],[349,830]]),
('Jardim do restaurante',[[737,662],[775,645],[817,636],[875,666],[908,717],[913,808],[891,855],[840,892],[774,900],[719,848],[721,783]]),
('Gramado central sul',[[475,978],[593,960],[671,941],[732,901],[770,928],[831,937],[851,997],[788,1064],[683,1118],[570,1190],[479,1223],[450,1162],[460,1080]]),
('Jardim entre biologia e ICHF',[[205,1034],[239,1026],[412,1030],[421,1044],[375,1050],[209,1049]]),
('Jardim entre blocos sul 1',[[205,1080],[376,1082],[396,1100],[223,1101]]),
('Jardim entre blocos sul 2',[[224,1138],[394,1138],[418,1163],[249,1165]]),
('Jardim da moradia',[[89,1168],[150,1157],[227,1153],[239,1212],[280,1223],[311,1261],[266,1311],[186,1320],[92,1322],[65,1279]])]: add('grama',name,pts)
for i,(x,y,width) in enumerate([(581,459,175),(581,514,178),(584,568,195),(565,627,213),(528,682,204),(505,743,185),(521,798,186)]):
    add('grama',f'Jardim entre blocos {i+1}',[[x,y],[x+width,y],[x+width-5,y+13],[x-6,y+13]])

for name,pts in [
('Estacionamento norte dos blocos',[[585,370],[630,350],[761,347],[815,362],[826,405],[580,411]]),
('Estacionamento lateral dos blocos',[[765,411],[809,411],[827,616],[784,643],[777,580]]),
('Estacionamento central',[[450,918],[565,906],[661,884],[701,896],[685,930],[584,962],[473,977],[448,958]]),
('Estacionamento do Instituto de Biologia',[[417,961],[444,958],[449,1053],[430,1057],[424,1015]]),
('Estacionamento junto ao IACS',[[429,654],[455,663],[501,678],[485,701],[448,687],[413,692]]),
('Estacionamento esportivo',[[1197,380],[1331,320],[1404,277],[1440,266],[1448,282],[1405,304],[1335,344],[1205,400]])]:add('estacionamento',name,pts)

for name,pts in [
('Via interna norte',[[560,373],[588,348],[647,333],[733,328],[796,336],[826,355],[838,397],[849,491],[858,579],[850,628],[828,658],[815,650],[833,619],[839,582],[832,495],[823,398],[814,366],[789,352],[733,344],[650,350],[598,364],[577,387]]),
('Via central dos blocos',[[815,641],[828,657],[781,700],[750,747],[725,803],[701,860],[678,899],[662,896],[684,853],[709,797],[735,738],[769,688]]),
('Via interna oeste',[[555,429],[569,437],[539,490],[521,548],[506,603],[487,645],[467,675],[442,714],[420,756],[406,794],[393,818],[378,827],[369,860],[378,901],[415,939],[451,947],[481,955],[469,970],[445,964],[411,954],[372,917],[356,864],[365,822],[383,809],[392,789],[407,749],[427,706],[452,668],[473,635],[491,597],[505,542],[522,482]]),
('Via de acesso ao campus',[[828,653],[848,645],[892,671],[929,704],[943,730],[931,741],[917,714],[881,684],[847,664]]),
('Via sul',[[433,979],[450,980],[453,1073],[461,1127],[476,1189],[480,1217],[466,1228],[459,1193],[445,1129],[437,1077]])]:add('ruas',name,pts)

# Pedestrian surfaces remain editable centre lines with real rendered widths.
paths=[
('Passeio da orla',[[152,955],[159,910],[150,844],[142,756],[127,669],[113,590],[125,531],[145,491],[192,472],[278,460],[356,451],[443,422],[531,391],[597,350],[682,327],[771,326],[814,338]],9),
('Passeio norte da pista',[[819,339],[849,298],[893,281],[964,262],[1059,227],[1148,193],[1248,161],[1354,123],[1434,82],[1502,65],[1616,76],[1700,104]],7),
('Passeio esportivo',[[1073,648],[1111,593],[1153,531],[1203,473],[1249,427],[1313,379],[1378,340],[1436,303],[1492,270],[1572,235]],8),
('Acesso à biblioteca',[[390,590],[424,598],[466,600],[501,588],[540,584]],8),
('Acesso ao IACS',[[180,764],[222,760],[303,757],[355,724],[406,702]],8),
('Acesso à galeria',[[171,930],[208,920],[245,906],[292,899],[347,908],[378,922]],8),
('Acesso ao Santander',[[351,830],[375,838],[411,832],[459,840],[484,861],[514,868]],7),
('Acesso ao restaurante',[[721,752],[758,747],[781,760],[809,783],[859,811],[883,834]],10),
('Passeio entre pista e blocos',[[854,355],[863,425],[866,517],[869,588],[850,642],[880,676],[911,686],[944,670],[989,633]],7),
('Caminho do jardim sul',[[465,978],[487,1018],[514,1060],[550,1094],[598,1118],[651,1115],[704,1086],[754,1050],[800,1001],[828,958]],6),
('Acesso ao CDG',[[458,1072],[431,1089],[419,1113]],6),
('Passeio sul da moradia',[[66,1316],[149,1321],[227,1310],[290,1288],[348,1260],[406,1239],[473,1219]],8),
('Caminho leste do IACS',[[351,620],[345,675],[337,730],[327,785],[348,832]],6)]
for name,p,width in paths:add('caminhos',name,type='line',points=p,rings=[],style={'strokeWidth':width})
for i,(x,y,xx,yy) in enumerate([(547,441,579,439),(530,496,582,496),(510,551,581,549),(494,608,608,608),(477,665,562,663),(437,720,525,723),(410,779,505,779),(411,837,522,846),(205,1000,234,1000),(193,1060,204,1060),(208,1118,221,1118),(229,1183,249,1183)]):
    add('caminhos',f'Acesso ao bloco {i+1}',type='line',points=[[x,y],[xx,yy]],rings=[],style={'strokeWidth':7})

# Closed, compound athletic track; curves are preserved as sampled editable rings.
def track_ring(cx,top,bottom,rx,ry,n=48):
    return [[round(cx+rx*math.cos(a),2),round(top+ry*math.sin(a),2)] for a in np.linspace(math.pi,2*math.pi,n//2,endpoint=False)]+[[round(cx+rx*math.cos(a),2),round(bottom+ry*math.sin(a),2)] for a in np.linspace(0,math.pi,n//2,endpoint=False)]
outer=track_ring(970,357,540,111,89)
inner=track_ring(970,357,540,83,61)
track=add('predios','Pista de atletismo',rings=[outer,inner],subtype='track',style={'fill':'#c78567','stroke':'#a16852','strokeWidth':1.1},source='Contorno interpretado na ortofoto; acabamento inspirado no mosaico, data não confirmada',roof=False)
add('grama','Gramado interno da pista',rings=[inner],parentFeature=track['id'],style={'fill':'#b5c599'})
add('fundo','Piscina esportiva',[[1531,165],[1564,148],[1597,208],[1563,226]],style={'fill':'#afd3d3','stroke':'#7fa9aa','strokeWidth':1.2})

def inside(p,ring):
    x,y=p;result=False
    for a,b in zip(ring,ring[1:]+ring[:1]):
        if ((a[1]>y)!=(b[1]>y)) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:result=not result
    return result
def inside_feature(p,f):return bool(f.get('rings')) and inside(p,f['rings'][0]) and not any(inside(p,r) for r in f['rings'][1:])

# Analytical processing only: spectral/darkness/texture score + non-maximum spacing.
# These are canopy suggestions, not a certified count of trees.
im=Image.open(ROOT/'assets/ortofoto-2019.png').convert('RGB').resize((W,H))
a=np.asarray(im,dtype=float);r,g,b=a[:,:,0],a[:,:,1],a[:,:,2]
lum=(r+g+b)/3
score=(g-.55*r-.45*b)*2 + np.maximum(0,78-lum)*.22
score[(g<r*.88)|(lum<17)|(lum>118)]=0
smooth=np.asarray(Image.fromarray(np.clip(score*5,0,255).astype('uint8')).filter(ImageFilter.GaussianBlur(4)),dtype=float)
candidates=[]
for y in range(36,H-20,7):
    for x in range(36,W-20,7):
        if smooth[y,x]<45 or not inside([x,y],campus[0]):continue
        if 870<x<1075 and 285<y<635:continue
        if 1080<x<1420 and y<355:continue
        if any(inside_feature([x,y],f) for f in features if f['layer'] in ['predios','ruas','estacionamento']):continue
        candidates.append((smooth[y,x],x,y))
candidates.sort(reverse=True)
trees=[]
for s,x,y in candidates:
    radius=8+min(5,s/45)
    if any((x-xx)**2+(y-yy)**2<(radius+rr-5)**2 for xx,yy,rr in trees):continue
    trees.append((x,y,radius))
    if len(trees)>=420:break
for i,(x,y,radius) in enumerate(trees):
    add('arvores',f'Copa sugerida {i+1:03}',type='tree',rings=[],center=[x,y],radius=round(radius,1),status='estimado',source='Candidata de copa: cor, sombra e textura da ortofoto; revisar agrupamentos')

layers=[
{'id':'fundo','name':'Fundo','color':'#efece1','visible':True,'locked':False,'opacity':1,'order':0,'style':{'fill':'#efece1','stroke':'#b4b3a5','strokeWidth':1}},
{'id':'ruas','name':'Ruas','color':'#c8c6bb','visible':True,'locked':False,'opacity':1,'order':20,'style':{'fill':'#c8c6bb','stroke':'#b2b1a5','strokeWidth':.8}},
{'id':'caminhos','name':'Caminhos','color':'#e4d6ba','visible':True,'locked':False,'opacity':1,'order':30,'style':{'fill':'#e4d6ba','stroke':'#e4d6ba','strokeWidth':7}},
{'id':'estacionamento','name':'Estacionamento','color':'#dad5c8','visible':True,'locked':False,'opacity':1,'order':18,'style':{'fill':'#dad5c8','stroke':'#b8b4a7','strokeWidth':.9}},
{'id':'predios','name':'Prédios','color':'#eee9dc','visible':True,'locked':False,'opacity':1,'order':40,'style':{'fill':'#eee9dc','stroke':'#827d70','strokeWidth':1.25,'shadow':True}},
{'id':'vegetacao','name':'Vegetação','color':'#819972','visible':True,'locked':False,'opacity':1,'group':True},
{'id':'arvores','name':'Árvores','color':'#829c75','parent':'vegetacao','visible':True,'locked':False,'opacity':1,'order':50,'style':{'fill':'#829c75','stroke':'#677f5d','strokeWidth':.6,'shadow':True}},
{'id':'grama','name':'Grama','color':'#cbd3ae','parent':'vegetacao','visible':True,'locked':False,'opacity':1,'order':10,'style':{'fill':'#cbd3ae','stroke':'#b6c19c','strokeWidth':.6}}]
mosaic=next(f for f in refs if f['id']=='fotomosaico');ext=mosaic['extent'];tl=xy([ext[0],ext[3]]);br=xy([ext[2],ext[1]])
project={'schema':1,'id':'atelie-gragoata-independente-v1','name':'Gragoatá · estudo de paisagem','width':W,'height':H,'sample':[490,250,720,665],
 'georef':{'projection':'EPSG:3857','zoom':20,'tileLeft':398645,'tileTop':592825,'sourceWidth':6400,'sourceHeight':4864,'originalProjection':'EPSG:3857'},
 'references':[{'id':'ortofoto','name':'Ortofoto · 2019','url':'/assets/ortofoto-2019.png','opacity':.6,'visible':True,'box':[0,0,W,H]}, {'id':'mosaico','name':'Fotomosaico · data incerta','url':'/assets/fotomosaico.webp','opacity':.7,'visible':False,'box':[tl[0],tl[1],br[0]-tl[0],br[1]-tl[1]]}],
 'appearance':{'paper':'#f7f4ec','water':'#dce7e3','shadows':True,'roofDetails':True,'trackLanes':True,'treeDetail':True,'lineScale':1},
 'layers':layers,'features':features,'sourceNote':'Proposta inicial para revisão. Geometrias copiadas e interpretação da ortofoto 2019. Mosaico com data de captura desconhecida. Sem veículos no desenho.',
 'historyNote':'Aplicativo e banco independentes. Nenhuma conexão de escrita com as aplicações de origem.'}
if (ROOT/'assets/referencia-sem-carros.png').exists():
    project['references'].append({'id':'limpa','name':'Sem carros · apoio por IA','url':'/assets/referencia-sem-carros.png','opacity':.7,'visible':False,'box':[0,0,W,H],'note':'Derivada por IA. Pode conter reconstruções; compare a geometria com a ortofoto original.'})
(ROOT/'data/initial.json').write_text(json.dumps(project,ensure_ascii=False,separators=(',',':')),encoding='utf8')
report={'features':len(features),'trees':len(trees),'layers':{l['name']:sum(f['layer']==l['id'] for f in features) for l in layers},'method':'Cópia de 30 contornos, vetorização visual de superfícies e detecção espectral de candidatas de copa','status':'Proposta não revisada','sample':project['sample'],'original_applications':'Somente leitura; aplicativo independente'}
(ROOT/'audit/processamento.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False))
