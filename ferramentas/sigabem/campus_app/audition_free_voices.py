"""Offline audition only; never changes application or distribution bundles."""
import hashlib, html, json, shutil, tempfile
from pathlib import Path
import numpy as np
import soundfile as sf

BASE = Path(__file__).resolve().parent
OUT = BASE / 'build/voice-audition-free'
MODELS = BASE / 'models/audition'
TEXTS = [
    ('orientacao', 'Entrada do Bloco A. Siga em frente. Ao encontrar a bifurcação em T, escolha o caminho à esquerda. Me avise quando chegar lá.'),
    ('nomes', 'Campus do Gragoatá. Niterói. Rio de Janeiro. Universidade Federal Fluminense. Entrada do Bloco A. Entrada do Bloco B. Os três blocos ficam no campus.'),
    ('encontros', 'Ao encontrar a bifurcação em Y, siga à direita. No cruzamento, siga em frente. Deseja ouvir as instruções segmento a segmento? Deseja encerrar o trajeto? Siga Bem.'),
]
SOURCES = [
 ('Kokoro: modelo e licença Apache 2.0', 'https://huggingface.co/hexgrad/Kokoro-82M'),
 ('Dora: catálogo oficial de vozes', 'https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md'),
 ('Kokoro ONNX: execução local e licença MIT', 'https://github.com/thewh1teagle/kokoro-onnx'),
 ('Supertonic 2: modelo e idiomas', 'https://huggingface.co/Supertone/supertonic-2'),
 ('Supertonic 2: licença OpenRAIL-M completa', 'https://huggingface.co/Supertone/supertonic-2/blob/main/LICENSE'),
 ('Supertonic: código, vozes e aviso de arquivamento', 'https://github.com/supertone-oss-archive/supertonic-py'),
]

def save_audio(voice, sample, samples, rate):
    samples = np.asarray(samples).flatten()
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError('Invalid generated audio')
    rms = np.sqrt(np.mean(samples ** 2)); peak = np.max(np.abs(samples))
    if rms < 0.00001: raise ValueError('Silent audio')
    # Same approximate RMS, capped peak; no pitch changes. Keep raw originals.
    gain = min(10 ** (-23 / 20) / rms, 0.92 / peak, 4)
    folder = OUT / voice; folder.mkdir(exist_ok=True)
    sf.write(folder / (sample + '-original.wav'), samples, rate, subtype='PCM_16')
    path = folder / (sample + '.wav')
    sf.write(path, samples * gain, rate, subtype='PCM_16')
    return {'voice': voice, 'sample': sample, 'seconds': len(samples)/rate,
            'sample_rate': rate, 'gain': float(gain), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for asset in json.loads((MODELS/'kokoro/release-assets.json').read_text()):
        file=MODELS/'kokoro'/asset['name']
        if file.stat().st_size != asset['size'] or 'sha256:'+hashlib.sha256(file.read_bytes()).hexdigest()!=asset['digest']:
            raise ValueError('Kokoro download integrity check failed: '+asset['name'])
    records=[]
    from kokoro_onnx import Kokoro
    from kokoro_onnx.config import EspeakConfig
    import espeakng_loader
    # eSpeak data paths on Windows must be ASCII.
    data=Path(tempfile.gettempdir())/'sigabem-audition-espeak'
    shutil.copytree(espeakng_loader.get_data_path(), data, dirs_exist_ok=True)
    kokoro=Kokoro(str(MODELS/'kokoro/kokoro-v1.0.onnx'),str(MODELS/'kokoro/voices-v1.0.bin'),espeak_config=EspeakConfig(data_path=str(data),lib_path=espeakng_loader.get_library_path()))
    for key,text in TEXTS:
        wav,rate=kokoro.create(text,voice='pf_dora',speed=1.0,lang='pt-br')
        records.append(save_audio('dora',key,wav,rate))
        print('dora',key,'ready',flush=True)
    from supertonic import TTS
    tts = TTS(model='supertonic-2', model_dir=MODELS/'supertonic-2', auto_download=False, intra_op_num_threads=4)
    for voice in ['F1','F2','F3','F4','F5']:
        style=tts.get_voice_style(voice_name=voice)
        for key,text in TEXTS:
            np.random.seed(42)
            wav,_=tts.synthesize(text, voice_style=style, lang='pt', total_steps=10, speed=1.0)
            records.append(save_audio(voice,key,wav,tts.sample_rate))
            print(voice,key,'ready',flush=True)
    del tts
    (OUT/'generation.json').write_text(json.dumps({'date':'2026-11-04','texts':TEXTS,'records':records,'supertonic_revision':'75e6727618a02f323c720cba9478152d4bc16ca4','parameters':{'supertonic_steps':10,'speed':1.0,'seed':42},'models':{str(p.relative_to(MODELS)):hashlib.sha256(p.read_bytes()).hexdigest() for p in MODELS.rglob('*') if p.is_file() and 'chunks' not in str(p) and p.suffix not in ['.part','.curl']}},ensure_ascii=False,indent=2),encoding='utf-8')
    cards=[]
    for voice,label in [('dora','Dora · Kokoro'),*[(f'F{i}',f'F{i} · Supertonic 2') for i in range(1,6)]]:
        desc=('Português brasileiro. Modelo Apache 2.0.' if voice=='dora' else 'Português (pt); variante regional não documentada. Modelo OpenRAIL-M, com restrições de uso. Projeto arquivado.')
        players=''.join(f'<h3>{html.escape(key.title())}</h3><audio controls preload="metadata" aria-label="{label}: {key}" src="{voice}/{key}.wav"></audio>' for key,_ in TEXTS)
        cards.append(f'<section><h2>{label}</h2><p>{desc}</p>{players}</section>')
    links=''.join(f'<li><a href="{url}">{name}</a></li>' for name,url in SOURCES)
    page='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SigaBem — vozes para testar</title><style>body{margin:0;background:#f4f7fb;color:#18334b;font:18px/1.6 system-ui}header{background:#dbeffa;padding:32px max(24px,calc((100vw - 1100px)/2))}main{max-width:1100px;margin:auto;padding:24px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:22px}section{background:white;border:1px solid #cedee9;border-top:6px solid #549eac;border-radius:16px;padding:24px}h1{margin:0}h2{margin-top:0}h3{font-size:1rem;margin-bottom:6px}audio{width:100%}a{color:#07587e}:focus-visible{outline:4px solid #a45b00;outline-offset:4px}summary{cursor:pointer;padding:12px}footer{margin:30px 0}</style><header><h1>Vozes para o SigaBem</h1><p>Seis candidatas · vozes sintéticas geradas por inteligência artificial</p></header><main><p>Ouça o mesmo texto em cada voz. Avalie clareza, naturalidade, timbre jovem e pronúncia de Gragoatá e Niterói. Nenhuma destas fontes confirma idade ou sotaque carioca. Estes exemplos não são instruções de um trajeto validado.</p><details><summary>Textos utilizados</summary>'''
    page+=''.join(f'<p><strong>{key.title()}:</strong> {html.escape(text)}</p>' for key,text in TEXTS)
    page+='</details><div class="grid">'+''.join(cards)+'</div><footer><h2>Fontes e licenças</h2><p>Dora é a primeira candidata pela identificação explícita como português brasileiro e licença permissiva. Supertonic permite uso gratuito, inclusive comercial, sujeito às condições OpenRAIL-M. As restrições também alcançam os usos dos resultados. Código do sintetizador e modelo têm licenças distintas.</p><p>Gerado em 04/11/2026, em CPU, sem API paga. Volume aproximado nivelado por RMS, sem mudar o tom; originais preservados. O aplicativo e seus bundles não foram alterados.</p><ul>'+links+'</ul><p><a href="generation.json">Registro técnico da geração</a> · <a href="Supertonic-LICENSE.txt">Licença Supertonic</a></p></footer></main><script>document.addEventListener("play",e=>{if(e.target.tagName==="AUDIO")document.querySelectorAll("audio").forEach(a=>{if(a!==e.target)a.pause()})},true)</script></html>'
    (OUT/'index.html').write_text(page,encoding='utf-8')
    shutil.copyfile(MODELS/'supertonic-2/LICENSE',OUT/'Supertonic-LICENSE.txt')
    shutil.copyfile(MODELS/'kokoro/Apache-2.0.txt',OUT/'Kokoro-Apache-2.0.txt')
    (OUT/'FONTES.txt').write_text('Pesquisa: 04/11/2026\n\n'+'\n\n'.join(name+'\n'+url for name,url in SOURCES),encoding='utf-8')
    print(OUT/'index.html')

if __name__=='__main__': main()
