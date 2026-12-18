"""Generate protocol fixtures and an isolated local UI dataset (never production)."""
import argparse
import json
import copy
from pathlib import Path
import sys
import cv2
import numpy as np

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'tests'))
from test_missions import seed_map, prepare, evidence, result_zip, approval
from tatil.missions import MissionStore
from mission_exchange import unpack,pack,encode

def generate(output,data):
    output.mkdir(parents=True,exist_ok=True);data.mkdir(parents=True,exist_ok=True)
    map_store=seed_map(data/'map');store=MissionStore(data/'video'/'missions')
    geo=map_store.geojson();segment=copy.deepcopy(next(f for f in geo['features'] if f['id']=='segment-demo'))
    segment['id']='route/demo-261';segment['properties']['_gragoata']['id']=segment['id'];segment['properties']['number']=261
    segment['geometry']['coordinates']=[[-43.126,-22.8995],[-43.1256,-22.8995]];geo['features'].append(segment)
    base,m,mission=prepare(store,geo)
    second=store.save_mission(dict(base_id=base['id'],title='DEMONSTRAÇÃO — segmento 261',operator=m['operator'],segment_ids=[segment['id']],checks=m['checks'],tile_cm=25,contexts={segment['id']:dict(direction='B-A',start_description='Marco A sintético',end_description='Marco B sintético')}))
    mission=store.export_bundle([m['id'],second['id']],'DEMONSTRAÇÃO — duas missões independentes')
    video=data/'demonstracao.avi'
    writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),10,(320,240))
    if not writer.isOpened():raise RuntimeError('Não foi possível gerar o vídeo sintético.')
    for i in range(30):
        frame=np.full((240,320,3),225,np.uint8)
        cv2.putText(frame,'DEMONSTRACAO',(35,100),cv2.FONT_HERSHEY_SIMPLEX,.65,(30,80,50),2)
        cv2.putText(frame,f'Quadro {i+1}',(90,140),cv2.FONT_HERSHEY_SIMPLEX,.6,(40,40,40),1);writer.write(frame)
    writer.release()
    e=evidence(m);e['media'].append(dict(id='video-demo',kind='video',file='media/demonstracao.avi',duration_s=3))
    e['sensors_file']='sensors/demonstracao.json'
    sensors=dict(schema_version=2,execution_id=e['id'],media_id='video-demo',time_origin=e['captured_at'],capabilities=dict(gps_endpoints=dict(requested=True,available=True,permission='granted',status='collected'),steps=dict(requested=True,available=False,permission='not_required',status='unavailable')),samples=[dict(elapsed_ms=0,timestamp=e['captured_at'],gps=dict(latitude=-22.900,longitude=-43.126,accuracy_m=12),altitude=dict(meters=-2.4,accuracy_m=30,source='geolocation',reference='wgs84_ellipsoid'))],steps=None,synthetic=True)
    e['answers'].update(wetness='mixed',start_alert='absent',end_alert='unknown')
    e['answers'].update(colour='preto',cleanliness='partly_dirty',joints='irregular',interruptions='yes',tile_size_cm='30',tile_size_source='measured')
    e['occurrences']=[dict(description='Tampa ao lado da faixa — ocorrência sintética',category='utility_cover',media_id='video-demo',seconds=1.25,photo_ids=['photo-start','photo-end'])]
    e['location_check']=dict(status='uncertain',manual_confirmed=True,distance_m=12,accuracy_m=40)
    e['note']='DEMONSTRAÇÃO: fotos, vídeo, contagens e medidas são sintéticos. Este vídeo não contém piso tátil e não serve para testar precisão de contagem.'
    from test_missions import photo
    raw=pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),'media/inicio.png':photo(),'media/fim.png':photo(),'media/demonstracao.avi':video.read_bytes(),'sensors/demonstracao.json':encode(sensors)},module_version=2)
    store.receive(raw,False);execution=store.detail('execution',e['id']);store.review(e['id'],approval(execution))
    review=store.review_package(e['id'])
    # Leave the demonstration available for the user-interface review exercise.
    current=store.detail('execution',e['id']);store.review(e['id'],approval(current,decision='pending',changes={}))
    for name,payload in [('missao-exemplo.zip',mission),('retorno-exemplo.zip',raw),('parecer-exemplo.zip',review)]:
        (output/name).write_bytes(payload);manifest,files=unpack(payload)
        folder=output/name.replace('.zip','');folder.mkdir(exist_ok=True)
        (folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        for path,body in files.items():
            if path.endswith(('.json','.geojson','.png')):
                dest=folder/path;dest.parent.mkdir(parents=True,exist_ok=True)
                if path.endswith('.png'):dest.write_bytes(body)
                else:dest.write_text(json.dumps(json.loads(body),ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'LEIA-ME.txt').write_text('Exemplos sintéticos do contrato v2. Não correspondem ao segmento real 260.\nNão importar o retorno no acervo de produção: ele pertence a um projeto exclusivo de demonstração.\nO vídeo apenas verifica transporte de arquivos; não contém piso tátil.\nAs contagens são declaradas e não foram calculadas a partir desse vídeo.\nVeja video_tatil/CONTRATO-MISSOES-v2.txt para o contrato e a sequência de testes.\n',encoding='utf-8')
    print(json.dumps(dict(output=str(output.resolve()),demo_data=str((data/'video').resolve()),mission_id=m['id'],execution_id=e['id']),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--data',type=Path,required=True);a=p.parse_args();generate(a.output,a.data)
