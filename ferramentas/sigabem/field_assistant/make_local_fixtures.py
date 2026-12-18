"""Generate shared fixtures using the actual, read-only local emitter code.
Run with video_tatil/.venv/Scripts/python.exe; storage is exclusively temporary.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import zipfile
import io

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'video_tatil'))
from mission_exchange import encode, decode, pack, unpack, uid
from tatil.missions import MissionStore
from tatil.collection import defaults
from make_fixtures import png, PROJECT, STAMP

OUT=Path(__file__).with_name('fixtures-local-v2')

def main():
    OUT.mkdir(exist_ok=True)
    features=[];contexts={}
    for n in range(20):
        sid=f'opaque/segment:{n+1}';lon=-43.13+n*.0001
        features.append(dict(type='Feature',id=sid,geometry=dict(type='LineString',coordinates=[[lon,-22.9],[lon,-22.8998]]),properties=dict(type='route',number=n+1,piso_tatil=True,_gragoata=dict(id=sid,rev=n+1))))
        contexts[sid]=dict(start_description='Marco fictício A',end_description='Marco fictício B',context='TESTE SINTÉTICO',direction='B-A' if n%2 else 'A-B')
    geo=dict(type='FeatureCollection',features=features,gragoata=dict(project=dict(id=PROJECT,name='EXCLUSIVAMENTE SINTÉTICO',revision=7),coordinate_system='EPSG:4326'))
    with tempfile.TemporaryDirectory() as temp:
        store=MissionStore(Path(temp));base=store.import_map(encode(geo))
        made=store.save_batch(dict(base_id=base['id'],title='SINTÉTICO — 20 segmentos',campaign='',operator=dict(id='synthetic-agent',name='Agente fictício'),segment_ids=[f['id'] for f in features],contexts=contexts,checks=['inventory','condition'],tile_cm=None,collection=defaults(),return_contact=dict(email='coordenador@example.test')))
        raw=store.export_bundle([m['id'] for m in made['missions']],'SINTÉTICO — pacote de teste')
        (OUT/'missions-20-v2.zip').write_bytes(raw)
        manifest,files=unpack(raw);missions=decode(files['missions.json'])
        (OUT/'missions-20.json').write_bytes(files['missions.json'])
        # Confirms the emitted packet can also be imported in another temporary local store.
        receiver=MissionStore(Path(temp)/'receiver')
        receiver.import_bundle(raw,False)
        assert receiver.import_bundle(raw,False)['duplicates']==20
        for n,m in enumerate(missions[:5]):
            sid=m['segments'][0]['id'];start='B' if m['contexts'][sid]['direction']=='B-A' else 'A'
            eid=uid();media=[dict(id=uid(),kind=k,file=f'media/{uid()}.png',endpoint=start if i==0 else ('A' if start=='B' else 'B'),purpose='context',origin='file',legibility='confirmed',media_sync='unknown') for i,k in enumerate(('start_photo','end_photo'))]
            e=dict(id=eid,mission_id=m['id'],mission_revision=m['revision'],segment_id=sid,segment_rev=m['segments'][0]['rev'],operator_id=m['operator']['id'],project_id=PROJECT,source_package_id=m['package_id'],captured_at=STAMP,coverage='full',direction=m['contexts'][sid]['direction'],answers=dict(wetness='mixed',start_alert='absent',end_alert='unknown'),measurements={},counts=None,note='SINTÉTICO: vídeo não obtido; fotos preservadas.',media=media,occurrences=[],missing_evidence=[dict(request='video',endpoint=None,reason='Vídeo indisponível no teste')],sensors_file=f'sensors/{eid}.json')
            telemetry=dict(schema_version=2,execution_id=eid,time_origin=STAMP,sync='unknown',capabilities={k:dict(requested=v,available=None,permission='denied' if k.startswith('gps') else 'unknown',status='denied' if k.startswith('gps') else 'unavailable',reason='Teste sem sensores') for k,v in m['collection']['sensors'].items()},samples=[],events=[],gaps=[],steps=None)
            rf={'results.json':encode(dict(executions=[e])),e['sensors_file']:encode(telemetry),**{p['file']:png() for p in media}}
            result=pack(PROJECT,'results','tactile',rf,module_version=2)
            (OUT/f'result-{n+1:02}-v2.zip').write_bytes(result)
            assert receiver.receive(result,False)['new']==1
            assert receiver.receive(result,False)['duplicates']==1
        bad=copy.deepcopy(missions);bad[0]['segments'].append(copy.deepcopy(missions[1]['segments'][0]))
        (OUT/'reject-two-segments-v2.zip').write_bytes(pack(PROJECT,'missions','tactile',{**files,'missions.json':encode(bad)},manifest['package_id'],manifest['created_at'],module_version=2))
        for name,change in [('reject-hash.zip',lambda x:x['checksums'].__setitem__('missions.json','0'*64)),('reject-module-version.zip',lambda x:x.__setitem__('module_version',99))]:
            altered=copy.deepcopy(manifest);change(altered);buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                z.writestr('manifest.json',encode(altered))
                for p,b in files.items():z.writestr(p,b)
            (OUT/name).write_bytes(buf.getvalue())
        (OUT/'expectations.json').write_bytes(encode(dict(project_id=PROJECT,missions=20,returned=5,pending=15,received_by_actual_local_importer=True)))
    (OUT/'LEIA-ME.txt').write_text('SINTÉTICO — não publicar em produção.\nGerado pelo emissor REAL Vistoria Tátil em banco temporário.\n20 missões; cinco retornos recebidos isoladamente, reenvio deduplicado.\nPerfil novo: collection/locator/bundle.json/base.json.\nEste diretório substitui o rascunho anterior fixtures/.\n',encoding='utf-8')
    print('PASS: 20 real-emitter missions, 5 independent returns, duplicates, 15 pending:',OUT)

if __name__=='__main__':main()
