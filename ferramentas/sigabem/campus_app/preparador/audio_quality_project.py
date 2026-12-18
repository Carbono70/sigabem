"""Select unique existing synthesis clips from any packager project for local ASR QA."""
import argparse,json,re
from pathlib import Path
import core,project_model
from audio_quality import ROOT,sha,save

def prepare(project_file,out,contains=None,limit=50):
    if not 1<=limit<=100:raise ValueError('Selecione de 1 a 100 clipes por lote.')
    p=project_model.materialize(json.loads(Path(project_file).read_text(encoding='utf-8')))
    records=p.get('audio_clips') if p.get('audio_reuse')=='sentences-v1' else p.get('audio')
    cases=[];seen=set();pattern=re.compile(contains,re.I) if contains else None
    for id,record in (records or {}).items():
        spec=record.get('spec',{});text=spec.get('synthesis_text');key=record.get('key')
        if not text or not key or (pattern and not pattern.search(text)) or (key,text) in seen:continue
        if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Chave de gravação inválida.')
        file=ROOT/'dados/empacotador/audio'/(key+'.wav')
        digest=sha(file.read_bytes())
        if digest!=record['sha256']:raise ValueError('Gravação de origem alterada: '+id)
        seen.add((key,text));cases.append({'id':id,'file':str(file),'sha256':digest,'expected':text,
                                         'label':text,'scope':'existing_project_clip','targets':[]})
        if len(cases)>=limit:break
    if not cases:raise ValueError('Nenhum clipe correspondente. Gere os áudios antes da checagem.')
    manifest={'contract':'audio-quality-cases-v1','source_project_id':p['id'],'source_project_revision':p['revision'],
              'source_project_sha256':sha(Path(project_file).read_bytes()),'cases':cases,'selection':{'contains':contains,'limit':limit}}
    save(Path(out),manifest);print(str(out),flush=True);return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--contains');p.add_argument('--limit',type=int,default=50)
    a=p.parse_args();prepare(a.project,a.output,a.contains,a.limit)
