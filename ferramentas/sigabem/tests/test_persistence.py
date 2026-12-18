import copy
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store, Problem, uid, dumps, sha, geometry_check

A=[-43.132,-22.899]
B=[-43.1318,-22.899]

class Persistence(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.s=Store(self.root/'one')
    def tearDown(self):self.temp.cleanup()
    def op(self,changes,**kw):return self.s.operate({'id':uid(),'description':'Teste','session':'test','changes':changes,**kw})
    def route(self,**kw):
        d={'type':'route','geometry':{'type':'LineString','coordinates':[A,B]},'caminho':True,'piso_tatil':True,'acessivel':True,'status':'proposto pela coordenação','style':{'color':'#168b75','width':3},**kw}
        return {'id':uid(),'kind':'feature','layer_id':'rotas','expected_rev':0,'data':d}
    def entity(self,id,store=None):return next(e for e in (store or self.s).state(True)['entities'] if e['id']==id)
    def edit(self,e,**updates):return {**e,'expected_rev':e['rev'],'data':{**copy.deepcopy(e['data']),**updates}}
    def test_01_persist_reopen(self):
        c=self.route();self.op([c]);other=Store(self.root/'one');e=self.entity(c['id'],other);self.assertEqual(e['data']['geometry']['coordinates'],[A,B]);self.assertEqual(e['rev'],1)
    def test_02_transaction_atomic_rollback(self):
        good=self.route();bad=self.route(geometry={'type':'LineString','coordinates':[[900,900],B]})
        with self.assertRaises(Problem):self.op([good,bad])
        self.assertEqual(self.s.state()['project']['revision'],0);self.assertFalse(any(e['id']==good['id'] for e in self.s.state()['entities']))
        self.assertEqual(self.op([self.route()])['entities'][0]['data']['number'],1)
    def test_03_conflict_preserves_versions(self):
        c=self.route();self.op([c]);base=self.entity(c['id']);self.op([self.edit(base,observacoes='aba A')]);proposal=self.edit(base,observacoes='aba B')
        with self.assertRaises(Problem) as caught:self.op([proposal])
        self.assertEqual(caught.exception.status,409);self.assertEqual(self.entity(c['id'])['data']['observacoes'],'aba A')
        with self.s.connect() as db:
            conflict=db.execute('SELECT * FROM conflicts').fetchone();self.assertIn('aba B',conflict['operation']);self.assertIn('aba A',conflict['current'])
    def test_04_concurrent_sessions_one_winner(self):
        c=self.route();self.op([c]);e=self.entity(c['id']);out=[];barrier=threading.Barrier(2)
        def writer(i):
            barrier.wait()
            try:self.op([self.edit(e,observacoes=str(i))]);out.append('saved')
            except Problem as p:out.append(p.status)
        threads=[threading.Thread(target=writer,args=(i,)) for i in [1,2]]
        [t.start() for t in threads];[t.join() for t in threads];self.assertCountEqual(out,['saved',409])
    def test_05_idempotent_retry(self):
        op={'id':uid(),'changes':[self.route()]};a=self.s.operate(op);b=self.s.operate(op);self.assertTrue(b['duplicate']);self.assertEqual(a['revision'],b['revision']);self.assertEqual(len(self.s.history()),1)
    def test_06_trash_undo_redo_same_uuid(self):
        c=self.route();created=self.op([c]);e=self.entity(c['id']);deleted=self.op([{**e,'expected_rev':e['rev'],'deleted':True}]);self.assertTrue(self.entity(c['id'])['deleted'])
        undone=self.s.undo({'operation_id':deleted['operation_id']});self.assertFalse(self.entity(c['id'])['deleted']);self.s.undo({'operation_id':undone['operation_id']});self.assertTrue(self.entity(c['id'])['deleted'])
    def test_07_multiple_undo_sequence(self):
        c=self.route();first=self.op([c]);e=self.entity(c['id']);second=self.op([self.edit(e,observacoes='edited')]);self.s.undo({'operation_id':second['operation_id']});self.s.undo({'operation_id':first['operation_id']});self.assertTrue(self.entity(c['id'])['deleted'])
    def test_08_snapshot_clean_restore_and_revision(self):
        c=self.route();self.op([c]);backup=self.s.backup('test');self.s.restore_test(backup);e=self.entity(c['id']);self.op([self.edit(e,observacoes='later')]);before=self.s.state()['project']['revision'];history=len(self.s.history());preview=self.s.restore_preview(backup['id']);self.s.restore({'backup_id':backup['id'],'expected_revision':preview['revision']});self.assertGreater(self.s.state()['project']['revision'],before);self.assertEqual(len(self.s.history()),history+1);self.assertNotIn('observacoes',self.entity(c['id'])['data'])
        dest=sqlite3.connect(self.root/'clean.sqlite3');src=sqlite3.connect(self.s.backup_dir/backup['path']);src.backup(dest);self.assertEqual(dest.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(dest.execute("SELECT count(*) FROM entities WHERE kind='feature'").fetchone()[0],1);dest.close();src.close()
    def test_09_checksum_tamper_detected(self):
        b=self.s.backup();p=self.s.backup_dir/b['path'];data=p.read_bytes();p.write_bytes(data+b'tampered')
        with self.assertRaises(Problem):self.s.snapshot_entities(b['id'])
    def test_10_backup_media_integrity(self):
        m=self.s.save_media(b'original bytes','a.jpg');self.s.backup();(self.s.media/m['hash']).write_bytes(b'corrupt')
        with self.assertRaises(Problem):self.s.backup()
    def test_11_portable_roundtrip_relations_styles_media(self):
        route=self.route();media=self.s.save_media(b'photo-original','image.jpg');photo={'id':uid(),'kind':'photo','layer_id':'fotos-campo','data':{'type':'photo','geometry':{'type':'Point','coordinates':A},'media_hash':media['hash'],'feature_id':route['id'],'position_fraction':.25}};label={'id':uid(),'kind':'label','layer_id':'edificacoes-legendas','data':{'text':'Acesso','geometry':{'type':'Point','coordinates':B},'feature_id':route['id'],'italic':True,'color':'#174EA6'}};self.op([route,photo,label]);raw=self.s.portable();other=Store(self.root/'two');plan,_,_=other.import_plan(raw,'full.zip');other.import_apply(raw,{'filename':'full.zip','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
        for id in [route['id'],photo['id'],label['id']]:self.assertEqual(self.entity(id)['data'],self.entity(id,other)['data'])
        self.assertEqual((other.media/media['hash']).read_bytes(),b'photo-original')
    def test_12_geojson_roundtrip(self):
        c=self.route();self.op([c]);raw=dumps(self.s.geojson()).encode();other=Store(self.root/'two');plan,_,_=other.import_plan(raw,'routes.geojson');other.import_apply(raw,{'filename':'routes.geojson','expected_revision':0,'checksum':plan['checksum'],'confirm_collisions':True});self.assertEqual(self.entity(c['id'])['data'],self.entity(c['id'],other)['data'])
    def test_13_route_views_no_duplicates(self):
        c=self.route();self.op([c]);self.assertEqual(len(self.s.geojson()['features']),1);self.assertEqual(len(self.s.geojson('rotas-tatil')['features']),1);self.assertEqual(len(self.s.geojson('rotas-acessivel')['features']),1);self.assertEqual(self.s.geojson('rotas-tatil')['features'][0]['id'],self.s.geojson('rotas-acessivel')['features'][0]['id'])
    def test_14_topology_requires_atomic_connected_move(self):
        node={'id':uid(),'kind':'node','data':{'coordinate':A}};a=self.route(nodeA=node['id']);b=self.route(nodeA=node['id']);self.op([node,a,b]);n=self.entity(node['id']);new=[A[0]+.0001,A[1]]
        self.op([self.edit(n,coordinate=new)])
        self.assertEqual(self.entity(a['id'])['data']['geometry']['coordinates'][0],new)
        self.assertEqual(self.entity(b['id'])['data']['geometry']['coordinates'][0],new)
        n=self.entity(node['id'])
        changes=[self.edit(n,coordinate=new)]
        for item in [a,b]:
            e=self.entity(item['id']);d=copy.deepcopy(e['data']);d['geometry']['coordinates'][0]=new;changes.append({**e,'expected_rev':e['rev'],'data':d})
        self.op(changes);self.assertEqual(self.entity(a['id'])['data']['geometry']['coordinates'][0],new)
    def test_15_geometry_coincidence_no_topology(self):
        a=self.route();b=self.route();self.op([a,b]);e=self.entity(a['id']);self.assertNotIn('nodeA',e['data']);self.assertNotIn('nodeA',self.entity(b['id'])['data'])
    def test_16_validated_warning_new_revision(self):
        c=self.route(status='validado');self.op([c]);e=self.entity(c['id'])
        with self.assertRaises(Problem) as caught:self.op([self.edit(e,observacoes='changed')])
        self.assertTrue(caught.exception.extra['validated']);self.op([self.edit(e,observacoes='changed')],ack_validated=True);self.assertEqual(len(self.s.history()),2)
    def test_17_lock_and_protection(self):
        c=self.route();self.op([c]);l=self.entity('rotas');self.op([self.edit(l,locked=True)]);e=self.entity(c['id'])
        with self.assertRaises(Problem):self.op([self.edit(e,observacoes='blocked')])
        limit=self.entity('limite')
        with self.assertRaises(Problem):self.op([{**limit,'expected_rev':limit['rev'],'deleted':True}])
    def test_18_scheduler_backup_due(self):
        self.assertTrue(self.s.scheduler_step(interval=1800));self.assertFalse(self.s.scheduler_step(interval=1800))
        with self.s.connect() as db:
            db.execute("UPDATE backups SET at='2020-01-01T00:00:00+00:00'")
            db.execute("UPDATE restore_tests SET at='2020-01-01T00:00:00+00:00'")
        self.assertFalse(self.s.scheduler_step(interval=1800))
        self.assertEqual(len(self.s.state()['restore_tests']),2)
        self.op([self.route()])
        self.assertTrue(self.s.scheduler_step(interval=1800))
        self.assertEqual(len(self.s.state()['backups']),2)
        self.assertFalse((self.s.root/'redundant').exists())
    def test_scheduler_reuses_manual_snapshot_and_replaces_missing_file(self):
        manual=self.s.backup()
        self.assertFalse(self.s.scheduler_step(interval=0))
        path=self.s.backup_dir/manual['path']
        path.unlink()
        self.assertTrue(self.s.scheduler_step(interval=0))
        self.assertEqual(self.s.state()['backups'][0]['revision'],manual['revision'])
    def test_19_import_preview_no_domain_write(self):
        geo={'type':'FeatureCollection','features':[{'type':'Feature','id':'sample','geometry':{'type':'Point','coordinates':A},'properties':{'name':'Point'}}]};raw=dumps(geo).encode();before=self.s.state();p,_,_=self.s.import_plan(raw,'points.geojson');self.assertEqual(self.s.state(),before);self.assertEqual(p['bbox'],A+A);self.assertEqual(p['types'],{'Point':1})
    def test_20_import_rejects_invalid_crs_and_geometry(self):
        for g in [{'type':'Point','coordinates':[999,1]},{'type':'Polygon','coordinates':[[A,B,A]]}]:
            with self.assertRaises(Problem):geometry_check(g)
        with self.assertRaises(Problem):self.s.decode_import(dumps({'type':'FeatureCollection','features':[],'crs':{'name':'EPSG:3857'}}).encode(),'bad.json')
    def test_21_restore_preview_stale_rejected(self):
        b=self.s.backup();p=self.s.restore_preview(b['id']);self.op([self.route()])
        with self.assertRaises(Problem):self.s.restore({'backup_id':b['id'],'expected_revision':p['revision']})
    def test_22_portable_tamper_rejected(self):
        raw=self.s.portable();buf=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as z,zipfile.ZipFile(buf,'w') as out:
            for name in z.namelist():out.writestr(name,b'[]' if name=='records.json' else z.read(name))
        with self.assertRaises(Problem):self.s.decode_import(buf.getvalue(),'bad.zip')
    def test_23_layer_tree_cycle_rejected(self):
        a=self.entity('fundos');b=self.entity('ortofoto')
        with self.assertRaises(Problem):self.op([self.edit(a,parent=b['id'])])
    def test_24_chain_identity_and_number(self):
        routes=[self.route() for _ in range(8)];self.op(routes);stored=[self.entity(r['id']) for r in routes];self.assertEqual(len({e['id'] for e in stored}),8);self.assertEqual([e['data']['number'] for e in stored],list(range(1,9)))
    def test_25_delete_associations_atomic(self):
        c=self.route();label={'id':uid(),'kind':'label','layer_id':'edificacoes-legendas','data':{'geometry':{'type':'Point','coordinates':A},'text':'A','feature_id':c['id']}};self.op([c,label]);e=self.entity(c['id'])
        with self.assertRaises(Problem):self.op([{**e,'expected_rev':e['rev'],'deleted':True}])
        l=self.entity(label['id']);self.op([{**e,'expected_rev':e['rev'],'deleted':True},{**l,'expected_rev':l['rev'],'deleted':True}]);self.assertTrue(self.entity(l['id'])['deleted'])

    def test_26_idless_geojson_stable_preview_apply_merge(self):
        raw=dumps({'type':'FeatureCollection','features':[{'type':'Feature','geometry':{'type':'Point','coordinates':A},'properties':{}}]}).encode()
        a,_,_=self.s.import_plan(raw,'a.json');b,_,_=self.s.import_plan(raw,'a.json');self.assertEqual([e['id'] for e in a['changes']],[e['id'] for e in b['changes']]);self.s.import_apply(raw,{'filename':'a.json','expected_revision':a['revision'],'checksum':a['checksum']});again,_,_=self.s.import_plan(raw,'a.json');self.assertEqual(again['change_count'],0)
    def test_27_filtered_export_dependency_closure(self):
        a=self.route(piso_tatil=True);b=self.route(piso_tatil=False);c=self.route(piso_tatil=False)
        related={'id':uid(),'kind':'relation','data':{'from':a['id'],'to':b['id'],'type':'link'}};unrelated={'id':uid(),'kind':'relation','data':{'from':c['id'],'to':c['id'],'type':'self'}};self.op([a,b,c,related,unrelated]);raw=dumps(self.s.geojson('rotas-tatil')).encode();other=Store(self.root/'two');plan,_,_=other.import_plan(raw,'filter.json');other.import_apply(raw,{'filename':'filter.json','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True});ids={e['id'] for e in other.state()['entities']};self.assertIn(a['id'],ids);self.assertIn(b['id'],ids);self.assertNotIn(c['id'],ids);self.assertNotIn(unrelated['id'],ids)
    def test_28_restore_removes_later_protected_layer(self):
        backup=self.s.backup();layer={'id':uid(),'kind':'layer','data':{'name':'Imported protected layer','type':'polygon','protected':True,'visible':True}};self.op([layer]);preview=self.s.restore_preview(backup['id']);self.s.restore({'backup_id':backup['id'],'expected_revision':preview['revision']});self.assertTrue(self.entity(layer['id'])['deleted'])
    def test_29_streamed_portable_path_import(self):
        route=self.route();self.op([route]);path=self.s.portable_file();other=Store(self.root/'two');plan,_,_=other.import_plan(path,path.name);other.import_apply(path,{'filename':path.name,'expected_revision':0,'checksum':plan['checksum'],'confirm_collisions':True});self.assertEqual(self.entity(route['id'])['data'],self.entity(route['id'],other)['data'])

if __name__=='__main__':unittest.main(verbosity=2)
