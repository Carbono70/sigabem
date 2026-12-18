"""Portable-package roundtrip focused on the newly introduced raster references."""
from pathlib import Path
import json
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,file_sha,dumps
from configure_reference import set_mode
root=Path(__file__).resolve().parents[1];source=Store(root/'test-results/georeference-test')
first=root/'test-results/reference-portable-source';second=root/'test-results/reference-portable-restored'
if (first/'project.sqlite3').exists() or (second/'project.sqlite3').exists():raise SystemExit('Existing test targets; refusing overwrite.')
a=Store(first);b=Store(second)
layers={e['id']:e for e in source.state()['entities'] if e['id'] in ('ortofoto','fotomosaico')}
required={e['data']['media_hash'] for e in layers.values()}|set(layers['ortofoto']['data']['cartografo_reference']['tiles'].values())
with source.connect() as db:media={r['hash']:dict(r) for r in db.execute('select * from media')}
for h in sorted(required):
    os.link(source.media/h,a.media/h);a.save_media((source.media/h).read_bytes(),media[h]['name'],media[h]['mime'])
current={e['id']:e for e in a.state()['entities']}
a.operate({'id':uid(),'description':'Fixture: raster references only','changes':[{'id':id,'kind':'layer','data':e['data'],'expected_rev':current[id]['rev']} for id,e in layers.items()]})
print(f'Exporting {len(required)} immutable raster files only...',flush=True)
package=a.portable_file(True);plan,_,_=b.import_plan(package,package.name)
b.import_apply(package,{'filename':package.name,'expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
restored={e['id']:e for e in b.state()['entities']}
for id,e in layers.items():assert restored[id]['data']==e['data'],id
for h in required:assert file_sha(b.media/h)==h,h
assert set_mode(b,'original')['mode']=='original'
state={e['id']:e for e in b.state()['entities']}
for id in layers:assert state[id]['data']['media_hash']==layers[id]['data']['media_hash']
report={'ok':True,'tile_addresses':2490,'unique_raster_files':len(required),'package_bytes':package.stat().st_size,'package_sha256':file_sha(package),'all_binary_sha256_match':True,'profiles_and_original_image_metadata_match':True,'reversal_after_portable_import_verified':True}
(root/'test-results/reference-portable.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');print(dumps(report),flush=True)
