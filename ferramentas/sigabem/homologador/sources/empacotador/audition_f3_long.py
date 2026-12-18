"""Generate a matched long-form F3 audition and add it to the tuning page."""
import html
import json
import re
import numpy as np
from supertonic import TTS
import audition_free_voices as common

OUT = common.BASE / 'build/voice-f3-tuning'
common.OUT = OUT
TEXT = (
    'Bem-vindo ao SigaBem. Antes de começar, escolha o ponto de origem e o seu destino. '
    'Quando houver mais de uma rota disponível, você poderá conhecer as opções, ouvir a descrição de cada caminho e escolher a que preferir. '
    'A recomendação inicial considera o comprimento do trajeto. Você também pode consultar a descrição geral antes de iniciar. '
    'Durante o percurso, as instruções serão apresentadas por trechos. Ouça com calma e, quando chegar ao ponto indicado, me avise para começar o próximo trecho. '
    'Se precisar, você pode ouvir novamente ou consultar uma instrução anterior. Voltar à tela anterior não significa que você retornou fisicamente àquele ponto. '
    'Você prefere orientações mais detalhadas? Também pode escolher ouvir uma instrução por segmento. '
    'A qualquer momento, é possível pausar e rever o trajeto completo. Ao chegar ao destino, você poderá encerrar a orientação. '
    'Obrigado por experimentar o aplicativo. Siga Bem.'
)
tts = TTS(model='supertonic-2', model_dir=common.MODELS/'supertonic-2', auto_download=False, intra_op_num_threads=4)
style = tts.get_voice_style(voice_name='F3')
records = []
cards = []
for speed, key in [(1.10, 'longa-110'), (1.15, 'longa-115')]:
    np.random.seed(42)
    wav, _ = tts.synthesize(TEXT, voice_style=style, lang='pt', total_steps=10, speed=speed)
    record = common.save_audio('F3', key, wav, tts.sample_rate)
    record.update(speed=speed, display_text=TEXT, synthesis_text=TEXT)
    records.append(record)
    label = f'{speed:.2f}'.replace('.', ',') + '×'
    cards.append(f'<section><h3>Fala longa · {label}</h3><p>{record["seconds"]:.0f} segundos</p><audio controls preload="metadata" src="F3/{key}.wav" aria-label="F3 fala longa a {label}"></audio></section>')
    print(key, round(record['seconds'], 2), flush=True)
block = '<!-- LONG-F3-START --><div id="fala-longa"><h2>Fala longa: 1,10× ou 1,15×?</h2><p>O mesmo texto e a mesma voz nas duas versões. Mantenha a velocidade do player em 1× para comparar os ajustes feitos na geração. Este é um exemplo de narração, não uma instrução de deslocamento.</p>' + ''.join(cards) + '<details><summary>Ler o texto completo</summary><p>' + html.escape(TEXT) + '</p></details></div><!-- LONG-F3-END -->'
path = OUT/'index.html'
page = path.read_text(encoding='utf-8')
page = re.sub(r'<!-- LONG-F3-START -->.*?<!-- LONG-F3-END -->', '', page, flags=re.S)
page = page.replace('<main>', '<main>' + block, 1)
path.write_text(page, encoding='utf-8')
(OUT/'long-generation.json').write_text(json.dumps({'voice':'F3','model':'supertonic-2','steps':10,'seed':42,'records':records}, ensure_ascii=False, indent=2), encoding='utf-8')
