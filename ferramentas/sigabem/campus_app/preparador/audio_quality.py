"""Offline ASR triage. Read-only inputs; no TTS, rewriting or listening approval."""
import argparse,base64,hashlib,html,importlib.metadata,json,math,os,re,time,unicodedata
from pathlib import Path

VERSION='audio-quality-triage-v2'
ASR_VERSION='audio-quality-triage-v1'  # Recognition is unchanged; keep its verified cache.
ROOT=Path(__file__).resolve().parents[4]
DEFAULT_MODEL=ROOT/'runtime/models/audioqa/faster-whisper-small'
OPTIONS={'language':'pt','beam_size':5,'temperature':0,'condition_on_previous_text':False,
         'vad_filter':False,'word_timestamps':True,'initial_prompt':None,'hotwords':None}

def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(canonical(value));tmp.replace(path)
def tokens(text):
    # Lexical comparison only. No numeric conversion, spelling repair or aliases.
    return re.findall(r'\d+(?:[.,]\d+)*|[^\W\d_]+',unicodedata.normalize('NFC',text).casefold())

def compare(expected,transcript):
    a,b=tokens(expected),tokens(transcript)
    if not a:raise ValueError('O texto esperado está vazio.')
    costs=[list(range(len(b)+1))]
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(costs[i-1][j]+1,row[j-1]+1,costs[i-1][j-1]+(x!=y)))
        costs.append(row)
    i,j=len(a),len(b);edits=[]
    while i or j:
        if i and j and a[i-1]==b[j-1] and costs[i][j]==costs[i-1][j-1]:i-=1;j-=1;continue
        if i and j and costs[i][j]==costs[i-1][j-1]+1:
            edits.append({'type':'substitution','expected':a[i-1],'heard':b[j-1],'expected_index':i-1,'heard_index':j-1});i-=1;j-=1
        elif i and costs[i][j]==costs[i-1][j]+1:
            edits.append({'type':'deletion','expected':a[i-1],'heard':'','expected_index':i-1,'heard_index':j});i-=1
        else:
            edits.append({'type':'insertion','expected':'','heard':b[j-1],'expected_index':i,'heard_index':j-1});j-=1
    edits.reverse()
    return {'expected_tokens':len(a),'observed_tokens':len(b),'word_errors':costs[-1][-1],
            'wer':costs[-1][-1]/len(a),'edits':edits,'text_matches':not edits,
            'status':'text_matches_listening_pending' if not edits else 'review_transcription_difference'}

class Checker:
    def __init__(self,model_dir,cache_dir):
        os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
        self.model_dir=Path(model_dir);self.cache=Path(cache_dir);self.model=None
        lock=json.loads((self.model_dir/'model-lock.json').read_text(encoding='utf-8'))
        for name,expected in lock['files'].items():
            if Path(name).name!=name or sha((self.model_dir/name).read_bytes())!=expected:raise ValueError('Modelo local alterado: '+name)
        import faster_whisper,ctranslate2,av
        versions={'faster-whisper':faster_whisper.__version__,'ctranslate2':ctranslate2.__version__,'av':av.__version__}
        self.config={'model':lock,'packages':versions,'device':'cpu','compute_type':'int8','options':OPTIONS,'checker':ASR_VERSION}
        self.fingerprint=sha(canonical(self.config))

    def transcribe(self,path,window=None):
        path=Path(path)
        if path.stat().st_size>50*1024*1024:raise ValueError('Amostra acima de 50 MB.')
        audio_sha=sha(path.read_bytes());identity=[audio_sha,self.fingerprint]+([window] if window else [])
        key=sha(canonical(identity));file=self.cache/(key+'.json')
        if file.exists():
            record=json.loads(file.read_text(encoding='utf-8'));payload=record['payload']
            if record['payload_sha256']!=sha(canonical(payload)) or payload['audio_sha256']!=audio_sha or payload['engine_fingerprint']!=self.fingerprint or payload.get('window')!=window:raise ValueError('Cache de transcrição divergente.')
            return {**payload,'cache_hit':True}
        from faster_whisper import WhisperModel
        from faster_whisper.audio import decode_audio
        import numpy as np
        samples=decode_audio(str(path),sampling_rate=16000);duration=len(samples)/16000
        if not 0<duration<=180 or not np.isfinite(samples).all():raise ValueError('Use áudio válido de até 180 segundos.')
        if window:
            a,b=window
            if not 0<=a<b<=duration+.001:raise ValueError('Janela de análise inválida.')
            samples=samples[int(a*16000):int(b*16000)];duration=len(samples)/16000
        if self.model is None:self.model=WhisperModel(str(self.model_dir),device='cpu',compute_type='int8',cpu_threads=4,num_workers=1,local_files_only=True)
        start=time.perf_counter();segments,info=self.model.transcribe(samples,**OPTIONS);segments=list(segments)
        transcript=''.join(s.text for s in segments).strip()
        words=[{'text':w.word,'start':w.start,'end':w.end,'probability':w.probability} for s in segments for w in (s.words or [])]
        mapped=[{**w,'token':token} for w in words for token in tokens(w['text'])]
        payload={'audio_sha256':audio_sha,'engine_fingerprint':self.fingerprint,'transcript':transcript,
                 'words':words,'token_times':mapped,'duration_seconds':duration,'transcription_seconds':time.perf_counter()-start,
                 'signal':{'peak':float(np.max(np.abs(samples))),'rms':float(np.sqrt(np.mean(samples**2))),
                           'near_full_scale_fraction':float(np.mean(np.abs(samples)>=.999))},
                 'segments':[{'start':s.start,'end':s.end,'text':s.text,'avg_logprob':s.avg_logprob,'no_speech_prob':s.no_speech_prob} for s in segments]}
        if window:payload['window']=window
        save(file,{'payload':payload,'payload_sha256':sha(canonical(payload))})
        return {**payload,'cache_hit':False}

    def signal(self,path):
        import audio_quality_signal as signal
        audio_sha=sha(Path(path).read_bytes());key=sha(canonical([audio_sha,signal.VERSION]));file=self.cache/('signal-'+key+'.json')
        if file.exists():
            record=json.loads(file.read_text(encoding='utf-8'))
            if record['payload_sha256']!=sha(canonical(record['payload'])) or record['payload'].get('audio_sha256')!=audio_sha or record['payload'].get('version')!=signal.VERSION:raise ValueError('Cache acústico divergente.')
            return record['payload']
        from faster_whisper.audio import decode_audio
        value={**signal.analyze(decode_audio(str(path),sampling_rate=16000)),'audio_sha256':audio_sha}
        save(file,{'payload':value,'payload_sha256':sha(canonical(value))});return value

def evaluate(case,record):
    comparison=compare(case['expected'],record['transcript']);mapped=record['token_times']
    mapping_valid=[x['token'] for x in mapped]==tokens(record['transcript'])
    for edit in comparison['edits']:
        if mapping_valid and mapped:
            word=mapped[min(edit['heard_index'],len(mapped)-1)]
            edit['listen_start']=max(0,word['start']-.6);edit['listen_end']=min(record['duration_seconds'],word['end']+.6)
    targets=[];observed=tokens(record['transcript'])
    for target in case.get('targets',[]):
        expected=tokens(target);hits=[i for i in range(len(observed)-len(expected)+1) if observed[i:i+len(expected)]==expected]
        targets.append({'text':target,'recognized':bool(hits)})
    checks=record.get('checks',{'alerts':[],'repetitions':[]})
    return {'id':case['id'],'label':case.get('label',case['id']),'file':str(Path(case['file']).resolve()),
            'expected':case['expected'],'human_assessment':case.get('human_assessment','not_reviewed'),
            'scope':case.get('scope','real_audio'),'targets':targets,'comparison':comparison,'asr':record,
            'checks':checks,'needs_review':not comparison['text_matches'] or bool(checks['alerts']),
            'control_expects_difference':case.get('control_expects_difference'),
            'listening_approved':False,'automatic_release_approved':False}

def write_html(path,report):
    rows=[]
    for row in report['cases']:
        if row.get('error'):
            rows.append({**row,'audio_uri':None});continue
        raw=Path(row['file']).read_bytes();mime='audio/wav' if raw[:4]==b'RIFF' else 'audio/mpeg'
        rows.append({**row,'audio_uri':'data:'+mime+';base64,'+base64.b64encode(raw).decode()})
    data=json.dumps(rows,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Checagem local de áudio — SigaBem</title>
<style>body{font:17px system-ui;max-width:1050px;margin:24px auto;padding:0 18px;background:#f5f7f9;color:#17232e}article{background:white;padding:20px;margin:20px 0;border:1px solid #bac6ce;border-radius:10px}audio{width:100%}button{padding:10px;margin:5px}pre{white-space:pre-wrap}strong{color:#714100}table{width:100%;border-collapse:collapse}td,th{padding:9px;text-align:left;border-bottom:1px solid #ddd}p{line-height:1.5}</style>
<h1>Checagem local de áudio</h1><p>Transcrição independente em português. Não recebeu o roteiro esperado como dica. Nenhum áudio foi enviado à internet.</p><p><strong>Correspondência textual não aprova pronúncia ou orientação. Divergências também podem ser erros do transcritor, nomes ou números escritos de outra forma. O reconhecedor também pode omitir repetições existentes no áudio.</strong></p><div id="summary"></div><div id="cases"></div>
<script>const rows=__DATA__;const root=document.getElementById('cases');function add(parent,tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;parent.append(e);return e;}
const controls=rows.filter(r=>r.control_expects_difference===true);if(controls.length)add(document.getElementById('summary'),'p','Controles artificiais que produziram alerta: '+controls.filter(r=>!r.error&&r.needs_review).length+' de '+controls.length+'. Resultado apenas deste ensaio, sem estimar acurácia geral.');
const humanLabels={not_reviewed:'Ainda não avaliado',user_reported_bad:'Problema relatado por você',user_preferred:'Amostra preferida por você',user_reported_number_bad:'Problema nos números relatado por você',user_reported_word_bad:'Problema na palavra relatado por você',artificial_control_not_a_real_route:'Controle artificial; não representa um trajeto'};
for(const r of rows){const card=add(root,'article');add(card,'h2',r.label);add(card,'p',humanLabels[r.human_assessment]||'Escuta pendente');if(r.error){add(card,'p','Não analisado: '+r.error);continue;}const a=add(card,'audio');a.controls=true;a.preload='none';a.src=r.audio_uri;add(card,'h3','Roteiro esperado');add(card,'p',r.expected);add(card,'h3','Transcrição independente');add(card,'p',r.asr.transcript);add(card,'strong',r.control_expects_difference===true&&r.comparison.text_matches&&!r.needs_review?'Falha conhecida do controle NÃO detectada pelo transcritor.':r.comparison.text_matches?(r.needs_review?'Alertas no sinal do áudio; confira a gravação.':'Texto corresponde; escuta continua pendente.'):'Divergências para revisar: '+r.comparison.word_errors);add(card,'p','Diferença lexical (WER): '+(100*r.comparison.wer).toFixed(1)+'% · duração '+r.asr.duration_seconds.toFixed(1)+' s · transcrição '+r.asr.transcription_seconds.toFixed(1)+' s'+(r.asr.cache_hit?' · resultado reutilizado do cache':''));add(card,'p',r.targets.map(t=>t.text+': '+(t.recognized?'reconhecido':'não reconhecido')).join(' · '));
let stopAt=null;a.addEventListener('timeupdate',()=>{if(stopAt!==null&&a.currentTime>=stopAt){a.pause();stopAt=null;}});const all=add(card,'button','Ouvir áudio completo');all.onclick=()=>{stopAt=null;a.currentTime=0;a.play();};
for(const alert of r.checks?.alerts||[]){add(card,'strong',alert.message);const b=add(card,'button','Ouvir alerta do áudio');b.onclick=()=>{stopAt=alert.end+.2;a.currentTime=Math.max(0,alert.start-.15);a.play();};}for(const repeat of r.checks?.repetitions||[]){add(card,'p',repeat.expected_repetition?'Repetição prevista no roteiro; não é uma repetição excedente.':'Possível repetição: '+repeat.first_transcript+' / '+repeat.repeat_transcript);}
if(r.comparison.edits.length){const table=add(card,'table'),head=add(table,'tr');for(const label of ['Tipo','Esperado','Transcrito','Escuta'])add(head,'th',label);for(const d of r.comparison.edits){const tr=add(table,'tr');add(tr,'td',({substitution:'Troca',deletion:'Ausência',insertion:'Acréscimo'})[d.type]);add(tr,'td',d.expected||'—');add(tr,'td',d.heard||'—');const td=add(tr,'td');if(d.listen_start!==undefined){const btn=add(td,'button','Ouvir ponto suspeito');btn.onclick=()=>{stopAt=d.listen_end;a.currentTime=d.listen_start;a.play();};}else td.textContent='Ouça o áudio completo';}}}
</script></html>'''
    path.write_text(template.replace('__DATA__',data),encoding='utf-8')

def run(manifest_file,output,model_dir=DEFAULT_MODEL,cache_dir=None,*,make_html=True):
    manifest_file=Path(manifest_file).resolve();output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(manifest_file.read_text(encoding='utf-8'));cases=manifest['cases']
    if not 1<=len(cases)<=(100 if make_html else 5000) or len({x['id'] for x in cases})!=len(cases):raise ValueError('Lote inválido ou IDs repetidos.')
    checker=Checker(model_dir,cache_dir or ROOT/'dados/empacotador/audioqa-cache');results=[];start=time.perf_counter()
    for case in cases:
        file=(manifest_file.parent/Path(case['file'])).resolve();case={**case,'file':str(file)}
        print('Checking',case['id'],flush=True)
        try:
            if case.get('sha256') and sha(file.read_bytes())!=case['sha256']:raise ValueError('Áudio de entrada alterado: '+case['id'])
            import audio_quality_signal
            record=checker.transcribe(file);record['acoustics']=checker.signal(file)
            record['checks']=audio_quality_signal.assess(case['expected'],record,lambda a,b:checker.transcribe(file,[a,b]),tokens)
            results.append(evaluate(case,record))
        except Exception as e:
            results.append({'id':case['id'],'label':case.get('label',case['id']),'file':str(file),'expected':case['expected'],
                            'error':str(e),'needs_review':True,'listening_approved':False,'automatic_release_approved':False})
        save(output/'progress.json',{'completed':len(results),'total':len(cases),'last_id':case['id']})
    report={'contract':VERSION,'engine':checker.config,'engine_fingerprint':checker.fingerprint,'cases':results,
            'summary':{'total':len(results),'text_matches':sum(x.get('comparison',{}).get('text_matches',False) for x in results),
                       'needs_review':sum(x['needs_review'] for x in results),'failed':sum('error' in x for x in results),
                       'signal_alerts':sum(bool(x.get('checks',{}).get('alerts')) for x in results),
                       'cache_hits':sum(x.get('asr',{}).get('cache_hit',False) for x in results),'elapsed_seconds':time.perf_counter()-start},
            'limitations':['Não certifica pronúncia, naturalidade ou segurança física.','Diferenças lexicais incluem grafias de nomes e representações de números.','Tempos por palavra são estimativas.','Nenhuma aprovação ou arquivo original é alterado.']}
    save(output/'report.json',report)
    if make_html:write_html(output/'report.html',report)
    print(json.dumps(report['summary']),flush=True);return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--model',type=Path,default=DEFAULT_MODEL);p.add_argument('--cache',type=Path)
    p.add_argument('--no-html',action='store_true');p.add_argument('--deny-network',action='store_true')
    args=p.parse_args()
    if args.deny_network:
        import socket
        def denied(*a,**k):raise RuntimeError('Checagem local não permite conexões de rede.')
        socket.socket.connect=denied
    run(args.manifest,args.output,args.model,args.cache,make_html=not args.no_html)
if __name__=='__main__':main()
