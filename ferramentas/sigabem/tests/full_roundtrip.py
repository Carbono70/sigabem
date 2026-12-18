"""Integration test of the real migrated dataset, into an isolated installation."""
from pathlib import Path
import json
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,dumps,file_sha
root=Path(__file__).resolve().parents[1]
source=Store(root/'data');destination=Store(root/'test-results'/'clean-installation')
if any(e['kind']=='photo' for e in destination.state()['entities']):raise SystemExit('Existing test target; choose a fresh directory.')
started=time.monotonic();print('Exporting complete project with original images...',flush=True)
package=source.portable_file(True)
print(dumps({'package':str(package),'bytes':package.stat().st_size,'checksum':file_sha(package)}),flush=True)
plan,_,_=destination.import_plan(package,package.name)
print(dumps({'preview_records':plan['count'],'changes':plan['change_count'],'collisions':plan['collisions']}),flush=True)
destination.import_apply(package,{'filename':package.name,'expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
a={e['id']:e for e in source.state()['entities']};b={e['id']:e for e in destination.state()['entities']}
assert set(a)==set(b)
for id in a:
    assert a[id]['data']==b[id]['data'],id
    assert a[id]['layer_id']==b[id]['layer_id'],id
with source.connect() as db:medias=[dict(r) for r in db.execute('SELECT * FROM media')]
for m in medias:
    assert file_sha(destination.media/m['hash'])==m['hash']
backup=destination.backup('roundtrip complete');destination.restore_test(backup)
report={'ok':True,'records':len(a),'photos':sum(e['kind']=='photo' for e in a.values()),'media_files':len(medias),'package':str(package),'package_bytes':package.stat().st_size,'package_sha256':file_sha(package),'comparison':'All IDs, data, geometry, metadata, layer links and styles match exactly. Every binary SHA-256 matches.','seconds':round(time.monotonic()-started,2)}
(root/'test-results'/'full-roundtrip.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(dumps(report),flush=True)
