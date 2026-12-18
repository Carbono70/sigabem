"""Explicit download of the local speech model. Never reads or uploads user media."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / 'dados/repositorio-midias/modelos/whisper'
REPO = 'Systran/faster-whisper-small'

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen('https://huggingface.co/api/models/' + REPO + '?blobs=true', timeout=60) as response:
        info = json.load(response)
    revision = info['sha']; files = []
    for item in info['siblings']:
        name = item['rfilename']
        if name not in {'config.json', 'model.bin', 'tokenizer.json', 'vocabulary.txt', 'vocabulary.json', 'preprocessor_config.json', 'README.md'}: continue
        target = DEST / name
        expected = item.get('lfs', {}).get('sha256')
        if not target.exists() or (expected and hashlib.file_digest(target.open('rb'), 'sha256').hexdigest() != expected):
            print('Downloading', name, flush=True)
            temporary = target.with_suffix(target.suffix + '.download')
            with urllib.request.urlopen('https://huggingface.co/' + REPO + '/resolve/' + revision + '/' + name, timeout=120) as response, temporary.open('wb') as output:
                while chunk := response.read(1024*1024): output.write(chunk)
            with temporary.open('rb') as file: actual = hashlib.file_digest(file, 'sha256').hexdigest()
            if expected and expected != actual: raise RuntimeError('Model checksum mismatch: ' + name)
            temporary.replace(target)
        with target.open('rb') as file: checksum = hashlib.file_digest(file, 'sha256').hexdigest()
        files.append({'name': name, 'sha256': checksum, 'bytes': target.stat().st_size})
    (DEST / 'installation.json').write_text(json.dumps({'repo': REPO, 'revision': revision, 'files': files}, indent=2), encoding='utf-8')
    print(json.dumps({'installed': str(DEST), 'revision': revision, 'files': len(files)}), flush=True)

if __name__ == '__main__': main()
