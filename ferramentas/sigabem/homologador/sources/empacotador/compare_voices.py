"""Generate a local audition page. Does not change production voice or map."""
import html,json,subprocess,sys,wave,math,array
from pathlib import Path
BASE=Path(__file__).resolve().parent
OUT=BASE/'build/voice-comparison'
VOICES=[('dii','Dii (feminina · candidata)'),('faber','Faber (referência atual)'),('cadu','Cadu'),('jeff','Jeff')]

def adjusted_audio(source,dest):
    # Approximate equal RMS for audition, limited by peak headroom, no compression.
    # Original synthesized files remain untouched. This is not LUFS mastering.
    with wave.open(str(source),'rb') as f:
        params=f.getparams();raw=f.readframes(f.getnframes())
    if params.sampwidth!=2 or params.nchannels!=1:raise ValueError('Esperado PCM16 mono')
    samples=array.array('h',raw)
    if sys.byteorder!='little':samples.byteswap()
    rms=math.sqrt(sum(x*x for x in samples)/max(1,len(samples)))
    peak=max(map(abs,samples),default=0)
    gain=min(32767*10**(-23/20)/max(rms,1),30000/max(peak,1),4)
    result=array.array('h',(round(x*gain) for x in samples))
    if sys.byteorder!='little':result.byteswap()
    with wave.open(str(dest),'wb') as f:f.setparams(params);f.writeframes(result.tobytes())
    return {'gain':round(gain,4),'source_rms':round(rms,2),'seconds':round(params.nframes/params.framerate,3)}

def main():
    OUT.mkdir(parents=True,exist_ok=True);catalog=json.loads((BASE/'voice-comparison-texts.json').read_text(encoding='utf-8'))
    cards=[];metrics=[]
    for voice,label in VOICES:
        target=OUT/voice
        subprocess.run([sys.executable,str(BASE/'generate_audio.py'),'--input',str(BASE/'voice-comparison-texts.json'),
            '--model',str(BASE/f'models/pt_BR-{voice}-medium.onnx'),'--out',str(target),'--length-scale','1.10'],check=True)
        index=json.loads((target/'index.json').read_text(encoding='utf-8'))
        for record in index:
            file=target/(record['id']+'.wav')
            metrics.append({'voice':voice,'sample':record['id'],**adjusted_audio(target/Path(record['path']).name,file)})
        description=('Voz feminina em português brasileiro. Avalie se o timbre soa jovem; idade e sotaque carioca não são documentados. Modelo de TigreGotico Lda, CC BY-NC-ND 4.0 (uso não comercial com atribuição). ' if voice=='dii' else '')+'Português brasileiro · sotaque regional não documentado.'
        cards.append(f'<section aria-labelledby="h-{voice}"><h2 id="h-{voice}">{label}</h2><p>{description}</p>'+''.join(
            f'<h3>{html.escape(item["id"])}</h3><audio controls preload="none" aria-label="Ouvir {label}: {html.escape(item["id"])}" src="{voice}/{item["id"]}.wav"></audio>' for item in catalog['items'])+
            f'<label><input type="radio" name="voice" value="{voice}"> Prefiro {label}</label></section>')
    (OUT/'measurements.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
    texts=''.join('<details><summary>'+html.escape(i['id'])+'</summary><p>'+html.escape(i['text'])+'</p></details>' for i in catalog['items'])
    page='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Comparar vozes locais · SigaBem</title>
<style>body{margin:0;background:#f5f5ef;color:#153d39;font:20px/1.6 system-ui}main{max-width:1180px;margin:auto;padding:28px}h1{line-height:1.2;font-size:36px}h2{font-size:25px}h3{font-size:18px}section{background:white;border:1px solid #bdcdc5;border-radius:16px;padding:22px;min-width:0}.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:20px}audio{width:100%}label{display:block;padding:16px 0}input{width:24px;height:24px;vertical-align:middle}button{font:inherit;padding:12px 22px;background:#075e53;color:white;border:0;border-radius:10px;min-height:48px;cursor:pointer}textarea{display:block;box-sizing:border-box;width:100%;min-height:110px;font:inherit}a{color:#075e53}:focus-visible{outline:3px solid #8b4b00;outline-offset:4px}.note{padding:20px;border-left:5px solid #075e53;background:#e6eee7}details{margin:15px 0}#selection{margin-top:24px}@media(max-width:850px){.grid{grid-template-columns:1fr}main{padding:18px}}</style>
<main><h1>Comparar vozes locais</h1><p>Dii, Faber, Cadu e Jeff · mesmo texto · síntese local com Piper.</p>
<p class="note">Objetivo: encontrar uma voz clara, confortável e próxima do sotaque carioca moderado desejado. As fichas não identificam a região dos locutores: nenhuma candidata é apresentada como carioca confirmada. Exemplos de pronúncia, não orientações para caminhar.</p>
<p>Compare uma amostra por vez. Observe “Gragoatá”, “três blocos”, “antes de sair”, os sons de S/R e a clareza geral. Usamos o mesmo ajuste de duração (1,10); o ritmo natural varia. O volume foi aproximado por RMS com limite de pico, sem alterar a entonação.</p>
<div class="grid">'''+''.join(cards)+'''</div><div id="selection"><p id="chosen" aria-live="polite">Nenhuma preferência registrada.</p><label for="comments">Observações sobre sotaque, clareza ou pronúncia</label><textarea id="comments"></textarea><button id="save">Salvar minha avaliação</button><p>A escolha nesta página serve para avaliação. Ela não troca a voz de produção nem modifica o mapa. Salve o arquivo ou informe sua preferência no chat; Faber continua sendo o padrão.</p></div><h2>Textos usados</h2>'''+texts+'''
<h2>Fontes</h2><p>Dii: modelo de TigreGotico Lda, distribuído por OpenVoiceOS. <a href="https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii">Ficha e licença Dii</a>, consultadas em 3 de novembro de 2026. CC BY-NC-ND 4.0; uso não comercial, com atribuição, sem adaptação do modelo ou da identidade vocal. O modelo pt-BR deriva de uma base pt-PT; avalie a pronúncia brasileira nas amostras. Não alteramos o tom para simular juventude.</p><ul><li><a href="https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/faber/medium/MODEL_CARD">Ficha Faber</a></li><li><a href="https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/cadu/medium/MODEL_CARD">Ficha Cadu</a></li><li><a href="https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/jeff/medium/MODEL_CARD">Ficha Jeff</a></li></ul><p>Fichas consultadas em 2 de novembro de 2026: pt-BR, um locutor, 22.050 Hz; conjunto de dados declarado CC0. Motor Piper GPL-3.0. Licenças das ferramentas e modelos não são substituídas por esta página. Nenhuma chamada a serviço de voz ou IA é feita ao ouvir ou salvar avaliação.</p></main>
<script>
document.querySelectorAll('audio').forEach(a=>a.addEventListener('play',()=>{document.querySelectorAll('audio').forEach(b=>{if(a!==b)b.pause()})}));
document.querySelectorAll('input[name=voice]').forEach(r=>r.addEventListener('change',()=>{document.getElementById('chosen').textContent='Preferência para avaliação: '+r.value+'. A voz de produção permanece inalterada.'}));
document.getElementById('save').addEventListener('click',()=>{const r=document.querySelector('input[name=voice]:checked');if(!r){document.getElementById('chosen').textContent='Selecione uma voz antes de salvar.';document.querySelector('input[name=voice]').focus();return}const blob=new Blob([JSON.stringify({preferred_voice:r.value,comments:document.getElementById('comments').value,purpose:'audition_only'},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='avaliacao-vozes-campus.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});
</script></html>'''
    (OUT/'index.html').write_text(page,encoding='utf-8');print('Página de comparação:',OUT/'index.html')
if __name__=='__main__':main()
