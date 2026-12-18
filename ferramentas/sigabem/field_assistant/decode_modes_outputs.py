"""Restore binary synthetic fixtures read through Lovable's text-only file API."""
from pathlib import Path
import base64
import hashlib
import json
import shutil

folder = Path(__file__).parent
root = (folder / 'app-20261106/tests/integration-results-modes').resolve()
files = list(root.rglob('*.base64.txt'))
for path in files:
    target = path.with_name(path.name.removesuffix('.base64.txt'))
    assert target.resolve().is_relative_to(root)
    encoded = ''.join(path.read_text(encoding='utf-8').split())
    target.write_bytes(base64.b64decode(encoded, validate=True))
for result in json.loads((root / 'report.json').read_text(encoding='utf-8')):
    data = (root / ('result-' + result['mode'] + '.zip')).read_bytes()
    assert hashlib.sha256(data).hexdigest() == result['hash']
source = folder / 'fixtures-modes-media/synthetic-sequence.mp4'
shutil.copyfile(source, root / 'source/synthetic-sequence.mp4')
print(f'{len(files)} synthetic archives decoded; four ZIP hashes match report')
