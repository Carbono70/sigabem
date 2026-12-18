"""Synthetic interoperable profile-3 examples. Never opens the operational store."""
import copy,io,json,tempfile
from pathlib import Path
from PIL import Image
from mission_exchange import encode,decode,pack,unpack,uid,now
from tatil.missions import MissionStore

ROOT=Path(__file__).resolve().parents[2]

def synthetic_map():
    points=[[-43.125,-22.900],[-43.125,-22.8999],[-43.1249,-22.8999],[-43.1248,-22.8999]]
    features=[]
    for i,(a,b) in enumerate([(0,1),(2,1),(2,3)]):
        sid=f's{i+1}';features.append(dict(type='Feature',id=sid,geometry=dict(type='LineString',coordinates=[points[a],points[b]]),properties=dict(type='route',number=i+1,piso_tatil=True,nodeA=f'n{a}',nodeB=f'n{b}',_gragoata=dict(id=sid,rev=1))))
    return dict(type='FeatureCollection',gragoata=dict(coordinate_system='EPSG:4326',project=dict(id='synthetic-project-modes3',name='DEMONSTRAÇÃO SINTÉTICA - sem vistoria real',revision=7)),features=features)

def request(base,capture='express',mode='sequence'):
    ids=['s1','s2','s3'] if mode=='sequence' else ['s1']
    return dict(base_id=base['id'],title=f'SINTÉTICA {capture} / {mode}',operator=dict(id='synthetic-agent',name='Agente sintético'),checks=['inventory','condition'],tile_cm=25,module_version=3,capture_mode=capture,traversal_mode=mode,segment_ids=ids,contexts={sid:dict(direction='B-A' if sid=='s2' else 'A-B') for sid in ids},return_contact={'email':''})

def evidence(m,video=None):
    e=dict(id=uid(),mission_id=m['id'],mission_revision=m['revision'],operator_id=m['operator']['id'],captured_at=now(),coverage='full',capture_mode=m['capture_mode'],traversal_mode=m['traversal_mode'],answers={},measurements={},counts=None,occurrences=[],note='Somente dados sintéticos; não é uma vistoria.',media=[],segment_results=[])
    e.update({k:m['traversal'][0][k] for k in ('segment_id','segment_rev','direction')})
    vid='video-accepted';take='take-accepted';n=len(m['segments']);duration=6000
    events=[dict(id=f'event-{i}',type='start' if i==0 else 'stop' if i==n else 'transition',elapsed_ms=duration*i//n,step_index=min(i,n-1)) for i in range(n+1)]
    e['recordings']=[dict(take_id=take,media_id=vid,accepted=True,clock='media_elapsed_ms',time_origin=e['captured_at'],duration_ms=duration,termination='stop',events=events)]
    e['media']=[dict(id=vid,kind='video',file='media/accepted.mp4',duration_s=6)]
    files={'media/accepted.mp4':video if video is not None else (ROOT/'field_assistant/fixtures-modes-media/synthetic-sequence.mp4').read_bytes()}
    for i,step in enumerate(m['traversal']):
        row={k:step[k] for k in ('step_index','segment_id','segment_rev','direction')}
        row.update(coverage='full',answers={},measurements={},counts=None,note='',occurrences=[],photo_ids=[],video_intervals=[dict(take_id=take,media_id=vid,start_ms=duration*i//n,end_ms=duration*(i+1)//n)],location_check=dict(status='unavailable',manual_confirmed=True,distance_m=None,accuracy_m=None))
        if m['capture_mode']=='full':
            row['answers']=dict(wetness='unknown',condition='unknown',start_alert='unknown',end_alert='unknown')
            for end in ('start','end'):
                pid=f'photo-{i}-{end}';path=f'media/{pid}.png';buf=io.BytesIO();Image.new('RGB',(48,48),(60+i*60,80,140)).save(buf,'PNG');files[path]=buf.getvalue()
                e['media'].append(dict(id=pid,kind=end+'_photo',file=path));row['photo_ids'].append(pid)
        e['segment_results'].append(row)
    e['sensors_file']='sensors/recording.json'
    sensor=dict(schema_version=2,execution_id=e['id'],time_origin=e['captured_at'],capabilities={'gps_track':dict(requested=True,available=False,permission='denied',status='denied')},samples=[dict(elapsed_ms=t,media_id=vid,media_t_ms=t,compass=dict(degrees=90,accuracy_deg=20,reference='magnetic')) for t in range(0,6001,1000)],steps=None)
    files[e['sensors_file']]=encode(sensor)
    return e,files

def result_zip(m,e,files):return pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),**files},module_version=3)

def main():
    output=ROOT/'output/contrato-missoes-v3';output.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='synthetic-modes3-') as temp:
        store=MissionStore(Path(temp)/'producer');base=store.import_map(encode(synthetic_map()));ids=[]
        for capture in ('full','express'):
            for mode in ('single','sequence'):ids.append(store.save_mission(request(base,capture,mode))['id'])
        raw=store.export_bundle(ids,'Quatro modos - SOMENTE DADOS SINTÉTICOS');(output/'missions-four-modes-v3.zip').write_bytes(raw)
        man,files=unpack(raw);missions=decode(files['missions.json']);(output/'missions.json').write_text(json.dumps(missions,ensure_ascii=False,indent=2),encoding='utf-8');(output/'map.geojson').write_bytes(encode(synthetic_map()))
        consumer=MissionStore(Path(temp)/'consumer');consumer.import_bundle(raw,False);proof=[]
        for m in missions:
            e,files=evidence(m);raw=result_zip(m,e,files);name=f'results-{m["capture_mode"]}-{m["traversal_mode"]}-v3'
            (output/(name+'.zip')).write_bytes(raw);(output/(name+'.json')).write_text(json.dumps(e,ensure_ascii=False,indent=2),encoding='utf-8')
            preview=consumer.receive(raw);received=consumer.receive(raw,False);duplicate=consumer.receive(raw,False)
            proof.append(dict(mode=f'{m["capture_mode"]}/{m["traversal_mode"]}',preview=preview,received=received,duplicates=duplicate))
        (output/'roundtrip.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
        print('4 modos emitidos/importados; retornos idempotentes:',[(p['mode'],p['received']['new']) for p in proof])

if __name__=='__main__':main()
