"""Local, incremental Piper synthesis; no cloud API. Model installed separately."""
import argparse, hashlib, json, os, wave, shutil, tempfile
from pathlib import Path

BASE=Path(__file__).resolve().parent
def digest(value):return hashlib.sha256(value).hexdigest()
def key_for(text,model_hash,config_hash,length_scale):
    return digest(json.dumps({'text':text,'model':model_hash,'config':config_hash,'length_scale':length_scale,
                             'engine':'piper-tts-1.3.0'},ensure_ascii=False,sort_keys=True).encode())
def cached_valid(path):
    side=path.with_suffix('.sha256')
    if not path.exists() or not side.exists():return False
    if digest(path.read_bytes())!=side.read_text().strip():return False
    try:
        with wave.open(str(path),'rb') as wav:return wav.getnframes()>0
    except (wave.Error,EOFError):return False

def main():
    from piper import PiperVoice, SynthesisConfig
    from piper.phonemize_espeak import ESPEAK_DATA_DIR
    parser=argparse.ArgumentParser();parser.add_argument('--input',type=Path,default=BASE/'audio-texts.json')
    parser.add_argument('--model',type=Path,default=BASE/'models/pt_BR-faber-medium.onnx')
    parser.add_argument('--out',type=Path,default=BASE/'build/audio');parser.add_argument('--length-scale',type=float,default=1.10)
    args=parser.parse_args();catalog=json.loads(args.input.read_text(encoding='utf-8'));items=catalog['items']
    ids=[i['id'] for i in items]
    if len(set(ids))!=len(ids) or any(not i.get('text','').strip() for i in items):raise ValueError('IDs duplicados ou texto vazio')
    if not 0.5<=args.length_scale<=2:raise ValueError('length-scale fora do intervalo de teste 0.5–2')
    config=Path(str(args.model)+'.json');mh=digest(args.model.read_bytes());ch=digest(config.read_bytes())
    espeak_dir=ESPEAK_DATA_DIR
    espeak_temp=None
    # eSpeak bundled with Piper 1.3.0 on Windows fails on accented directory names.
    # Copy only its dictionary into the OS temporary directory; no user data leaves the PC.
    if os.name=='nt' and not str(espeak_dir).isascii():
        espeak_temp=tempfile.TemporaryDirectory(prefix='campus-espeak-')
        espeak_dir=Path(espeak_temp.name)/'espeak-ng-data'
        shutil.copytree(ESPEAK_DATA_DIR,espeak_dir)
    voice=PiperVoice.load(str(args.model),use_cuda=False,espeak_data_dir=str(espeak_dir))
    args.out.mkdir(parents=True,exist_ok=True);index=[];generated=0
    for item in items:
        key=key_for(item['text'],mh,ch,args.length_scale);target=args.out/(key+'.wav')
        if not cached_valid(target):
            temp=target.with_suffix('.tmp')
            try:
                with wave.open(str(temp),'wb') as wav:
                    voice.synthesize_wav(item['text'],wav,syn_config=SynthesisConfig(length_scale=args.length_scale))
                os.replace(temp,target)
                target.with_suffix('.sha256').write_text(digest(target.read_bytes()),encoding='ascii')
            finally:
                if temp.exists():temp.unlink()
            generated+=1
        with wave.open(str(target),'rb') as wav:seconds=wav.getnframes()/wav.getframerate()
        index.append({'id':item['id'],'path':'audio/'+target.name,'text':item['text'],'text_hash':digest(item['text'].encode()),
            'sha256':digest(target.read_bytes()),'duration_seconds':round(seconds,3),'mime_type':'audio/wav',
            'voice':args.model.stem,'engine':'piper-tts-1.3.0','model_sha256':mh,'config_sha256':ch,
            'length_scale':args.length_scale,'locale':'pt-BR','editorial_status':'sample_unreviewed'})
    temp=args.out/'index.tmp';temp.write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,args.out/'index.json')
    print(json.dumps({'files':len(index),'generated':generated,'reused':len(index)-generated,'duration_seconds':sum(i['duration_seconds'] for i in index)},ensure_ascii=False))
    if espeak_temp:espeak_temp.cleanup()
if __name__=='__main__':main()
