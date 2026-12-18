import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
import threading
import urllib.request
import urllib.error

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.editor_library import EditorLibrary, configured_editor_directory, file_sha256
from novo_empacotador.config import ConfigurationError
from novo_empacotador.workspace import Workspace, resolve_selection
from novo_empacotador.contract import validate_candidate
from test_workspace import CONFIG
from novo_empacotador.server import make_server


@contextmanager
def connection(path):
    conn=sqlite3.connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def create_editor(directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True);(directory/'backups').mkdir()
    db=directory/'project.sqlite3'
    conn=sqlite3.connect(db)
    conn.executescript('''CREATE TABLE project(id TEXT,name TEXT,revision INTEGER,schema_version INTEGER);
      CREATE TABLE entities(id TEXT PRIMARY KEY,kind TEXT,rev INTEGER,deleted INTEGER,data TEXT);
      CREATE TABLE backups(id TEXT PRIMARY KEY,at TEXT,reason TEXT,path TEXT,checksum TEXT,revision INTEGER,status TEXT);
      CREATE TABLE media(hash TEXT PRIMARY KEY,mime TEXT,size INTEGER);
    ''')
    conn.execute('INSERT INTO project VALUES(?,?,?,?)',('synthetic-editor','Mapa nativo sintético',1,1))
    def row(id,kind,data,deleted=0):conn.execute('INSERT INTO entities VALUES(?,?,?,?,?)',(id,kind,1,deleted,json.dumps(data)))
    row('o','node',{'coordinate':[0,0]});row('d','node',{'coordinate':[.001,0]})
    row('path','feature',{'type':'route','nodeA':'o','nodeB':'d','rua':False,'caminho':True,'length_m':10,
        'geometry':{'type':'LineString','coordinates':[[0,0],[.001,0]]},'piso_tatil':True,'escada':False,'rampa':False,
        'vehicle_crossing':False,'vehicle_shared_circulation':False,'directions':['forward','reverse']})
    base={'type':'locality_record','schema_version':1,'review_status':'confirmed','operational_status':'active','destination_selection':'included'}
    row('building','source',{**base,'name':'Edificação de teste','locality_type':'building','unit_selection_required':True,'destination_selection':'excluded'})
    for name in ['unit1','unit2']:
        row(name,'source',{**base,'name':'Unidade '+name,'locality_type':'unit_establishment','building_locality_id':'building'})
    row('other','source',{**base,'name':'Outra localidade','locality_type':'area'})
    for id,node in [('access','o'),('target','d')]:
        row(id,'feature',{'type':'poi','name':'Acesso '+id,'geometry':{'type':'Point','coordinates':[0,0] if node=='o' else [.001,0]},
             'poi_origin':True,'poi_destination':True,'navigation_node_id':node,'navigation_enabled':'enabled','access_availability':'available'})
    for id,src,dest,mode in [('building-service','access','building','direct'),('unit1-service','access','unit1','building_access'),
                              ('unit2-service','access','unit2','building_access'),('other-service','target','other','direct')]:
        row(id,'relation',{'type':'access_service','from':src,'to':dest,'mode':mode,'review_status':'confirmed',**({'via_building_id':'building'} if mode=='building_access' else {})})
    row('navigation-text','source',{'type':'navigation_text','record':{'id':'native-arrival','text':'Texto territorial de teste.','target_id':'unit1','purpose':'arrival_guidance','review_status':'pending'}})
    row('photo','photo',{'name':'Foto de teste','media_hash':'a'*64,'geometry':{'type':'Point','coordinates':[0,0]}})
    row('map-info','source',{'type':'map_metadata','description':'Descrição original','cover_photo_id':'photo'})
    row('removed','source',{'type':'locality_record','name':'Excluída'},1)
    conn.execute('INSERT INTO media VALUES(?,?,?)',('a'*64,'image/jpeg',3));conn.commit()
    backup=directory/'backups/r1.sqlite3'
    target=sqlite3.connect(backup);conn.backup(target);target.close()
    conn.execute('INSERT INTO backups VALUES(?,?,?,?,?,?,?)',('saved-r1','2026-11-19','Versão sintética salva','r1.sqlite3',file_sha256(backup),1,'verificado'))
    conn.execute('UPDATE project SET revision=2');conn.commit();conn.close()
    return db


class EditorFixture:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.db=create_editor(self.root/'editor');self.lib=EditorLibrary(self.root/'editor')
    def tearDown(self):self.tmp.cleanup()
    def mutate(self,sql,args=()):
        with connection(self.db) as conn:conn.execute(sql,args)


class EditorLibraryTests(EditorFixture,unittest.TestCase):
    def test_lists_current_and_registered_verified_history(self):
        rows=self.lib.versions()['versions']
        self.assertEqual([(r['id'],r['revision']) for r in rows],[('current',2),('saved-r1',1)])
    def test_native_contents_media_metadata_texts_and_tombstones_preserved(self):
        snap=self.lib.import_snapshot('current',2)
        self.assertEqual(snap['segments'][0]['id'],'path')
        self.assertEqual(snap['pois'][0]['id'],'access')
        records={r['id']:r for r in snap['editor_records']}
        self.assertEqual(records['navigation-text']['data']['record']['text'],'Texto territorial de teste.')
        self.assertEqual(records['photo']['data']['media_hash'],'a'*64)
        self.assertEqual(records['removed']['deleted'],1)
        self.assertNotIn('removed',{r['id'] for r in snap['localities']})
        self.assertEqual(snap['media_inventory'][0]['hash'],'a'*64)
        self.assertEqual(len(snap['source_records_sha256']),64)
    def test_shared_access_remains_multi_locality_without_false_single_binding(self):
        point=next(p for p in self.lib.import_snapshot('current',2)['pois'] if p['id']=='access')
        self.assertEqual(point['served_locality_ids'],['building','unit1','unit2'])
        self.assertNotIn('locality_id',point)
    def test_pending_and_invalid_building_services_not_promoted(self):
        with connection(self.db) as conn:
            raw=json.loads(conn.execute("SELECT data FROM entities WHERE id='unit1-service'").fetchone()[0]);raw['review_status']='pending'
            conn.execute("UPDATE entities SET data=? WHERE id='unit1-service'",(json.dumps(raw),))
            raw=json.loads(conn.execute("SELECT data FROM entities WHERE id='unit2-service'").fetchone()[0]);raw['via_building_id']='missing'
            conn.execute("UPDATE entities SET data=? WHERE id='unit2-service'",(json.dumps(raw),))
        snap=self.lib.import_snapshot('current',2);p=next(p for p in snap['pois'] if p['id']=='access')
        self.assertEqual(p['served_locality_ids'],['building'])
        self.assertTrue(any(i['code']=='access_service_not_verified' for i in snap['import_issues']))
    def test_never_snaps_missing_native_endpoint(self):
        with connection(self.db) as conn:
            row=json.loads(conn.execute("SELECT data FROM entities WHERE id='access'").fetchone()[0]);del row['navigation_node_id']
            conn.execute("UPDATE entities SET data=? WHERE id='access'",(json.dumps(row),))
        p=next(p for p in self.lib.import_snapshot('current',2)['pois'] if p['id']=='access')
        self.assertIsNone(p['source_node_id'])
    def test_unknown_navigation_not_promoted_by_legacy_active_flag(self):
        with connection(self.db) as conn:
            row=json.loads(conn.execute("SELECT data FROM entities WHERE id='access'").fetchone()[0]);row.update(navigation_enabled='unknown',active=True)
            conn.execute("UPDATE entities SET data=? WHERE id='access'",(json.dumps(row),))
        p=next(p for p in self.lib.import_snapshot('current',2)['pois'] if p['id']=='access')
        self.assertIsNone(p['active'])
    def test_stale_current_revision_rejected(self):
        self.mutate('UPDATE project SET revision=3')
        with self.assertRaisesRegex(ConfigurationError,'mudou'):self.lib.import_snapshot('current',2)
    def test_historical_checksum_and_path_boundary(self):
        backup=self.root/'editor/backups/r1.sqlite3';backup.write_bytes(backup.read_bytes()+b'tamper')
        with self.assertRaisesRegex(ConfigurationError,'checksum'):self.lib.import_snapshot('saved-r1',1)
        self.mutate("UPDATE backups SET path='../../outside.sqlite3'")
        self.assertFalse(self.lib.versions()['versions'][1]['available'])
        with self.assertRaises(ConfigurationError):self.lib.import_snapshot('saved-r1',1)
    def test_readonly_source_bytes_and_registered_backups_unchanged(self):
        files=[self.db,self.root/'editor/backups/r1.sqlite3'];before=[file_sha256(p) for p in files]
        self.lib.versions();self.lib.import_snapshot('current',2);self.lib.import_snapshot('saved-r1',1)
        with self.lib._connect(self.db) as conn:
            with self.assertRaises(sqlite3.OperationalError):conn.execute('UPDATE project SET revision=999')
        self.assertEqual(before,[file_sha256(p) for p in files])
    def test_hub_path_resolution_has_no_silent_legacy_fallback(self):
        project=self.root/'portable';folder=project/'ferramentas/sigabem/hub';folder.mkdir(parents=True)
        (folder/'config.json').write_text(json.dumps({'data_root':'../../../other-data'}))
        self.assertEqual(configured_editor_directory(project),(project/'other-data/editor').resolve())
        (folder/'config.json').write_text(json.dumps({'data_root':'../../../other-data','paths':{'editor':'../../../chosen-editor'}}))
        self.assertEqual(configured_editor_directory(project),(project/'chosen-editor').resolve())


class NativeSelectionTests(EditorFixture,unittest.TestCase):
    def config(self,ids):return CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids='+json.dumps(ids)+'\n'
    def wait(self,w,key):
        for _ in range(200):
            result=w.job(key)
            if result['status'] not in {'running','queued'}:return result
            time.sleep(.01)
        self.fail('Timeout on synthetic source')
    def test_explicit_units_not_automatically_expanded(self):
        snap=self.lib.import_snapshot('current',2)
        self.assertEqual(resolve_selection(snap,{'selection':{'mode':'explicit','locality_ids':['unit1','other']}}),{'unit1','other'})
        with self.assertRaisesRegex(ConfigurationError,'unidades'):resolve_selection(snap,{'selection':{'mode':'explicit','locality_ids':['building']}})
    def test_multi_service_context_is_checked_and_snapshot_hash_exported(self):
        w=Workspace(self.root/'target');m=w.import_map(self.lib.import_snapshot('current',2));c=w.import_configuration(self.config(['unit1','unit2','other']))
        with self.assertRaisesRegex(ConfigurationError,'mais de uma'):w.start(m['key'],c['key'],[{'origin_id':'access','destination_id':'target'}])
        job=w.start(m['key'],c['key'],[{'origin_id':'access','destination_id':'target','origin_locality_id':'unit1','destination_locality_id':'other'}])
        done=self.wait(w,job['key']);self.assertEqual(done['status'],'completed',done)
        out=w.candidate(done['candidate_key']);self.assertTrue(validate_candidate(out))
        self.assertEqual(out['package']['pairs'][0]['request']['origin_locality_id'],'unit1')
        self.assertEqual(out['package']['map']['source_snapshot_sha256'],m['sha256'])
    def test_shared_access_does_not_invent_internal_path(self):
        w=Workspace(self.root/'target');m=w.import_map(self.lib.import_snapshot('current',2));c=w.import_configuration(self.config(['unit1','unit2']))
        job=w.start(m['key'],c['key'],[{'origin_id':'access','destination_id':'access','origin_locality_id':'unit1','destination_locality_id':'unit2'}])
        done=self.wait(w,job['key']);out=w.candidate(done['candidate_key'])
        self.assertEqual(out['package']['pairs'][0]['availability'],'shared_access_no_traversal')
        self.assertEqual(out['package']['pairs'][0]['routes'],[])
        self.assertEqual(out['preparation_plan'],[])


class EditorHttpTests(EditorFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();self.workspace=Workspace(self.root/'target')
        self.server=make_server(self.workspace,editor_library=self.lib)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();super().tearDown()
    def post(self,path,body):
        return json.load(urllib.request.urlopen(urllib.request.Request(self.url+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})))
    def test_imports_both_native_versions_without_source_writes(self):
        before=file_sha256(self.db)
        versions=json.load(urllib.request.urlopen(self.url+'/api/editor/versions'))
        self.assertEqual(len(versions['versions']),2)
        a=self.post('/api/editor/import',{'version_id':'current','expected_revision':2})
        b=self.post('/api/editor/import',{'version_id':'saved-r1','expected_revision':1})
        self.assertEqual((a['revision'],b['revision']),(2,1))
        self.assertNotIn('snapshot',a)
        view=json.load(urllib.request.urlopen(self.url+'/api/map-view/'+a['key']))
        self.assertTrue(view['view_only'])
        self.assertNotIn('editor_records',view['snapshot'])
        stored=self.workspace.read('maps',a['key'])
        self.assertIn('editor_records',stored['snapshot'])
        self.assertEqual(view['snapshot']['segments'],stored['snapshot']['segments'])
        self.assertEqual(len(self.workspace.catalogue()['maps']),2)
        self.assertEqual(before,file_sha256(self.db))
    def test_stale_revision_and_untrusted_host_do_not_import(self):
        with self.assertRaises(urllib.error.HTTPError) as error:self.post('/api/editor/import',{'version_id':'current','expected_revision':1})
        self.assertEqual(error.exception.code,400)
        self.assertEqual(self.workspace.catalogue()['maps'],[])
        req=urllib.request.Request(self.url+'/api/editor/versions',headers={'Host':'outside.invalid'})
        with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
        self.assertEqual(error.exception.code,403)


if __name__=='__main__':unittest.main()
