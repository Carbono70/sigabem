"""Ana's offline studio. No alternate voice, downloading or paid service."""
import json, threading
from pathlib import Path
from core import CAMPUS, digest, encoded, require, save_json

MODEL=CAMPUS/'models/audition/supertonic-2'
_info=None
_tts=None
_lock=threading.Lock()

def model_info():
    global _info
    if _info is not None: return _info
    policy=json.loads((CAMPUS/'voice-selection.json').read_text(encoding='utf-8'))
    paths=[MODEL/'config.json',MODEL/'LICENSE',MODEL/'voice_styles/F3.json',*sorted((MODEL/'onnx').glob('*.onnx')),*sorted((MODEL/'onnx').glob('*.json'))]
    require(len(list((MODEL/'onnx').glob('*.onnx')))==4,'Modelo Supertonic incompleto.')
    inventory={str(p.relative_to(MODEL)).replace('\\','/'):digest(p.read_bytes()) for p in paths}
    models={k:v for k,v in inventory.items() if k.endswith('.onnx')}
    config={k:v for k,v in inventory.items() if k.endswith('.json')}
    # Explicit aggregate semantics retained alongside the complete per-file inventory.
    info={'id':'ana','name':'Ana','locale':'pt-BR','engine':'supertonic-2','model':'supertonic-2','provider_voice_id':'F3',
          'model_revision':policy['model_revision'],'model_sha256':digest(encoded(models)), 'config_sha256':digest(encoded(config)),
          'hash_method':'sha256-of-canonical-json-sorted-file-to-sha256-map; UTF-8; compact separators',
          'license':'OpenRAIL-M','attribution':'Supertone; Ana é o nome de apresentação da voz F3, não autoria do modelo.',
          'source_url':policy['source_url'],'use_restriction':'Sujeito à licença OpenRAIL-M e suas restrições de uso; ver VOZ-LICENCA.txt.', 'generation':'local'}
    _info={'voice_info':info,'inventory':inventory,'fingerprint':digest(encoded(inventory)),
           'license':info['attribution']+'\n'+info['source_url']+'\nRevisão: '+info['model_revision']+'\nVoz sintética gerada localmente.\n\n'+(MODEL/'LICENSE').read_text(encoding='utf-8')}
    return _info

def generate(spec, directory, force=False):
    global _tts
    key=digest(encoded(spec)); file=directory/(key+'.wav'); record=directory/(key+'.json')
    directory.mkdir(parents=True,exist_ok=True)
    with _lock:
        if not force and file.is_file() and record.is_file():
            saved=json.loads(record.read_text(encoding='utf-8'))
            if saved['sha256']==digest(file.read_bytes()) and saved['spec']==spec: return saved
        import numpy as np
        import soundfile as sf
        from supertonic import TTS
        require(spec['voice']=='ana' and spec['provider_voice_id']=='F3','Voz não autorizada.')
        if _tts is None: _tts=TTS(model='supertonic-2',model_dir=MODEL,auto_download=False,intra_op_num_threads=4)
        np.random.seed(spec['seed'])
        samples,_=_tts.synthesize(spec['synthesis_text'],voice_style=_tts.get_voice_style(voice_name='F3'),lang='pt',total_steps=10,speed=spec['speed'])
        samples=np.asarray(samples).flatten()
        require(samples.size and np.isfinite(samples).all() and np.max(np.abs(samples))>.00001,'Síntese vazia ou silenciosa.')
        peak=float(np.max(np.abs(samples)))
        if peak>.98: samples=samples*(.98/peak)
        tmp=directory/(key+'.tmp.wav'); sf.write(tmp,samples,_tts.sample_rate,subtype='PCM_16'); tmp.replace(file)
        result={'key':key,'sha256':digest(file.read_bytes()),'duration_seconds':len(samples)/_tts.sample_rate,'spec':spec,'reviewed':False}
        save_json(record,result); return result
