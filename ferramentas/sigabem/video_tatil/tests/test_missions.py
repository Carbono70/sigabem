"""Contract and real Map API integration, exclusively in temporary data stores."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
import zipfile
from http.server import ThreadingHTTPServer
from PIL import Image
from mission_exchange import encode, decode, pack, unpack, digest, uid, now
from tatil.missions import MissionStore
from tatil.mission_rules import assess
from tatil.map_bridge import MapBridge
from tatil.server import AppState, Handler

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location('map_app_for_tests',ROOT/'server.py')
map_app=importlib.util.module_from_spec(spec);spec.loader.exec_module(map_app)

def photo():
    b=io.BytesIO();Image.new('RGB',(20,20),'yellow').save(b,'PNG');return b.getvalue()

def seed_map(root):
    store=map_app.Store(root)
    store.operate(dict(id=uid(),changes=[dict(id='segment-demo',kind='feature',layer_id='rotas',expected_rev=0,data=dict(type='route',number=260,number_namespace='route',piso_tatil=True,caminho=True,estado='Não avaliado',geometry=dict(type='LineString',coordinates=[[-43.126,-22.900],[-43.126,-22.8995]])))]))
    return store

def prepare(store,geo):
    b=store.import_map(encode(geo))
    m=store.save_mission(dict(base_id=b['id'],title='DEMONSTRAÇÃO — vistoria tátil',campaign='Teste do contrato',operator=dict(id='agent-demo',name='Agente de demonstração'),segment_ids=['segment-demo'],checks=['inventory','condition','width','obstacles','lrv','special'],tile_cm=25,contexts={'segment-demo':dict(start_description='Marco A de demonstração',end_description='Marco B de demonstração',direction='A-B',context='Dados sintéticos, sem vistoria real.')}))
    mission_zip=store.export_mission(m['id']);m=store.detail('mission',m['id'])
    return b,m,mission_zip

def evidence(m,**changes):
    e=dict(id=uid(),mission_id=m['id'],mission_revision=m['revision'],segment_id=m['segments'][0]['id'],segment_rev=m['segments'][0]['rev'],operator_id=m['operator']['id'],captured_at=now(),coverage='full',direction='A-B',answers=dict(installation='plates',wetness='dry',obstacles='yes',obstacle_context='circulation'),measurements=dict(directional_width=dict(value=30,uncertainty=0.5,unit='cm',method='tape')),counts=dict(direcional=179,alerta=8,indeterminado=0),note='Evidência sintética para verificar o contrato.',media=[dict(id='photo-start',kind='start_photo',file='media/inicio.png'),dict(id='photo-end',kind='end_photo',file='media/fim.png')],occurrences=[dict(description='Ocorrência de demonstração',first_block=20,last_block=21,media_id='photo-start')])
    e.update(changes);return e

def result_zip(m,e,files=None):
    return pack(m['project_id'],'results','tactile',{'results.json':encode(dict(executions=[e])),'media/inicio.png':photo(),'media/fim.png':photo(),**(files or {})})

def approval(e,**changes):
    r=dict(revision=e['revision'],decision='approved',coordinator='Coordenador de teste',note='Conferência feita em dados sintéticos.',counts=e['evidence'].get('counts'),changes={'tactile_block_count':187,'estado':'Regular'})
    r.update(changes);return r

class ExchangeTests(unittest.TestCase):
    def test_roundtrip_and_tamper(self):
        raw=pack('project','results','tactile',{'results.json':b'{}'})
        manifest,files=unpack(raw);self.assertEqual(files,{'results.json':b'{}'})
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            z.writestr('manifest.json',encode(manifest));z.writestr('results.json',b'{"changed":true}')
        with self.assertRaisesRegex(ValueError,'danificado'):unpack(out.getvalue())
    def test_paths_and_json(self):
        for path in ('../a','/etc/a','C:/a','media/../a','a\\b','a//b'):
            with self.subTest(path=path),self.assertRaises(ValueError):pack('p','results','tactile',{path:b'a'})
        for raw in ('{"id":1,"id":2}','{"n":NaN}'):
            with self.assertRaises(ValueError):decode(raw)
    def test_duplicate_names_and_legacy(self):
        raw=pack('p','results','tactile',{'results.json':b'{}'});manifest,_=unpack(raw);manifest['schema_version']=1
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:z.writestr('manifest.json',encode(manifest));z.writestr('results.json',b'{}')
        with self.assertRaisesRegex(ValueError,'v2'):unpack(out.getvalue())

class MissionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.map=seed_map(self.root/'map');self.store=MissionStore(self.root/'missions')
        self.base,self.m,self.mzip=prepare(self.store,self.map.geojson())
        self.e=evidence(self.m);self.raw=result_zip(self.m,self.e)
    def received(self):
        self.store.receive(self.raw,False);return self.store.detail('execution',self.e['id'])
    def approved(self):
        e=self.received();return self.store.review(e['id'],approval(e))
    def test_freeze_duplicate_snapshot(self):
        self.assertEqual(self.store.import_map(encode(self.map.geojson()))['id'],self.base['id'])
        req=dict(id=self.m['id'],revision=self.m['revision'],base_id=self.base['id'])
        with self.assertRaisesRegex(ValueError,'imutável'):self.store.save_mission(req)
        cloned=self.store.duplicate_mission(self.m['id']);self.assertEqual(cloned['status'],'draft');self.assertNotEqual(cloned['id'],self.m['id'])
        man,files=unpack(self.mzip);self.assertEqual(man['kind'],'missions');self.assertEqual(decode(files['missions.json'])[0]['segments'][0]['rev'],1)
    def test_map_namespaced_ids_are_preserved(self):
        geo=self.map.geojson();f=next(x for x in geo['features'] if x['id']=='segment-demo')
        f['id']='route/segment-demo';f['properties']['_gragoata']['id']=f['id']
        base=self.store.import_map(encode(geo));self.assertEqual(base['segments'][0]['id'],'route/segment-demo')
    def test_preview_is_readonly_receive_is_idempotent(self):
        preview=self.store.receive(self.raw);self.assertEqual(preview['new'],1);self.assertEqual(self.store.summary()['executions'],[])
        self.received();self.assertEqual(self.store.receive(self.raw,False)['duplicates'],1)
        self.assertEqual(len(self.store.summary()['executions']),1)
    def test_atomic_reject_and_identity_collision(self):
        bad=copy.deepcopy(self.e);bad.update(id=uid(),segment_rev=99)
        _,files=unpack(self.raw);files['results.json']=encode(dict(executions=[self.e,bad]))
        with self.assertRaises(ValueError):self.store.receive(pack(self.m['project_id'],'results','tactile',files),False)
        self.assertFalse(self.store.summary()['executions']);self.assertFalse(list(self.store.media.iterdir()))
        self.received();changed={**self.e,'note':'Mudou'}
        with self.assertRaisesRegex(ValueError,'Identificador reutilizado'):self.store.receive(result_zip(self.m,changed),False)
    def test_foreign_project_and_operator_rejected(self):
        man,files=unpack(self.raw)
        with self.assertRaisesRegex(ValueError,'Projeto'):self.store.receive(pack('another','results','tactile',files),False)
        with self.assertRaisesRegex(ValueError,'Agente'):self.store.receive(result_zip(self.m,{**self.e,'operator_id':'other'}),False)
    def test_review_audit_and_concurrency(self):
        e=self.received();before=copy.deepcopy(e['evidence']);approved=self.store.review(e['id'],approval(e))
        self.assertEqual(approved['evidence'],before);self.assertIsNone(approved['integration'])
        with self.assertRaises(RuntimeError):self.store.review(e['id'],approval(e))
        reopened=self.store.review(e['id'],approval(approved,decision='pending',changes={}))
        self.assertEqual(len(reopened['reviews']),2);self.assertEqual(reopened['reviews'][0]['decision'],'approved')
        with self.assertRaises(ValueError):self.store.approved_payload(e['id'])
    def test_partial_never_total(self):
        e={**self.e,'coverage':'partial'};self.store.receive(result_zip(self.m,e),False);current=self.store.detail('execution',e['id'])
        with self.assertRaisesRegex(ValueError,'parcial'):self.store.review(e['id'],approval(current))
        with self.assertRaisesRegex(ValueError,'parcial'):self.store.review(e['id'],approval(current,changes={'piso_tatil':False}))
    def test_superseded_cannot_integrate(self):
        approved=self.approved();new={**self.e,'id':uid(),'supersedes_id':self.e['id'],'note':'Nova coleta'}
        self.store.receive(result_zip(self.m,new),False)
        with self.assertRaisesRegex(ValueError,'substituída'):self.store.approved_payload(approved['id'])
        self.assertEqual(self.store.detail('execution',new['id'])['decision'],'pending')
    def test_measurements_not_inferred_from_photo(self):
        m={'checks':['width','obstacles','lrv']};e=dict(answers={'installation':'plates','obstacles':'yes','wetness':'dry'},measurements={})
        e['measurements']['directional_width']=dict(value=30,uncertainty=1,unit='cm',method='photo')
        self.assertEqual(assess(e,m)[0]['status'],'inconclusive')
        e['measurements']['directional_width']['method']='tape';self.assertEqual(assess(e,m)[0]['status'],'pass')
        e['measurements']['directional_width']['value']=25;self.assertEqual(assess(e,m)[0]['status'],'inconclusive')
        e['measurements']['directional_width']['value']=23;self.assertEqual(assess(e,m)[0]['status'],'fail')
        e['measurements']['obstacle_distance']=dict(value=65,uncertainty=1,unit='cm',method='tape');self.assertEqual(assess(e,m)[1]['status'],'inconclusive')
        e['answers']['obstacle_context']='circulation';self.assertEqual(assess(e,m)[1]['status'],'pass')
        e['measurements']['lrv_difference']=dict(value=40,uncertainty=1,unit='points',method='photo');self.assertEqual(assess(e,m)[2]['status'],'inconclusive')
    def test_analysis_bound_to_original_video(self):
        e=copy.deepcopy(self.e);e['media'].append(dict(id='video',kind='video',file='media/video.mp4'))
        self.store.receive(result_zip(self.m,e,{'media/video.mp4':b'test-video-fixture'}),False)
        r=dict(video={'sha256':'bad'},run_id='example',counts=e['counts'],algorithm='test')
        with self.assertRaisesRegex(ValueError,'não corresponde'):self.store.attach_analysis(e['id'],'video',r)
        r['video']['sha256']=digest(b'test-video-fixture');updated=self.store.attach_analysis(e['id'],'video',r)
        self.assertEqual(updated['analyses'][0]['counts']['direcional'],179)
    def bridge(self):
        http=ThreadingHTTPServer(('127.0.0.1',0),map_app.Handler);http.store=self.map;http.token='test-token'
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        def close():http.shutdown();http.server_close();thread.join()
        self.addCleanup(close)
        return MapBridge(f'http://127.0.0.1:{http.server_port}')
    def test_real_map_api_approval_integration_retry_undo(self):
        bridge=self.bridge();e=self.received();initial=self.map.state()['project']['revision']
        with self.assertRaisesRegex(ValueError,'Aprovação'):bridge.preview(self.store,e['id'])
        self.store.review(e['id'],approval(e));plan=bridge.preview(self.store,e['id'])
        self.assertEqual(self.map.state()['project']['revision'],initial)
        with self.assertRaisesRegex(ValueError,'Confirme'):bridge.integrate(self.store,e['id'],{'fingerprint':plan['fingerprint']})
        integrated=bridge.integrate(self.store,e['id'],dict(fingerprint=plan['fingerprint'],confirm=True))
        state=self.map.state();segment=next(x for x in state['entities'] if x['id']=='segment-demo')
        self.assertEqual(segment['data']['tactile_block_count'],187);self.assertEqual(segment['data']['estado'],'Regular')
        self.assertEqual(segment['data']['geometry'],self.m['segments'][0]['geometry']);self.assertNotIn('measured_length_m',segment['data'])
        self.assertEqual(len([x for x in state['entities'] if x['kind']=='source']),1)
        bridge.integrate(self.store,e['id'],{});self.assertEqual(self.map.state()['project']['revision'],initial+1)
        with self.assertRaises(ValueError):self.store.review(e['id'],approval(integrated))
        self.map.undo(dict(operation_id=integrated['integration']['operation_id']))
        with self.assertRaisesRegex(ValueError,'desfeita'):bridge.preview(self.store,e['id'])
    def test_segment_conflict_preserves_map(self):
        bridge=self.bridge();e=self.approved()
        current=next(x for x in self.map.state()['entities'] if x['id']=='segment-demo')
        self.map.operate(dict(id=uid(),changes=[dict(id=current['id'],expected_rev=current['rev'],data={**current['data'],'observacoes':'Edição concorrente'})]))
        revision=self.map.state()['project']['revision']
        with self.assertRaisesRegex(ValueError,'mudou'):bridge.preview(self.store,e['id'])
        self.assertEqual(self.map.state()['project']['revision'],revision)
    def test_approved_package_contains_evidence(self):
        e=self.approved();manifest,files=unpack(self.store.review_package(e['id']))
        self.assertEqual(manifest['kind'],'review');self.assertEqual(files['media/inicio.png'],photo())
        self.assertEqual(decode(files['review.json'])['review']['evidence_hash'],e['evidence_hash'])

class WebTests(unittest.TestCase):
    def test_local_http_security_and_range(self):
        with tempfile.TemporaryDirectory() as temp:
            state=AppState(temp);http=ThreadingHTTPServer(('127.0.0.1',0),Handler);http.state=state
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();url=f'http://127.0.0.1:{http.server_port}'
            try:
                with urllib.request.urlopen(url+'/missions') as response:self.assertIn(b'Vistoria',response.read())
                with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(urllib.request.Request(url+'/api/missions/mission',data=b'{}'))
                self.assertEqual(err.exception.code,403)
                with urllib.request.urlopen(urllib.request.Request(url+'/missions.js',headers={'Range':'bytes=0-20'})) as r:self.assertEqual(r.status,206);self.assertEqual(len(r.read()),21)
                with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(urllib.request.Request(url+'/missions.js',headers={'Range':'bytes=9000000-'}))
                self.assertEqual(err.exception.code,416)
            finally:http.shutdown();http.server_close();thread.join();state.pool.shutdown()

if __name__=='__main__':unittest.main()
