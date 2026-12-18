"""Synthetic fixtures only. Never publish/import in a production catalog."""
import json,zipfile,hashlib,io,struct,zlib
from pathlib import Path
root=Path(__file__).parent

def png():
 def chunk(t,d):return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
 # inspectable schematic, no photographic evidence
 w,h=640,360
 rows=[]
 for y in range(h):
  row=bytearray()
  for x in range(w):
   lane=140<y<220
   pixel=(30,92,99) if lane else (246,240,225)
   if lane and x%35<4:pixel=(227,196,100)
   if (x-50)**2+(y-180)**2<400 or (x-590)**2+(y-180)**2<400:pixel=(170,66,54)
   row.extend(pixel)
  rows.append(b'\x00'+row)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b'')

def package(version=2,count=20):
 pid=f'synthetic-package-v{version}'
 missions=[];files={};features=[]
 for i in range(count):
  sid=f'mapa/segmento/{i+1}';geom={'type':'LineString','coordinates':[[-43.131,-22.902],[-43.1308,-22.902]]};s={'id':sid,'rev':7,'number':str(i+1),'geometry':geom,'attributes':{}}
  m={'id':f'synthetic-mission-{i+1}','project_id':'synthetic-tactile-tests','base_id':'synthetic-base','map_revision':12,'revision':1,'status':'issued','package_id':pid,'issued_at':'2026-11-05T12:00:00-03:00','created_at':'2026-11-05T12:00:00-03:00','updated_at':'2026-11-05T12:00:00-03:00','title':f'Missão sintética {i+1}','campaign':'Testes sintéticos','operator':{'id':f'synthetic-agent-{i%2}','name':'Agente sintético'},'instructions':'Somente fixture de teste; não usar em campo.','tile_cm':None,'segments':[s],'contexts':{sid:{'start_description':'Marco A sintético','end_description':'Marco B sintético','context':'Cenário sintético','direction':'B-A' if i%2==0 else 'A-B'}},'checks':[],'profile_version':1,'profile':{'required_media':{'start_photo':True,'end_photo':True,'video':True},'checks':{},'answers':{}}}
  if version==2:
   m['module_version']=2;m['operator']={'id':'synthetic-agent-0','name':'Agente sintético'}
   m['collection']={'media':{k:True for k in ['start_photo','end_photo','start_alert_photo','end_alert_photo','detail_photo','video']},'answers':{'wetness':True},'sensors':{k:k!='gps_track' for k in ['gps_endpoints','gps_track','compass','orientation','pace','altitude','steps']}}
   m['return_contact']={'email':'contact@example.invalid'}
   m['profile_version']='tactile-inspection-1.0'
   m['checks']=['inventory','condition','width','obstacles','lrv','special']
   # Exact catalog metadata, imported from the project's supplied Python-profile mirror.
   catalog=json.loads((root/'inspection-checks.json').read_text())
   m['profile']={'checks':catalog,'answers':{},'required_media':['start_photo','end_photo','video']}
   a,b=geom['coordinates'];start,end=(b,a) if i%2==0 else (a,b)
   m['locator']={'coordinate_system':'EPSG:4326','a':a,'b':b,'start':start,'end':end,'direction':m['contexts'][sid]['direction'],'advisory_radius_m':25,'gps_required':False,'bounds':[min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])],'overview_file':f'guides/'+m['id']+'-overview.png','detail_file':f'guides/'+m['id']+'-detail.png'}
   for mode in ['overview','detail']:files[m['locator'][mode+'_file']]=png()
  missions.append(m);features.append({'type':'Feature','id':sid,'geometry':geom,'properties':{'number':str(i+1)}})
 files['missions.json']=json.dumps(missions,ensure_ascii=False).encode();files['map.geojson']=json.dumps({'type':'FeatureCollection','features':features}).encode()
 if version==2:
  base={'id':'synthetic-base','project_id':'synthetic-tactile-tests','project_name':'Testes sintéticos','imported_at':'2026-11-05T12:00:00-03:00','map_revision':12,'geojson':json.loads(files['map.geojson']),'segments':[m['segments'][0] for m in missions]}
  bundle={'id':pid,'project_id':base['project_id'],'title':'Pacote sintético','created_at':'2026-11-05T12:00:00-03:00','mission_ids':[m['id'] for m in missions],'mission_revisions':{m['id']:m['revision'] for m in missions},'revision':1}
  files['base.json']=json.dumps(base).encode();files['bundle.json']=json.dumps(bundle).encode()
 manifest={'format':'gragoata-field','schema_version':2,'module_id':'tactile','module_version':version,'project_id':'synthetic-tactile-tests','package_id':pid,'kind':'missions','created_at':'2026-11-05T12:00:00-03:00','checksums':{n:hashlib.sha256(b).hexdigest() for n,b in files.items()}}
 files['manifest.json']=json.dumps(manifest).encode();out=io.BytesIO()
 with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as z:
  for n,b in files.items():z.writestr(n,b)
 (root/f'missions-profile-{version}.zip').write_bytes(out.getvalue());(root/f'missions-profile-{version}.json').write_text(json.dumps(missions,ensure_ascii=False,indent=2))
package(1,1);package(2,20)

