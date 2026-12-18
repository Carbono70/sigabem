"""Local F3 speed and pronunciation audition, independent of production bundles."""
import html, json, re, shutil
import numpy as np
from supertonic import TTS
import audition_free_voices as common

OUT=common.BASE/'build/voice-f3-tuning'
OUT.mkdir(parents=True,exist_ok=True)
common.OUT=OUT
texts=dict(common.TEXTS)
tts=TTS(model='supertonic-2',model_dir=common.MODELS/'supertonic-2',auto_download=False,intra_op_num_threads=4)
style=tts.get_voice_style(voice_name='F3')
variants=[
 ('velocidade-110','10% mais rápida',texts['orientacao'],texts['orientacao'],1.10,'Velocidade'),
 ('velocidade-115','15% mais rápida',texts['orientacao'],texts['orientacao'],1.15,'Velocidade'),
 ('campus-original','Campus: grafia original',texts['nomes'],texts['nomes'],1.10,'Pronúncia · todas a 1,10×'),
 ('campus-circunflexo','Campus: tentativa com “câmpus”',texts['nomes'],re.sub(r'\bcampus\b','câmpus',texts['nomes'],flags=re.I),1.10,'Pronúncia · todas a 1,10×'),
 ('campus-til','Campus: tentativa com “cãmpus”',texts['nomes'],re.sub(r'\bcampus\b','cãmpus',texts['nomes'],flags=re.I),1.10,'Pronúncia · todas a 1,10×'),
]
records=[]
cards=['<h2>Velocidade</h2><section><h3>Original · 1,00×</h3><audio controls src="original.wav" aria-label="F3 na velocidade original"></audio></section>']
shutil.copyfile(common.BASE/'build/voice-audition-free/F3/orientacao.wav',OUT/'original.wav')
group='Velocidade'
for key,label,display,spoken,speed,newgroup in variants:
    np.random.seed(42)
    wav,_=tts.synthesize(spoken,voice_style=style,lang='pt',total_steps=10,speed=speed)
    record=common.save_audio('F3',key,wav,tts.sample_rate)
    record.update(display_text=display,synthesis_text=spoken,speed=speed)
    records.append(record)
    if group!=newgroup:
        cards.append(f'<h2>{newgroup}</h2><p>O texto na tela continua escrito “campus”. Só a entrada do sintetizador muda. Compare se a sílaba forte passou para o início da palavra.</p>')
        group=newgroup
    cards.append(f'<section><h3>{label}</h3><audio controls src="F3/{key}.wav" aria-label="{html.escape(label)}"></audio><details><summary>Texto</summary><p>{html.escape(display)}</p></details></section>')
    print(key,round(record['seconds'],2),flush=True)
page='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SigaBem — ajustes da F3</title><style>*{box-sizing:border-box}body{margin:0;font:18px/1.6 system-ui;background:#f4f7fb;color:#18334b}header{background:#dbeffa;padding:28px}main{max-width:800px;margin:auto;padding:24px}section{background:white;border:1px solid #c8dce8;border-left:6px solid #549eac;border-radius:14px;padding:20px;margin:18px 0}audio{width:100%}h3{margin-top:0}a{color:#07587e}summary{padding:10px;cursor:pointer}:focus-visible{outline:3px solid #a45b00;outline-offset:3px}</style><header><h1>Ajustes da voz F3</h1><p>Voz sintética gerada por inteligência artificial · teste local</p></header><main><p>Compare primeiro a velocidade. Depois, compare as três versões de “campus”, todas na mesma velocidade. As correções de pronúncia são candidatas para avaliação auditiva, ainda não aprovadas.</p>'''+''.join(cards)+'''<p>A velocidade foi ajustada no sintetizador, sem alterar a frequência de reprodução do WAV. As grafias alternativas são apenas instruções internas de pronúncia; não substituem o texto exibido ou lido pelo leitor de tela.</p><p>Geração local, sem API paga. O aplicativo e os bundles não foram alterados. Modelo Supertonic 2, licença OpenRAIL-M.</p><p><a href="../voice-audition-free/index.html">Comparar todas as vozes</a> · <a href="generation.json">Registro da geração</a> · <a href="../voice-audition-free/Supertonic-LICENSE.txt">Licença</a></p></main><script>document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO')document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()})},true)</script></html>'''
(OUT/'index.html').write_text(page,encoding='utf-8')
(OUT/'generation.json').write_text(json.dumps({'voice':'F3','engine':'supertonic-2','steps':10,'seed':42,'records':records},ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'pronunciation-candidates.json').write_text(json.dumps({'status':'audition_only','locale':'pt','voice':'F3','entries':[{'written':'campus','candidates':['câmpus','cãmpus'],'approved':None}],'policy':'Whole words only, case insensitive; apply only to synthesis text, preserve display text.'},ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT/'index.html')
