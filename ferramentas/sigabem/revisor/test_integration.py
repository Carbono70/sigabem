import copy
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from core import Archive, validate, unpack, dump, sha
from test_core import example

def app_pack(r, extras):
    files={**extras,'review.json':dump(r).encode()}; buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        index=[]
        for path,b in files.items():
            mime='image/gif' if path.endswith('.gif') else 'image/png' if path.endswith('.png') else 'application/json' if path.endswith('.json') else 'text/plain'
            index.append({'path':path,'bytes':len(b),'mime':mime,'sha256':sha(b)}); z.writestr(path,b)
        z.writestr('integridade.json',dump({'schema_version':1,'files':index}))
    return buf.getvalue()

def modern(buildings=False):
    r,extras=example(); r['annotations'][0]['category']='poi_condition'
    s=json.loads(extras['review/schemes/a-b.json'])
    if buildings:
        outer=[[.1,.1],[.2,.1],[.2,.2],[.1,.2],[.1,.1]]
        hole=[[.12,.12],[.18,.12],[.18,.18],[.12,.18],[.12,.12]]
        s['building_context_version']=1
        s['buildings']=[{'building_id':'synthetic-building','name':'Prédio sintético com pátio','original_geometry':{'type':'Polygon','coordinates':[outer,hole]},'normalized_polygons':[[outer,hole]]}]
    b=dump(s).encode(); h=sha(b); p='review/'+h+'.json'
    refs=[{'scheme_id':s['scheme_id'],'scheme_version':s['scheme_version'],'sha256':h,'path':p}]
    r['resources']={'schemes':refs,'audio':[]};r['limitations']=['Dados sintéticos; autoria não verificada.']
    a=r['annotations'][0];a['location']['scheme_sha256']=h
    a['location']['grid']={k:s['grid'][k] for k in ('columns','rows','fixed')}
    a['context']['scheme']={'scheme_id':s['scheme_id'],'scheme_version':s['scheme_version'],'scheme_sha256':h,'path':p}
    # GIF89a fixture is synthetic; signature validation is not image decoding.
    gif=bytes.fromhex('47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b')
    a['photo_refs']=[{'id':'photo','path':'photos/one.gif','mime':'image/gif','bytes':len(gif),'sha256':sha(gif),'name':'sintetica.gif'}]
    return r,{p:b,'review/index.json':dump({'schema_version':1,'schemes':refs}).encode(),'photos/one.gif':gif,'relatorio.txt':b'SINTETICO'}

class Integration(unittest.TestCase):
    def setUp(self): self.temp=tempfile.TemporaryDirectory();self.db=Archive(Path(self.temp.name)/'db.sqlite3')
    def tearDown(self): self.temp.cleanup()
    def test_real_app_export(self):
        p=Path(__file__).parent/'examples/APP-EXPORT-SINTETICO.zip'
        self.db.import_zip(p.read_bytes(),'app.zip'); item=self.db.detail(self.db.list()[0]['key'])
        self.assertTrue(item['schemes']);self.assertTrue(item['annotation']['photo_refs']);self.assertTrue(item['audio_presentation'])
    def test_photo_path_does_not_change_identity(self):
        r,extra=modern();self.db.import_zip(app_pack(r,extra),'a.zip');key=self.db.list()[0]['key']
        self.db.save(key,{'status':'em análise','target':'mapa','reviewer':'Teste','reason':'Conferir'})
        r['review_id']='new';extra['photos/new.gif']=extra.pop('photos/one.gif');r['annotations'][0]['photo_refs'][0]['path']='photos/new.gif'
        result=self.db.import_zip(app_pack(r,extra),'b.zip');self.assertEqual(result['duplicates'],1);self.assertEqual(len(self.db.list()),1)
        self.assertEqual(self.db.detail(key)['decision']['status'],'em análise');self.assertEqual(len(self.db.detail(key)['provenance']),2)
    def test_edit_conflicts(self):
        r,e=modern();self.db.import_zip(app_pack(r,e),'a.zip');r['review_id']='new';r['annotations'][0]['description']='Relato editado'
        self.db.import_zip(app_pack(r,e),'b.zip');self.assertTrue(all(i['conflict'] for i in self.db.list()));self.assertEqual(len(self.db.list()),2)
    def test_null_legacy(self):
        r,e=modern();r['session_id']=None
        for k in ('campus_id','source_revision','sha256'):r['source_bundle'][k]=None
        validate(app_pack(r,e));self.db.import_zip(app_pack(r,e),'legacy.zip')
    def test_context_null_wins_over_aggregate(self):
        r,e=modern();a=r['annotations'][0];a['context']['source_sha256']=None
        self.db.import_zip(app_pack(r,e),'a.zip');r['source_bundle']['sha256']=None;r['review_id']='other'
        self.assertEqual(self.db.import_zip(app_pack(r,e),'b.zip')['duplicates'],1)
    def test_building_holes(self):
        r,e=modern(True);_,_,schemes=validate(app_pack(r,e));self.assertEqual(len(schemes[0]['data']['buildings'][0]['normalized_polygons'][0]),2)
    def test_invalid_building(self):
        r,e=modern(True);p=r['resources']['schemes'][0]['path'];s=json.loads(e[p]);s['buildings'][0]['normalized_polygons'][0][1]=[[2,2]]
        # Keep hashes/references consistent to reach geometric validation.
        e[p]=dump(s).encode();h=sha(e[p]);r['resources']['schemes'][0]['sha256']=h;r['annotations'][0]['location']['scheme_sha256']=h;r['annotations'][0]['context']['scheme']['scheme_sha256']=h
        e['review/index.json']=dump({'schema_version':1,'schemes':r['resources']['schemes']}).encode()
        with self.assertRaisesRegex(ValueError,'Anel'):validate(app_pack(r,e))
    def test_context_scheme_without_location(self):
        r,e=modern();r['annotations'][0]['location']=None;validate(app_pack(r,e))
    def test_index_mismatch(self):
        r,e=modern();e['review/index.json']=dump({'schema_version':1,'schemes':[]}).encode()
        with self.assertRaisesRegex(ValueError,'Índice'):validate(app_pack(r,e))
    def test_missing_photo(self):
        r,e=modern();e.pop('photos/one.gif')
        with self.assertRaises(ValueError):validate(app_pack(r,e))
    def test_same_id_version_multiple_hashes(self):
        r,e=modern();ref=copy.deepcopy(r['resources']['schemes'][0]);s=json.loads(e[ref['path']]);s['description']['notes']='Segundo snapshot';b=dump(s).encode();h=sha(b);ref.update(path='review/'+h+'.json',sha256=h);e[ref['path']]=b;r['resources']['schemes'].append(ref);e['review/index.json']=dump({'schema_version':1,'schemes':r['resources']['schemes']}).encode();validate(app_pack(r,e))
    def test_legacy_map_error_and_pointer(self):
        r,e=modern();a=r['annotations'][0];a['category']='map_error';a['location'].update(method='pointer',position_normalized=[.3,.4],uncertainty={'kind':'approximate_point'})
        self.db.import_zip(app_pack(r,e),'legacy.zip');saved=self.db.list()[0]['annotation'];self.assertEqual(saved['category'],'map_error');self.assertEqual(saved['location']['method'],'pointer')
    def test_sender_provenance_and_export(self):
        r,e=modern();original=copy.deepcopy(r['annotations'][0])
        for n,name in enumerate(['José da Silva','Maria <teste>']):
            r['review_id']='sender-'+str(n);r['author']={'display_name':name,'verification':'declared/unverified','role':'sender'}
            result=self.db.import_zip(app_pack(r,e),'nome-no-arquivo-nao-e-autor.zip')
            self.assertEqual(result['new'],int(n==0));self.assertEqual(result['conflicts'],0)
        item=self.db.detail(self.db.list()[0]['key'])
        self.assertEqual(item['annotation'],original);self.assertEqual([p['author']['display_name'] for p in item['provenance']],['José da Silva','Maria <teste>'])
        with zipfile.ZipFile(io.BytesIO(self.db.export([item['key']]))) as z:
            report=z.read('relatorio.txt').decode();self.assertIn('José da Silva',report);self.assertIn('Maria <teste>',report);self.assertIn('não comprova autoria original',report)
            decision=json.loads(z.read('decisoes.json'));self.assertEqual(len(decision['items'][0]['provenance']),2)
    def test_sender_missing_not_inferred(self):
        r,e=modern();self.db.import_zip(app_pack(r,e),'sigabem-anotacoes-NomeNoArquivo.zip')
        item=self.db.detail(self.db.list()[0]['key']);self.assertIsNone(item['provenance'][0]['author'])
    def test_sender_invalid_rejected_atomically(self):
        r,e=modern()
        invalid=[None,{}, {'display_name':'Ana','verification':'verified','role':'sender'}, {'display_name':'Ana','verification':'declared/unverified','role':'author'}]
        for name in ['', '   ', 'a'*81, 'Jose\u0301', 'Ana\nSilva','Ana\u202eSilva','Ana\u200bSilva']:
            invalid.append({'display_name':name,'verification':'declared/unverified','role':'sender'})
        invalid.append({'display_name':'Ana','verification':'declared/unverified','role':'sender','email':'private@example.invalid'})
        for value in invalid:
            with self.subTest(author=value):
                r['author']=value
                with self.assertRaises(ValueError):self.db.import_zip(app_pack(r,e),'invalid.zip')
        self.assertEqual(self.db.list(),[])
    def test_sender_eighty_characters(self):
        r,e=modern();r['author']={'display_name':'Á'*80,'verification':'declared/unverified','role':'sender'};validate(app_pack(r,e))

if __name__=='__main__':unittest.main()
