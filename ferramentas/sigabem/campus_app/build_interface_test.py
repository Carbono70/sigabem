"""Create a locally imported interface rehearsal package; never approves a route."""
import hashlib,json,subprocess,sys,zipfile
from pathlib import Path
from compile_map import read_snapshot,compile_snapshot
from package_bundle import validate
from map_info import describe
from pilot_content import content, write_poi_library, EXPECTED, FAREWELL

BASE=Path(__file__).resolve().parent
OUT=BASE/'build/interface-test-ab'

def main():
    snapshot=read_snapshot(BASE.parent/'data/project.sqlite3');m,_=compile_snapshot(snapshot)
    version=f'0.5.{snapshot["revision"]}-1'
    target=OUT/f'SigaBem-Gragoata-{version}.zip'
    if target.exists():raise ValueError('Pacote já existe; use nova versão para não sobrescrever uma publicação.')
    editorial=content(snapshot)
    names={p['id']:p['name'] for p in snapshot['pois']}
    routes=[r for r in m['routes'] if r['origin']=='A' and r['destination']=='B']
    r=routes[0]
    assert r['segment_numbers']==[143,141,140,139,113,114,115,116,130,131,132,133,417,138]
    assert len(routes)==3
    descriptions=[
        editorial['overview'],
        f"Da {names['A']} à {names['B']} por outro ramal. Cerca de 181 metros, sem rampas cadastradas. Roteiro em preparação.",
        f"Da {names['A']} à {names['B']} por um caminho mais longo. Cerca de 333 metros, com uma rampa cadastrada. Roteiro em preparação.",
    ]
    assert [round(x['distance_m']) for x in routes]==[142,181,333], 'Alternativas mudaram: atualizar descrições'
    m.update(package_id='gragoata-interface-test-ab',package_version=version,publication_status='interface_test',routes=routes,sections=[],instructions=[],audio=[])
    m['editorial_source_revision']=snapshot['revision']
    m['map_info']={'location':'Campus do Gragoatá, Niterói — RJ, Brasil', 'institution':'Universidade Federal Fluminense (UFF)', 'created_at':m['generated_at'], 'description':'Teste da interface A → B. Roteiro e áudios disponíveis para A-B-1; demais alternativas somente para consulta.'}
    m['test_scope']='Interface A → B; roteiro em revisão; confirmação de descida da rampa pelo usuário em 03/11/2026.'
    audio_texts=[]
    for idx,route in enumerate(routes):
        route.update(title=['Caminho mais curto, com rampa','Outro caminho, sem rampas cadastradas','Caminho mais longo, com rampa'][idx],overview=descriptions[idx],interface_test=idx==0,overview_audio_id=f'overview-{route["id"]}')
        route['recommendation_reason']='Sugestão para este teste: menor distância estimada e roteiro disponível. A acessibilidade comparativa ainda não foi confirmada.' if idx==0 else None
        ramp_count=sum(1 for s in m['segments'] if s['id'] in route['segment_ids'] and s.get('rampa'))
        route['source_conditions']=route['conditions']
        route['conditions']=[{'code':'ramp','status':'present' if ramp_count else 'unknown'}]
        audio_texts.append({'id':route['overview_audio_id'],'text':route['overview']})
    by_number={s['number']:s['id'] for s in m['segments']}
    for n,(title,numbers,text) in enumerate(editorial['sections'],1):
        sid=f'AB-trecho-{n}'; ids=[f'AB-segmento-{number}' for number in numbers]
        m['sections'].append({'id':sid,'title':title,'instruction_ids':ids,'text':text,'audio_id':sid})
        r['section_ids'].append(sid)
        audio_texts.append({'id':sid,'text':text})
        for number,iid in zip(numbers,ids):
            command=editorial['segments'][number]+' Me avise quando chegar lá.'
            m['instructions'].append({'id':iid,'text':command,'section_id':sid,'segment_id':by_number[number],'confirmable':True,'audio_id':iid,'editorial_status':'interface_test_draft'})
            r['instruction_ids'].append(iid)
            audio_texts.append({'id':iid,'text':command})
    r.update(farewell_text=FAREWELL,farewell_audio_id='despedida')
    audio_texts.append({'id':'despedida','text':FAREWELL})
    m['editorial_notes']={'junction_vocabulary':['bifurcação em T','bifurcação em Y','cruzamento'],
        'junctions':'Junções em T: 143/141/142, 139/113/145, 113/114/427 e 417/134/138. Junção oblíqua 116/117/130 descrita como Y por inferência geométrica; conferir em campo. Não há cruzamento de quatro ramais neste roteiro.',
        'checkpoints':'Limites editoriais de segmentos/trechos; reconhecimento físico das curvas ainda sujeito a ensaio acompanhado.'}
    OUT.mkdir(parents=True,exist_ok=True)
    write_poi_library(snapshot, OUT/'pontos-de-interesse.json')
    (OUT/'roteiro.txt').write_text('SigaBem — roteiro A → B, versão de teste\n\n'+editorial['overview']+'\n\n'+'\n\n'.join(f'{i}. {t}\n{text}' for i,(t,_,text) in enumerate(editorial['sections'],1))+'\n\nFinalização opcional: '+FAREWELL+'\n\nSEGMENTO A SEGMENTO\n\n'+'\n\n'.join(x['text'] for x in m['instructions']),encoding='utf-8')
    catalog=OUT/'audio-texts.json';catalog.write_text(json.dumps({'locale':'pt-BR','items':audio_texts},ensure_ascii=False,indent=2),encoding='utf-8')
    subprocess.run([sys.executable,str(BASE/'generate_audio.py'),'--input',str(catalog),'--out',str(OUT/'audio')],check=True)
    m['audio']=json.loads((OUT/'audio/index.json').read_text(encoding='utf-8'))
    unique={};aliases={}
    for entry in m['audio']:
        canonical=unique.setdefault(entry['path'],entry)
        aliases[entry['id']]=canonical['id']
    m['audio']=list(unique.values())
    for item in [*m['sections'],*m['instructions'],*m['routes']]:
        for key in ['audio_id','overview_audio_id','farewell_audio_id']:
            if item.get(key):item[key]=aliases[item[key]]
    validate(m)
    assert all(x['status']=='draft' and x['eligible'] is False for x in routes)
    payload=json.dumps(m,ensure_ascii=False,indent=2).encode();(OUT/'manifest.json').write_bytes(payload)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',payload)
        z.writestr('MAPA.txt',describe(m))
        written=set()
        for a in m['audio']:
            data=(OUT/a['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==a['sha256']
            if a['path'] not in written:z.writestr(a['path'],data);written.add(a['path'])
    with zipfile.ZipFile(target) as z:assert z.testzip() is None
    print(json.dumps({'package':str(target),'revision':snapshot['revision'],'sections':5,'routes':3,'audio':len(m['audio']),'bytes':target.stat().st_size},ensure_ascii=False))

if __name__=='__main__':main()
