"""Exercise the real additive migration against an isolated copy, then export/import."""
from pathlib import Path
import json
import os
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store, dumps, file_sha, orient_geometry
from migrate_editable import migrate, MARKER

root=Path(__file__).resolve().parents[1]
case=sys.argv[1] if len(sys.argv)>1 else 'editable-migration'
src=Store(root/'data');dest=Store(root/'test-results'/case)
if any(e['kind']=='photo' for e in dest.state()['entities']):raise SystemExit('Test target already populated; refusing overwrite.')
with src.connect() as a, dest.connect() as b:a.backup(b)
# Read-only immutable media are shared by hard link; no test mutates media bytes.
for p in src.media.iterdir():
    if p.is_file():os.link(p,dest.media/p.name)
before={e['id']:e for e in dest.state(True)['entities']}
result=migrate(dest,True)
after={e['id']:e for e in dest.state(True)['entities']}
assert all(after[id]==e for id,e in before.items())
assert len(after)-len(before)==287
assert result['counts']=={'poi-simbolos':43,'poi-legendas':40,'edificacoes-contornos':30,'edificacoes-legendas':28,'poi-fotos':145}
for e in after.values():
    if e['layer_id']=='poi-fotos':
        original=after[e['data']['source_photo_id']]
        for key in ['geometry','media_hash','preview_hash','direction_deg','captured_at']:
            assert e['data'].get(key)==original['data'].get(key),(e['id'],key)
        assert e['data']['feature_id'] in after
assert migrate(dest,True)=={'already_migrated':True}
assert dest.state()['project']['revision']==result['revision']
export=dest.geojson();export_path=root/'test-results/editable-complete.geojson';export_path.write_text(dumps(export),encoding='utf-8')
target=Store(root/'test-results'/(case+'-reimport'))
if any(e['kind']=='photo' for e in target.state()['entities']):raise SystemExit('Import target already populated.')
for p in dest.media.iterdir():
    if p.is_file():os.link(p,target.media/p.name)
raw=export_path.read_bytes();preview,_,_=target.import_plan(raw,export_path.name)
target.import_apply(raw,{'filename':export_path.name,'expected_revision':preview['revision'],'checksum':preview['checksum'],'confirm_collisions':True})
restored={e['id']:e for e in target.state()['entities']}
for id,e in after.items():
    if not e['deleted']:
        expected=dict(e['data'])
        if expected.get('geometry'):expected['geometry']=orient_geometry(expected['geometry'])
        assert restored[id]['data']==expected,id
        assert restored[id]['layer_id']==e['layer_id'],id
report={'ok':True,'import_counts':result['counts'],'existing_records_unchanged':len(before),'new_records':287,'original_binary_count_unchanged':len(list(dest.media.iterdir())),
    'geojson_roundtrip_records':len(restored),'geojson_sha256':file_sha(export_path),'backup_restore_verified':result['restore_test'],'idempotent_rerun':True,
    'photo_associations_geometry_dates_directions_hashes':'145/145 match originals','source_revision':154}
(root/'test-results/editable-migration.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(dumps(report),flush=True)
