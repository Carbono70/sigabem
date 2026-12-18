"""Exercise the real packager in a disposable workspace with artificial audio."""
import sys, json, zipfile, hashlib
from pathlib import Path
packager, output = map(Path, sys.argv[1:3])
sys.path.insert(0, str(packager))
from test_preparador import PreparationTests
import core
case = PreparationTests()
case.setUp()
case.p['name'] = 'HOMOLOGADOR — mapa de teste'
case.p['description'] = 'Dados de ensaio. Áudios artificiais. Não valida caminhada nem escuta.'
case.p['review_options'] = {'enabled': True, 'route_ids': [case.r['id']], 'columns': 8, 'rows': 8}
output.mkdir(parents=True, exist_ok=True)
case.complete(output)
result = core.export_package(case.p, output, case.model)
bundle = output / 'exports' / result['filename']
with zipfile.ZipFile(bundle) as z:
    manifest = json.loads(z.read('manifest.json'))
    assert manifest['publication_status'] == 'interface_test'
    assert all(r['status'] == 'draft' and not r['eligible'] for r in manifest['routes'])
    for path, sha in json.loads(z.read('integridade.json')).items():
        assert hashlib.sha256(z.read(path)).hexdigest() == sha, path
try:
    core.export_package(case.p, output, case.model)
except ValueError:
    pass
else:
    raise AssertionError('Exportador permitiu sobrescrever uma versão')
(output / 'bundle.json').write_text(json.dumps({'path': str(bundle), 'manifest': manifest, 'export': result}, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'bundle': str(bundle), 'sha256': result['sha256'], 'routes': len(manifest['routes']), 'audio': 'fixture artificial', 'immutable_version': True}))
