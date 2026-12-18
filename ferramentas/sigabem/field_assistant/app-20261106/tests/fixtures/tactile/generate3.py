"""Synthetic contract3 fixtures; not a campus catalog or real field evidence."""
import json, zipfile, hashlib, copy
from pathlib import Path
root=Path(__file__).parent
with zipfile.ZipFile(root/'missions-profile-2.zip') as z:
 template=json.loads(z.read('missions.json'))[0]
 png=z.read(template['locator']['detail_file'])
segments=[]
for i in range(3):
 a=[-43.131+i*.0002,-22.902]; b=[a[0]+.0002,a[1]]
 direction='B-A' if i==1 else 'A-B'
 geom={'type':'LineString','coordinates':[b,a] if direction=='B-A' else [a,b]}
 segments.append({'id':f'synthetic/v3/segment/{i}','rev':7,'number':str(i+1),'geometry':geom,'attributes':{'piso_tatil':True,'nodeA':f'n{i+1}' if direction=='B-A' else f'n{i}','nodeB':f'n{i}' if direction=='B-A' else f'n{i+1}'}})
features=[{'type':'Feature','id':s['id'],'geometry':s['geometry'],'properties':s['attributes']} for s in segments]
features.append({'type':'Feature','id':'synthetic-building','properties':{'name':'Edificação sintética'},'geometry':{'type':'Polygon','coordinates':[[[-43.131,-22.9021],[-43.1308,-22.9021],[-43.1308,-22.9023],[-43.131,-22.9023],[-43.131,-22.9021]]]}})
base={'id':'synthetic-base-3','project_id':'synthetic-tactile-v3','project_name':'Fixture contrato3','imported_at':'2026-11-07T22:00:00Z','map_revision':1,'geojson':{'type':'FeatureCollection','features':features},'segments':segments}
missions=[];files={}
for capture in ['express','full']:
 for traversal in ['single','sequence']:
  m=copy.deepcopy(template);mid=f'synthetic-v3-{capture}-{traversal}'
  m.update(id=mid,title=f'Sintética {capture} {traversal}',project_id=base['project_id'],base_id=base['id'],map_revision=1,package_id='synthetic-package-3',module_version=3,capture_mode=capture,traversal_mode=traversal,segments=copy.deepcopy(segments[:1] if traversal=='single' else segments),contexts={},traversal=[],locators=[])
  for i,s in enumerate(m['segments']):
   direction='B-A' if i==1 else 'A-B';a,b=s['geometry']['coordinates'];start,end=(b,a) if direction=='B-A' else (a,b)
   m['contexts'][s['id']]={'direction':direction,'start_description':'Marco A sintético','end_description':'Marco B sintético','context':'Somente teste'}
   m['traversal'].append({'step_index':i,'segment_id':s['id'],'segment_rev':s['rev'],'direction':direction,'start_node_id':s['attributes']['nodeB' if direction=='B-A' else 'nodeA'],'end_node_id':s['attributes']['nodeA' if direction=='B-A' else 'nodeB']})
   loc={'step_index':i,'segment_id':s['id'],'coordinate_system':'EPSG:4326','a':a,'b':b,'start':start,'end':end,'direction':direction,'advisory_radius_m':25,'gps_required':False,'bounds':[min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])]}
   for mode in ['overview','detail']:
    name=f'guides/{mid}-step-{i:03d}-{mode}.png';loc[mode+'_file']=name;files[name]=png
   m['locators'].append(loc)
  m['locator']=copy.deepcopy(m['locators'][0]);m['capture_guidance']={'preferred_width':1920,'preferred_height':1080,'preferred_fps':30,'target_duration_seconds':60}
  if capture=='express':
   m['collection']['media']={k:k=='video' for k in m['collection']['media']};m['collection']['answers']['wetness']=False;m['profile']['required_media']=['video']
  missions.append(m)
bundle={'id':'synthetic-package-3','project_id':base['project_id'],'title':'Quatro combinações sintéticas','created_at':'2026-11-07T22:00:00Z','revision':1,'mission_ids':[m['id'] for m in missions],'mission_revisions':{m['id']:m['revision'] for m in missions}}
for name,value in [('base.json',base),('map.geojson',base['geojson']),('bundle.json',bundle),('missions.json',missions)]:files[name]=json.dumps(value,ensure_ascii=False).encode()
manifest={'format':'gragoata-field','schema_version':2,'module_id':'tactile','module_version':3,'project_id':base['project_id'],'package_id':bundle['id'],'kind':'missions','created_at':bundle['created_at'],'checksums':{n:hashlib.sha256(b).hexdigest() for n,b in files.items()}}
with zipfile.ZipFile(root/'missions-profile-3.zip','w',compression=zipfile.ZIP_STORED) as z:
 z.writestr('manifest.json',json.dumps(manifest));
 for n,b in files.items():z.writestr(n,b)
(root/'missions-profile-3.json').write_text(json.dumps(missions,ensure_ascii=False,indent=2))
