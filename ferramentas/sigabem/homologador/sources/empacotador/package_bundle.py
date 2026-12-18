"""Build and verify an unsigned laboratory ZIP. Never upgrades route approval."""
import hashlib,json,zipfile,wave
from pathlib import Path,PurePosixPath
from map_info import describe
BASE=Path(__file__).resolve().parent
def validate(package):
    if package.get('format')!='campus-accessible-navigation' or package.get('schema_version')!=1:raise ValueError('Formato incompatível')
    for name in ['pois','routes','instructions','audio']:
        ids=[v['id'] for v in package[name]]
        if len(ids)!=len(set(ids)):raise ValueError('ID duplicado em '+name)
    pois={p['id'] for p in package['pois']};instructions={i['id'] for i in package['instructions']};audio={a['id'] for a in package['audio']}
    for route in package['routes']:
        if route['origin'] not in pois or route['destination'] not in pois:raise ValueError('POI inexistente')
        if not set(route['instruction_ids'])<=instructions:raise ValueError('Instrução inexistente')
        if route['status']=='draft' and route['eligible']:raise ValueError('Candidato não pode ser elegível')
    for i in package['instructions']:
        if i.get('audio_id') and i['audio_id'] not in audio:raise ValueError('Áudio inexistente')
    for item in [*package.get('sections',[]),*package['routes']]:
        for key in ['audio_id','overview_audio_id','farewell_audio_id']:
            if item.get(key) and item[key] not in audio:raise ValueError('Áudio inexistente: '+key)
    for a in package['audio']:
        path=PurePosixPath(a['path'])
        if path.is_absolute() or '..' in path.parts or '\\' in a['path'] or len(path.parts)!=2 or path.parts[0]!='audio':raise ValueError('Caminho inválido')
    return True
def main():
    build=BASE/'build';package=json.loads((build/'campus-abc.json').read_text(encoding='utf-8'))
    package['audio']=json.loads((build/'audio/index.json').read_text(encoding='utf-8'))
    package['signature_status']='unsigned_laboratory_only';validate(package)
    package['map_info']={'location':'Campus do Gragoatá, Niterói — RJ, Brasil', 'institution':'Universidade Federal Fluminense (UFF)', 'created_at':package['generated_at'], 'description':'Pacote preliminar de consulta da rede entre os Blocos A, B e C. Não contém roteiro de caminhada liberado.'}
    for a in package['audio']:
        data=(build/a['path']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=a['sha256']:raise ValueError('Hash de áudio divergente')
    payload=json.dumps(package,ensure_ascii=False,indent=2).encode()
    (build/'manifest.json').write_bytes(payload)
    target=build/'campus-abc-prototipo.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',payload)
        z.writestr('MAPA.txt',describe(package))
        for a in package['audio']:z.write(build/a['path'],a['path'])
    with zipfile.ZipFile(target) as z:
        if z.testzip():raise ValueError('ZIP corrompido')
        loaded=json.loads(z.read('manifest.json'));validate(loaded)
        for a in loaded['audio']:
            if hashlib.sha256(z.read(a['path'])).hexdigest()!=a['sha256']:raise ValueError('Hash diverge no ZIP')
    rows=''.join('<article><h2>'+a['id']+'</h2><p>'+a['text']+'</p><audio controls preload="none" src="'+a['path']+'"></audio></article>' for a in package['audio'])
    (build/'ouvir-amostras.html').write_text('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Amostras locais</title><style>body{font:20px/1.6 system-ui;max-width:900px;margin:30px auto;padding:20px}article{border-bottom:1px solid #ccc;padding:15px}audio{width:100%}</style><h1>Amostras de voz local</h1><p>Piper · pt-BR Faber · CPU · textos de preparação. Pronúncia ainda sujeita à revisão humana. Sem instruções de caminhada não validadas.</p>'+rows,encoding='utf-8')
    print(json.dumps({'package':str(target),'bytes':target.stat().st_size,'audio_count':len(package['audio']),'candidate_routes':len(package['routes']),'approved_routes':0}))
if __name__=='__main__':main()
