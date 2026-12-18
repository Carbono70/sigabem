"""One-time model download. No videos or user data leave the computer."""
import hashlib,json,urllib.request
from pathlib import Path

REVISION='3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268'
ROOT=Path(__file__).resolve().parents[2]/'data/video-tatil/models/clip-vit-base-patch32'
FILES=['config.json','merges.txt','preprocessor_config.json','pytorch_model.bin','special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.json','README.md']

def main():
    ROOT.mkdir(parents=True,exist_ok=True);manifest=[]
    for name in FILES:
        path=ROOT/name
        if not path.exists():
            req=urllib.request.Request(f'https://huggingface.co/openai/clip-vit-base-patch32/resolve/{REVISION}/{name}',headers={'User-Agent':'VistoriaTatil-ModelInstaller/1'})
            with urllib.request.urlopen(req,timeout=120) as source,path.with_suffix(path.suffix+'.part').open('wb') as out:
                size=0
                while True:
                    chunk=source.read(4*1024**2)
                    if not chunk:break
                    out.write(chunk);size+=len(chunk)
                    if size%(64*1024**2)==0:print(f'{name}: {size//1048576} MB',flush=True)
            path.with_suffix(path.suffix+'.part').replace(path)
        h=hashlib.sha256()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(4*1024**2),b''):h.update(chunk)
        manifest.append(dict(file=name,bytes=path.stat().st_size,sha256=h.hexdigest()));print(name,flush=True)
    (ROOT/'installation.json').write_text(json.dumps(dict(repository='openai/clip-vit-base-patch32',revision=REVISION,files=manifest),indent=2),encoding='utf-8')

if __name__=='__main__':main()
