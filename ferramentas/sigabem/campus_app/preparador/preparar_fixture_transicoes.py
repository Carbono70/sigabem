"""Synthetic consumer fixture, never a field package or a real approval."""
import copy,io,json,wave,zipfile
from pathlib import Path
import core,guidance_transitions as gt
from test_guidance_transitions import GuidanceTests

def build(target):
    f=GuidanceTests();f.setUp();p=f.p;r=f.r
    p.update(package_id='synthetic-guidance-transitions',version='1.0.0',description='FIXTURE SINTÉTICA: sem validade para caminhada ou dados reais.',location='Synthetic test')
    e=f.entry();p['guidance_events']=[e]
    r['overview']='Fixture sintética de orientação métrica.';r['farewell']='Fim do ensaio sintético.'
    for s in r['sections']:s.update(text='Trecho sintético para teste de confirmação manual.',reviewed=True)
    for x in r['instructions'].values():x.update(text='Instrução sintética com marco de teste.',reviewed=True)
    model={'fingerprint':'f'*64,'voice_info':{'id':'ana','name':'Ana','locale':'pt-BR','engine':'supertonic-2','model_revision':'synthetic','model_sha256':'a'*64,'config_sha256':'b'*64,'license':'Synthetic','attribution':'Fixture synthetic','source_url':'https://example.org/fixture','use_restriction':'Synthetic test'}}
    stream=io.BytesIO()
    with wave.open(stream,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(44100);w.writeframes(b'\0\0'*4410)
    raw=stream.getvalue()
    for t in core.texts(p):
        spec=core.audio_spec(p,t['text'],model);key=core.digest(core.encoded(spec))
        p['audio'][t['id']]={'key':key,'sha256':core.digest(raw),'duration_seconds':.1,'spec':spec,'reviewed':True}
    m=core.make_manifest(p,model);files={'manifest.json':core.encoded(m),'SYNTHETIC-ONLY.txt':b'Synthetic fixture: no real navigation, measurement, audio or approval.'}
    files.update({a['path']:raw for a in m['audio']});files['integridade.json']=core.encoded({k:core.digest(v) for k,v in files.items()})
    target=Path(target);target.parent.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():z.writestr(k,v)
    return {'path':str(target.resolve()),'sha256':core.digest(target.read_bytes()),'synthetic_only':True,'events':m['guidance_transitions']}
if __name__=='__main__':
    import sys
    print(json.dumps(build(sys.argv[1]),ensure_ascii=True))
