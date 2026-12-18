"""Explicit one-time download. The checker itself never downloads or uploads."""
import hashlib,json,os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
DEST=ROOT/'runtime/models/audioqa/faster-whisper-small'

def main():
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['HF_HUB_DISABLE_XET']='1'
    from huggingface_hub import model_info,snapshot_download
    repo='Systran/faster-whisper-small'
    info=model_info(repo,token=False)
    print('Downloading public model',repo,'revision',info.sha,flush=True)
    snapshot_download(repo,revision=info.sha,local_dir=DEST,token=False,
                      allow_patterns=['config.json','model.bin','tokenizer.json','vocabulary.txt','README.md'])
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DEST.iterdir() if p.is_file() and p.name!='model-lock.json'}
    assert {'config.json','model.bin','tokenizer.json','vocabulary.txt'}<=set(files)
    (DEST/'model-lock.json').write_text(json.dumps({'repo':repo,'revision':info.sha,'files':files},indent=2),encoding='utf-8')
    print('Model ready:',DEST,flush=True)

if __name__=='__main__':main()
