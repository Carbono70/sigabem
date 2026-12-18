"""Synthetic shared vectors. Never reads or writes production databases."""
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import uuid
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).with_name('fixtures')
STAMP = '2026-11-05T12:00:00-03:00'
PROJECT = 'field-contract-synthetic-20261105'
NS = uuid.UUID('0f7acf95-d487-4554-a7e0-bcd1e7373180')
def uid(s): return str(uuid.uuid5(NS, s))
def encode(o): return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
def sha(b): return hashlib.sha256(b).hexdigest()


def png():
    # A synthetic 240x160 map: two landmarks and a vertical line; not campus imagery.
    def chunk(t, b): return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b))
    rows=[]
    for y in range(160):
        row=bytearray(b'\0')
        for x in range(240):
            landmark=(x-120)**2+(y-25)**2<50 or (x-120)**2+(y-135)**2<50
            line=117<=x<=123 and 25<=y<=135
            row.extend((180,60,40) if landmark else (0,90,90) if line else (239,245,239))
        rows.append(row)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',240,160,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b'')


def packed(files, kind, version=2, name='package', checks=None):
    manifest=dict(format='gragoata-field',schema_version=2,module_id='tactile',module_version=version,
                  project_id=PROJECT,package_id=uid(name),kind=kind,created_at=STAMP,
                  checksums=checks or {p:sha(b) for p,b in files.items()})
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as z:
        for p,b in {'manifest.json':encode(manifest),**files}.items():
            i=zipfile.ZipInfo(p,(2026,11,5,12,0,0));i.compress_type=zipfile.ZIP_STORED
            z.writestr(i,b)
    return out.getvalue()


def build():
    OUT.mkdir(exist_ok=True)
    template=json.loads((ROOT/'output/contrato-missoes-v2/missao-exemplo/missions.json').read_text(encoding='utf-8'))[0]
    missions=[];features=[];guides={};bundle_id=uid('20-missions')
    for n in range(20):
        sid=f'opaque/segment:{n+1}'
        m=copy.deepcopy(template)
        m.update(id=uid(f'mission-{n}'),project_id=PROJECT,base_id='synthetic-base',map_revision=7,
                 package_id=bundle_id,revision=1,status='issued',created_at=STAMP,updated_at=STAMP,issued_at=STAMP,
                 campaign='',title=f'SINTÉTICO — segmento {n+1}',tile_cm=None,
                 operator=dict(id='synthetic-agent',name='Agente fictício'),
                 return_contact=dict(email='coordenador@example.test',name='Contato fictício'))
        lon=-43.13+n*0.0001
        segment=dict(id=sid,rev=n+1,number=str(n+1),geometry=dict(type='LineString',coordinates=[[lon,-22.9],[lon,-22.8998]]),attributes=dict(type='route',piso_tatil=True))
        m['segments']=[segment]
        m['contexts']={sid:dict(start_description='Marco fictício A',end_description='Marco fictício B',context='TESTE — sem vistoria real',direction='B-A' if n%2 else 'A-B')}
        m['collection_requests']={k:True for k in ('start_context_photo','end_context_photo','start_alert_photo','end_alert_photo','occurrence_photos','video','wetness','tile_dimension')}
        m['collection_requests']['sensors']={k:True for k in ('gps','compass','inclination','altitude','steps','pace')}
        m['profile']['answers']['wetness']=['dry','damp','wet','mixed','unknown']
        m['capture_parameters']=dict(gps_tolerance_m=25,gps_max_accuracy_m=30,gps_max_age_ms=15000,pace_min_interval_ms=15000)
        m['segment_guides']={sid:{}}
        for purpose in ('overview','detail'):
            path=f'guides/{uid(str(n))}-{purpose}.png';guides[path]=png()
            m['segment_guides'][sid][purpose]=dict(file=path,extent=[lon-.0001,-22.9001,lon+.0001,-22.8997],projection='EPSG:4326')
        features.append(dict(type='Feature',id=sid,geometry=segment['geometry'],properties=dict(number=str(n+1),type='route')))
        missions.append(m)
    map_bytes=encode(dict(type='FeatureCollection',features=features))
    files={'missions.json':encode(missions),'map.geojson':map_bytes,**guides}
    (OUT/'missions-20-v2.zip').write_bytes(packed(files,'missions',name='20-missions'))
    (OUT/'missions-20.json').write_bytes(encode(missions))
    # Expected rejection vectors exercise independent package validation.
    bad=copy.deepcopy(missions);bad[0]['segments'].append(copy.deepcopy(missions[1]['segments'][0]))
    (OUT/'reject-two-segments-v2.zip').write_bytes(packed({**files,'missions.json':encode(bad)},'missions',name='invalid-granularity'))
    (OUT/'reject-hash.zip').write_bytes(packed(files,'missions',name='invalid-hash',checks={p:('0'*64 if p=='missions.json' else sha(b)) for p,b in files.items()}))
    (OUT/'reject-module-version.zip').write_bytes(packed(files,'missions',version=99,name='invalid-version'))
    # Legacy multisegment remains one mission, with opaque segment IDs preserved.
    legacy=copy.deepcopy(missions[0]);legacy['segments']=copy.deepcopy([m['segments'][0] for m in missions[:2]])
    legacy['contexts'].update(copy.deepcopy(missions[1]['contexts']))
    for key in ('collection_requests','segment_guides','capture_parameters','return_contact'):legacy.pop(key)
    legacy['profile']['answers']['wetness']=['dry','damp','wet','unknown']
    legacy['package_id']=uid('legacy-multisegment')
    (OUT/'legacy-multisegment-v1.zip').write_bytes(packed({'missions.json':encode([legacy]),'map.geojson':map_bytes},'missions',1,'legacy-multisegment'))
    for n,m in enumerate(missions[:5]):
        sid=m['segments'][0]['id'];start='B' if m['contexts'][sid]['direction']=='B-A' else 'A'
        eid=uid(f'execution-{n}')
        media=[dict(id=uid(f'photo-{n}-{i}'),kind='start_photo' if i==0 else 'end_photo',file=f'media/{uid(f"photo-{n}-{i}")}.png',endpoint=start if i==0 else ('A' if start=='B' else 'B'),purpose='context',origin='file',legibility='confirmed',media_sync='unknown') for i in range(2)]
        e=dict(id=eid,mission_id=m['id'],mission_revision=1,segment_id=sid,segment_rev=m['segments'][0]['rev'],operator_id=m['operator']['id'],
               project_id=PROJECT,source_package_id=bundle_id,captured_at=STAMP,coverage='full',direction=m['contexts'][sid]['direction'],
               answers=dict(context_confirmed='yes',wetness='mixed',alert_A='absent',alert_B='unknown',tile_type='indeterminado'),
               measurements={},counts=None,note='SINTÉTICO: cobertura é do segmento; vídeo indisponível não apaga fotos.',media=media,occurrences=[],
               missing_evidence=[dict(request='video',endpoint=None,reason='Vídeo não obtido no teste'),dict(request='end_alert_photo' if start=='A' else 'start_alert_photo',endpoint='B',reason='Não foi possível identificar o alerta')],sensors_file=f'sensors/{eid}.json')
        sensors=dict(schema_version=2,execution_id=eid,time_origin=STAMP,availability={k:dict(status='denied' if k=='gps' else 'unavailable',reason='Teste sem sensores') for k in ('gps','compass','inclination','altitude','steps','pace')},streams=[],events=[],steps=dict(total=None,source='unavailable',method=None,method_version=None,quality='unavailable',start_at=None,end_at=None,gaps=[]))
        rf={'results.json':encode(dict(executions=[e])),e['sensors_file']:encode(sensors),**{p['file']:png() for p in media}}
        (OUT/f'result-{n+1:02}-v2.zip').write_bytes(packed(rf,'results',name=f'return-{n}'))
    (OUT/'expectations.json').write_bytes(encode(dict(project_id=PROJECT,missions=20,results=5,pending=15,full_coverage_results=5,legacy_segments=2,rejected=['reject-two-segments-v2.zip','reject-hash.zip','reject-module-version.zip'])))
    (OUT/'LEIA-ME.txt').write_text('EXCLUSIVAMENTE SINTÉTICO. Não publicar nem importar em produção.\n20 missões individuais, IDs opacos com /, A-B e B-A alternados.\n5 retornos independentes com fotos, cobertura full e vídeo pendente; 15 não executados.\nUm ZIP legado tem 2 segmentos na mesma missão. Os ZIPs reject-* devem falhar.\nImagens são diagramas fictícios, não fotos/ortofotos do campus.\nGerar novamente: python field_assistant/make_fixtures.py\n',encoding='utf-8')
    print(f'{len(missions)} missions, 5 returns and negative vectors: {OUT}')

if __name__=='__main__': build()
