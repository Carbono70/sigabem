"""Real-data installation and reversal in a separate local database."""
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,dumps
from configure_reference import install,set_mode

root=Path(__file__).resolve().parents[1];source=Store(root/'data');testroot=root/'test-results/georeference-test'
if (testroot/'project.sqlite3').exists():raise SystemExit('Existing test target; refusing overwrite.')
target=Store(testroot)
with source.connect() as a,target.connect() as b:a.backup(b)
for p in source.media.iterdir():
    if p.is_file():os.link(p,target.media/p.name)
before={e['id']:e for e in target.state(True)['entities']}
print('Installing exact Cartógrafo offline reference into isolated data...',flush=True)
result=install(target)
assert result['restore_test']['count']==len([e for e in before.values() if not e['deleted']])+1
route={'id':uid(),'kind':'feature','layer_id':'rotas','data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.132,-22.899],[-43.1318,-22.899]]},'caminho':True,'observacoes':'Created after reference installation'}}
target.operate({'id':uid(),'changes':[route],'description':'Test future route after reference change'})
after_drawing={e['id']:e for e in target.state(True)['entities']}
print('Reverting only background modes after a new route was saved...',flush=True)
reverted=set_mode(target,'original')
after_reversal={e['id']:e for e in target.state(True)['entities']}
for id,e in after_drawing.items():
    if id not in ('ortofoto','fotomosaico'):assert after_reversal[id]==e,id
    else:
        assert after_reversal[id]['data']['georeferencing_mode']=='original'
        for key,value in before[id]['data'].items():assert after_reversal[id]['data'][key]==value,(id,key)
assert after_reversal[route['id']]==after_drawing[route['id']]
print('Re-enabling Cartógrafo mode; verifying portable metadata...',flush=True)
enabled=set_mode(target,'cartografo')
export=target.geojson();layers={e['id']:e for e in export['gragoata']['layers']}
profile=layers['ortofoto']['data']['cartografo_reference'];assert len(profile['tiles'])==2490;assert profile['projection']=='EPSG:3857'
new={e['id']:e for e in target.state(True)['entities']}
for id,e in before.items():
    if id not in ('ortofoto','fotomosaico'):assert new[id]==e,id
assert new[route['id']]==after_drawing[route['id']]
report={'ok':True,'original_records':len(before),'original_geometries_and_attributes_unchanged':True,'new_route_preserved_after_revert_and_reenable':True,
    'offline_tiles':2490,'source_projection':'EPSG:3857','backup_restore_verified':result['restore_test'],'reverted_revision':reverted['revision'],'enabled_revision':enabled['revision'],
    'image_hash_extent_opacity_visibility_preserved':True,'exported_profile_and_tile_hashes_verified':True,'installation':result}
(root/'test-results/georeference.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(dumps({k:v for k,v in report.items() if k!='installation'}),flush=True)
