import copy
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from core import Archive, compare, dump, sha, validate

ROOT=Path(__file__).resolve().parent.parent
def example():
    folder=ROOT/'campus_app/preparador/docs/modo-anotado'
    data=(folder/'EXEMPLO-REAL-A-B.json').read_bytes(); scheme=json.loads(data)
    loc=json.loads((folder/'EXEMPLO-LOCALIZACAO-C4.json').read_bytes())
    loc['scheme_sha256']=sha(data)
    a={'annotation_id':'synthetic-c4-001','created_at':'2026-11-06T00:00:00-03:00','updated_at':'2026-11-06T00:00:00-03:00','category':'obstrução','description':'EXEMPLO SINTÉTICO — obstrução fictícia na área C4. Não é observação de campo.','persistence':'temporary','location':loc,'context':{'package_id':scheme['source']['package_id'],'package_version':scheme['source']['package_version'],'route_id':scheme['route_id'],'route_title':'A → B (exemplo sintético)','instructions':scheme['instructions'][:1],'section':scheme['sections'][0]},'photo_refs':[],'audio_refs':[]}
    r={'format':'sigabem-field-review','schema_version':1,'review_id':'synthetic-export-001','session_id':'synthetic-session','created_at':'2026-11-06T00:00:00-03:00','completed':False,'source_bundle':{'package_id':scheme['source']['package_id'],'version':scheme['source']['package_version'],'campus_id':scheme['source']['campus_id'],'source_revision':scheme['source']['source_revision'],'sha256':scheme['source_bundle_sha256']},'annotations':[a]}
    return r,{'review/schemes/a-b.json':data,'relatorio.txt':a['description'].encode()}
def pack(r,extra=None):
    files={**(extra or {}),'review.json':dump(r).encode()}; out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for path,b in files.items(): z.writestr(path,b)
        z.writestr('integridade.json',dump({p:sha(b) for p,b in files.items()}))
    return out.getvalue()

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Archive(Path(self.tmp.name)/'db.sqlite3'); self.r,self.extra=example(); self.raw=pack(self.r,self.extra)
    def tearDown(self): self.tmp.cleanup()
    def insert(self): self.db.import_zip(self.raw,'test.zip'); return self.db.list()[0]['key']
    def test_roundtrip_area(self):
        key=self.insert(); a=self.db.detail(key)['annotation']; self.assertIsNone(a['location']['position_normalized']); self.assertEqual(a['location']['uncertainty']['normalized_bounds'],[.25,.375,.375,.5])
    def test_duplicate_zip(self):
        self.insert(); result=self.db.import_zip(self.raw,'renamed.zip'); self.assertEqual(result['duplicates'],1); self.assertEqual(len(self.db.list()),1)
    def test_reexport_preserves_decision(self):
        k=self.insert(); self.db.save(k,{'status':'em análise','target':'mapa','reason':'Revisar','reviewer':'Teste'}); self.r['review_id']='new-export'; result=self.db.import_zip(pack(self.r,self.extra),'new.zip'); self.assertEqual(result['duplicates'],1); self.assertEqual(self.db.detail(k)['decision']['status'],'em análise')
    def test_conflicting_originals(self):
        self.insert(); self.r['annotations'][0]['description']='Outra versão'; self.r['review_id']='new'; self.db.import_zip(pack(self.r,self.extra),'new.zip'); self.assertEqual(len(self.db.list()),2); self.assertTrue(all(i['conflict'] for i in self.db.list()))
    def test_wrong_hash_atomic(self):
        raw=io.BytesIO(self.raw)
        with zipfile.ZipFile(raw,'a') as z: z.writestr('unexpected.txt','x')
        with self.assertRaises(ValueError): self.db.import_zip(raw.getvalue(),'bad.zip')
        self.assertEqual(self.db.list(),[])
    def test_path_traversal(self):
        with self.assertRaises(ValueError): validate(pack(self.r,{**self.extra,'../escape.txt':b'x'}))
    def test_incompatible(self):
        self.r['schema_version']=2
        with self.assertRaises(ValueError): validate(pack(self.r,self.extra))
    def test_future_capability(self):
        self.r['required_features']=['unknown']
        with self.assertRaises(ValueError): validate(pack(self.r,self.extra))
    def test_cell_center_rejected(self):
        self.r['annotations'][0]['location']['position_normalized']=[.3125,.4375]
        with self.assertRaises(ValueError): validate(pack(self.r,self.extra))
    def test_point_and_border(self):
        loc=self.r['annotations'][0]['location']; loc.update(method='keyboard',cell='H8',position_normalized=[1,1],uncertainty={'kind':'approximate_point'}); validate(pack(self.r,self.extra))
    def test_scheme_missing(self):
        with self.assertRaises(ValueError): validate(pack(self.r))
    def test_text_only(self):
        self.r['annotations'][0]['location']=None; validate(pack(self.r))
    def test_foreign_scheme(self):
        self.r['source_bundle']['campus_id']='other'
        with self.assertRaises(ValueError): validate(pack(self.r,self.extra))
    def test_states(self):
        k=self.insert(); base={'target':'mapa','reason':'Teste','reviewer':'Pessoa'}
        with self.assertRaises(ValueError): self.db.save(k,{**base,'status':'verificada'})
        for s in ['em análise','aceita']: self.db.save(k,{**base,'status':s})
        with self.assertRaises(ValueError): self.db.save(k,{**base,'status':'correção realizada'})
        for s in ['correção realizada','verificada']: self.db.save(k,{**base,'status':s,'evidence':'Versão de teste 2; conferência manual'})
        self.assertEqual(len(self.db.detail(k)['history']),4)
    def test_export_preserves_original(self):
        k=self.insert(); out=self.db.export([k])
        with zipfile.ZipFile(io.BytesIO(out)) as z:
            self.assertEqual(z.read('originais/'+sha(self.raw)+'.zip'),self.raw)
            self.assertFalse(json.loads(z.read('decisoes.json'))['automatic_application'])
    def test_backup(self):
        self.insert(); p=Path(self.tmp.name)/'restored.sqlite3'; p.write_bytes(self.db.backup()); self.assertEqual(len(Archive(p).list()),1)
    def test_removed_segment(self):
        item=self.db.detail(self.insert()); result=compare(item,{'campus_id':self.r['source_bundle']['campus_id'],'segments':[],'revision':2239}); self.assertTrue(all('Ausente' in r['status'] for r in result['segments']))
    def test_division(self):
        item=self.db.detail(self.insert()); sid=item['annotation']['context']['instructions'][0].get('segment_id')
        result=compare(item,{'campus_id':self.r['source_bundle']['campus_id'],'segments':[{'id':'child','parent_segment':sid}]}); self.assertTrue(any(r['children']==['child'] for r in result['segments']))
    def test_other_map_comparison(self):
        with self.assertRaises(ValueError): compare(self.db.detail(self.insert()),{'campus_id':'wrong','segments':[]})
    def test_multipart_explicitly_rejected(self):
        self.r['part_id']='1'
        with self.assertRaisesRegex(ValueError,'divididos'): validate(pack(self.r,self.extra))
    def test_source_version_collision(self):
        self.r['annotations'][0]['location']=None; self.r['annotations'][0]['context'].pop('package_version'); self.extra={}
        self.db.import_zip(pack(self.r),'one.zip'); self.r['source_bundle']['version']='2'; self.r['review_id']='two'
        self.db.import_zip(pack(self.r),'two.zip'); self.assertEqual(len(self.db.list()),2); self.assertTrue(all(i['conflict'] for i in self.db.list()))
    def test_media(self):
        import wave, base64
        sound=io.BytesIO()
        with wave.open(sound,'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\0\0'*800)
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
        self.extra['photos/test.png']=png; self.extra['audio/test.wav']=sound.getvalue()
        a=self.r['annotations'][0]; a['photo_refs']=[{'id':'test-photo','availability':'included','path':'photos/test.png','sha256':sha(png)}]
        a['audio_refs']=[{'id':'test-audio','availability':'included','path':'audio/test.wav','sha256':sha(sound.getvalue()),'text':'Teste sintético','text_hash':sha('Teste sintético'.encode())}]
        self.raw=pack(self.r,self.extra); key=self.insert(); self.assertEqual(self.db.media(key,'photos/test.png'),png); self.assertEqual(self.db.media(key,'audio/test.wav'),sound.getvalue())
        with self.assertRaises(ValueError): self.db.media(key,'review.json')
    def test_omitted_audio(self):
        self.r['annotations'][0]['audio_refs']=[{'id':'missing','availability':'omitted','reason':'Não incluído pelo autor','text':'Original','text_hash':sha(b'Original')}]
        validate(pack(self.r,self.extra))

if __name__=='__main__': unittest.main()
