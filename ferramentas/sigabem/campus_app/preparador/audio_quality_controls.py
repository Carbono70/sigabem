"""Clearly labelled fault-injection controls, derived from a real short recording."""
import argparse,io,json,wave
from pathlib import Path
from audio_quality import save,sha

def build(first_report,manifest_file):
    report=json.loads(Path(first_report).read_text(encoding='utf-8'));manifest_file=Path(manifest_file)
    manifest=json.loads(manifest_file.read_text(encoding='utf-8'));original=next(x for x in report['cases'] if x['id']=='08-esquerda')
    with wave.open(original['file'],'rb') as source:
        params=source.getparams();frames=source.readframes(source.getnframes())
    word=next(w for w in original['asr']['words'] if 'esquerda' in w['text'].casefold())
    cut=int(max(0,word['start']-.04)*params.framerate)*params.nchannels*params.sampwidth
    silence=b'\0'*(int(.4*params.framerate)*params.nchannels*params.sampwidth)
    def add(id,data,label,text=None,scope='artificial_audio_fault_control'):
        file=manifest_file.parent/(id+'.wav')
        with wave.open(str(file),'wb') as target:target.setparams(params);target.writeframes(data)
        return {'id':id,'file':file.name,'sha256':sha(file.read_bytes()),'expected':text or original['expected'],
                'label':label,'human_assessment':'artificial_control_not_a_real_route','scope':scope,'targets':['esquerda']}
    controls=[add('09-palavra-removida',frames[:cut],'Controle artificial — palavra esquerda removida'),
              add('10-frase-duplicada',frames+silence+frames,'Controle artificial — comando duplicado'),
              add('11-silencio',silence*3,'Controle artificial — áudio silencioso'),
              {'id':'12-texto-discordante','file':next(x['file'] for x in manifest['cases'] if x['id']=='08-esquerda'),
               'expected':'Vire à direita.','label':'Controle artificial — roteiro diz direita, áudio diz esquerda',
               'human_assessment':'artificial_control_not_a_real_route','scope':'intentionally_mismatched_reference_not_a_real_tts_failure',
               'targets':['direita']}]
    for c in controls:c['control_expects_difference']=True
    manifest['cases']=[c for c in manifest['cases'] if c['id'] not in {x['id'] for x in controls}]+controls
    manifest['controls_note']='Alterações somente em cópias de laboratório. Nenhuma mudança no roteiro, voz ou pacote.'
    save(manifest_file,manifest)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('manifest',type=Path)
    a=p.parse_args();build(a.report,a.manifest)
