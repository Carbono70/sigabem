"""Build a reproducible QA corpus from existing recordings; never synthesize or edit a project."""
import argparse,json,shutil
from pathlib import Path
import core,project_model,audio_reuse
from audio_quality import ROOT,sha,save

def build(project_file,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);cases=[];baseline=ROOT/'dados/empacotador/qa/audio-quality-20261115'
    old=json.loads((baseline/'comparison.json').read_text(encoding='utf-8'))
    def add(id,file,text,label,assessment='not_reviewed',scope='real_audio',targets=()):
        target=out/(id+Path(file).suffix);shutil.copyfile(file,target)
        cases.append({'id':id,'file':target.name,'sha256':sha(target.read_bytes()),'expected':text,'label':label,
                      'human_assessment':assessment,'scope':scope,'targets':list(targets)})
    add('01-publicado',baseline/'01-publicado-24kbps.mp3',old['published_audio']['synthesis']['synthesis_text'],'Publicado 1.0.0 — números e aproximadamente','user_reported_bad',targets=['aproximadamente'])
    add('02-original-wav',baseline/'02-original-sem-compressao.wav',old['published_audio']['synthesis']['synthesis_text'],'Mesma síntese sem compressão',targets=['aproximadamente'])
    for i,sample in enumerate(old['samples'],3):
        add('0'+str(i)+'-amostra',Path(sample['wav']),sample['spoken_text'],sample['name'],
            'user_preferred' if i==3 else 'user_reported_number_bad',targets=['aproximadamente'] if i==3 else [])
    p=project_model.materialize(json.loads(Path(project_file).read_text(encoding='utf-8')))
    r=next(r for r in p['routes'] if r['id']=='98605c5c2ac84ac7')
    for id,record,label,targets in [
        ('05-g-b-descricao',p['audio'][r['id']+'-overview'],'G → B — descrição de trajeto',['aproximadamente']),
        ('06-g-b-trecho3',p['audio'][r['sections'][2]['id']],'G → B — terceiro trecho',['voltar']),
    ]:
        file=out/(id+'.wav');file.write_bytes(audio_reuse.preview_wav(p,record,ROOT/'dados/empacotador/audio'))
        cases.append({'id':id,'file':file.name,'sha256':sha(file.read_bytes()),'expected':record['spec']['synthesis_text'],
                      'label':label,'human_assessment':'user_reported_bad','scope':'real_audio_assembled_from_original_clips','targets':targets})
    clip=next(c for c in p['audio_clips'].values() if 'antes de voltar a segui-lo' in c['spec']['synthesis_text'])
    add('07-voltar-clipe',ROOT/'dados/empacotador/audio'/(clip['key']+'.wav'),clip['spec']['synthesis_text'],
        'Clipe reutilizado — voltar','user_reported_word_bad',targets=['voltar'])
    clip=next(c for c in p['audio_clips'].values() if 'Vire à esquerda.'==c['spec']['synthesis_text'])
    add('08-esquerda',ROOT/'dados/empacotador/audio'/(clip['key']+'.wav'),clip['spec']['synthesis_text'],
        'Comando curto — esquerda',targets=['esquerda'])
    manifest={'contract':'audio-quality-cases-v1','source_project_sha256':sha(Path(project_file).read_bytes()),'cases':cases}
    save(out/'cases.json',manifest);print(out/'cases.json',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('project',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();build(args.project,args.output)
