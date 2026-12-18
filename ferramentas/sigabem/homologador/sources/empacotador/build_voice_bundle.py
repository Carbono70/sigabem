"""Build the Dii test bundle locally from a frozen ZIP. No cloud calls or graph compilation."""
import argparse
import hashlib
import json
import subprocess
import sys
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from map_info import describe

BASE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=BASE/'build/interface-test-ab/SigaBem-Gragoata-0.5.2237-1.zip')
    p.add_argument('--version', default='0.6.2237-1')
    args = p.parse_args()
    out = BASE/'build/interface-test-ab'
    target = out/f'SigaBem-Gragoata-Dii-{args.version}.zip'
    if target.exists():
        raise ValueError('Bundle já existe. Não sobrescrever uma versão distribuída; escolha nova versão.')
    source = json.loads((BASE/'models/dii-source.json').read_text(encoding='utf-8'))
    for item in source['files']:
        if hashlib.sha256((BASE/'models'/item['file']).read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('Integridade do modelo/licença divergente: ' + item['file'])
    with zipfile.ZipFile(args.source) as z:
        m = json.loads(z.read('manifest.json'))
    if m['package_id'] != 'gragoata-interface-test-ab' or m['package_version'] == args.version:
        raise ValueError('Exige bundle piloto A-B e nova versão')
    work = out/'dii'
    work.mkdir(parents=True, exist_ok=True)
    catalog = work/'texts.json'
    catalog.write_text(json.dumps({'locale':'pt-BR', 'items':[{'id':a['id'],'text':a['text']} for a in m['audio']]},ensure_ascii=False,indent=2),encoding='utf-8')
    subprocess.run([sys.executable,str(BASE/'generate_audio.py'),'--input',str(catalog),'--model',str(BASE/'models/pt_BR-dii-medium.onnx'),'--out',str(work/'audio'),'--length-scale','1.10'],check=True)
    m['audio'] = json.loads((work/'audio/index.json').read_text(encoding='utf-8'))
    m['schema_version'] = 2
    m['package_version'] = args.version
    m['generated_at'] = datetime.now(timezone.utc).isoformat()
    m['map_info']['created_at'] = m['generated_at']
    m['compatibility'] = {'app_id':'sigabem','min_app_version':'0.6.0','required_features':['map-info-v1','recorded-audio-v1','voice-info-v1']}
    m['voice_info'] = {
        'id':'dii','name':'Dii','locale':'pt-BR','engine':'piper-tts-1.3.0',
        'model_revision':source['revision'],'model_sha256':source['files'][0]['sha256'],'config_sha256':source['files'][1]['sha256'],
        'license':'CC-BY-NC-ND-4.0','attribution':'TigreGotico Lda; distribuição OpenVoiceOS',
        'source_url':'https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii',
        'use_restriction':'Uso não comercial; voz utilizada nesta fase de testes.'}
    old = json.loads(zipfile.ZipFile(args.source).read('manifest.json'))
    for key in ['routes','sections','instructions','segments','pois']:
        assert m[key] == old[key], key
    assert {a['id']:a['text'] for a in old['audio']} == {a['id']:a['text'] for a in m['audio']}
    payload = json.dumps(m,ensure_ascii=False,indent=2)
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',payload)
        z.writestr('MAPA.txt',describe(m))
        z.writestr('VOZ-LICENCA.txt',(BASE/'models/dii-MODEL_CARD.md').read_text(encoding='utf-8')+'\n\nFonte: '+m['voice_info']['source_url']+'\nRevisão: '+source['revision']+'\nÁudios gerados localmente pelo Piper, sem modificar o modelo ou a identidade vocal.\n')
        written = set()
        for a in m['audio']:
            file = work/a['path']
            assert hashlib.sha256(file.read_bytes()).hexdigest() == a['sha256']
            assert a['model_sha256'] == m['voice_info']['model_sha256']
            with wave.open(str(file),'rb') as wav:
                assert wav.getnframes() > 0
            if a['path'] not in written:
                z.write(file,a['path']);written.add(a['path'])
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
    evidence = {'file':str(target),'version':args.version,'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'voice':'Dii','audio_count':len(m['audio']),'duration_seconds':sum(a['duration_seconds'] for a in m['audio'])}
    (work/'release.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(evidence,ensure_ascii=False))


if __name__ == '__main__':
    main()
