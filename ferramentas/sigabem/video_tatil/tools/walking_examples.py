"""Synthetic walking fixtures; never reads/writes operational databases."""
from pathlib import Path
import copy
from mission_exchange import uid,now,encode,pack,digest
from tatil.walking import make_mission,export_bundle

def request(mode='accessible_path',closed=True):
    start=dict(id='start',label='Entrada sintética',coordinates=[-43.134,-22.9])
    end=copy.deepcopy(start) if closed else dict(id='end',label='Destino sintético',coordinates=[-43.1338,-22.8998])
    waypoints=[dict(id='pass-1',label='Pilotis sintético',coordinates=[-43.1339,-22.8999]),dict(id='pass-2',label='Ponto sintético 2',coordinates=[-43.1338,-22.8999])]
    return dict(title='TESTE SINTÉTICO · '+mode+(' · fechado' if closed else ' · aberto'),submode=mode,operator=dict(id='synthetic-operator',name='Operador de teste'),planned=dict(start=start,end=end,waypoints=waypoints,suggested_path=None,direction='clockwise' if closed else 'unspecified'))

def evidence(m,video=b'synthetic-video-test-only',partial=False,sensors=True):
    mid=uid();name='media/'+mid+'.mp4';stamp=now();duration=2000
    events=[dict(id=uid(),type='start',elapsed_ms=0,manual_confirmed=True)]
    if partial:events.append(dict(id=uid(),type='blockage',elapsed_ms=400,point_id='pass-1',note='Bloqueio sintético'))
    else:events.append(dict(id=uid(),type='passage',elapsed_ms=500,point_id='pass-1'))
    events.extend([dict(id=uid(),type='passage',elapsed_ms=1000,point_id='pass-2'),dict(id=uid(),type='occurrence',elapsed_ms=1200,category='uneven_surface',note='Teste'),dict(id=uid(),type='finish',elapsed_ms=duration,arrived=not partial)])
    e=dict(id=uid(),project_id=m['project_id'],mission_id=m['id'],mission_revision=1,operator_id=m['operator']['id'],submode=m['submode'],started_at=stamp,finished_at=stamp,status='partial' if partial else 'completed',notes='Fixture sintética, não é uma coleta real.',media=[dict(id=mid,kind='video',file=name,sha256=digest(video),bytes=len(video),mime='video/mp4')],recording=dict(media_id=mid,duration_ms=duration,clock='media_elapsed_ms',time_origin=stamp,termination='stop'),events=events,telemetry_file=None,observed=dict(same_physical_start_end=not partial if m['planned']['start']==m['planned']['end'] else False))
    files={name:video}
    if sensors:
        t='telemetry/'+e['id']+'.json';e['telemetry_file']=t;files[t]=encode(dict(clock='media_elapsed_ms',capabilities={'gps':'available'},samples=[dict(elapsed_ms=0,position=dict(coordinates=m['planned']['start']['coordinates'],accuracy_m=12)),dict(elapsed_ms=duration,position=dict(coordinates=m['planned']['end']['coordinates'],accuracy_m=15))]))
    return e,files

def result_zip(m,e,files,package_id=None):return pack(m['project_id'],'results','walking',{'results.json':encode(dict(missions=[m],executions=[e])),**files},package_id)

def generate(out):
    import cv2,numpy as np,subprocess,imageio_ffmpeg
    out=Path(out);out.mkdir(parents=True,exist_ok=True);p=out/'synthetic-source-raw.mp4';w=cv2.VideoWriter(str(p),cv2.VideoWriter_fourcc(*'mp4v'),10,(320,240))
    for i in range(20):
        frame=np.full((240,320,3),235,dtype=np.uint8);cv2.putText(frame,'SYNTHETIC '+str(i),(25,120),cv2.FONT_HERSHEY_SIMPLEX,.6,(25,25,25),1);w.write(frame)
    w.release();browser_video=out/'synthetic-source.mp4'
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-y','-i',str(p),'-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(browser_video)],check=True,capture_output=True)
    video=browser_video.read_bytes();geo=dict(type='FeatureCollection',features=[])
    for mode in ('accessible_path','general_circulation'):
        for closed in (True,False):
            label=mode+('-closed' if closed else '-open');m=make_mission(request(mode,closed),'synthetic-walking-project',1)
            (out/(label+'-missions.zip')).write_bytes(export_bundle([m],geo));e,files=evidence(m,video,partial=not closed,sensors=closed);(out/(label+'-results.zip')).write_bytes(result_zip(m,e,files))
    (out/'LEIA-ME.txt').write_text('Somente testes sintéticos. Vídeo gerado de 2 segundos; não representa o campus. Quatro combinações de submodo e fechamento. Trajetos abertos demonstram bloqueio/parcial/sem GPS. Não importar em dados operacionais.',encoding='utf-8')

if __name__=='__main__':generate(Path(__file__).resolve().parents[2]/'output/contrato-caminhada-v1')
