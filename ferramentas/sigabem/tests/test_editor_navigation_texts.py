import copy,io,json,sys,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Store,Problem,uid
sys.path.insert(0,str(ROOT/'campus_app/preparador'))
import editor_navigation_texts as editor
from campus_app.preparador.navigation_texts import draft,hash_text,from_map_records
import core

class Authoring(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name))
        changes=[]
        for id,typ in [('place','building'),('other','building'),('unit','unit_establishment')]:
            changes.append({'id':id,'kind':'source','data':{'type':'locality_record','schema_version':1,'name':id,'locality_type':typ,'operational_status':'unknown','destination_selection':'included','representation_ids':[]}})
        changes.extend([{'id':'door','kind':'feature','layer_id':'poi-simbolos','data':{'type':'point','name':'Porta compartilhada','geometry':{'type':'Point','coordinates':[-43.13,-22.89]},'navigation_node_id':'n1'}},
            {'id':'n1','kind':'node','data':{'coordinate':[-43.13,-22.89]}},
            {'id':'n2','kind':'node','data':{'coordinate':[-43.131,-22.89]}},
            {'id':'road','kind':'feature','layer_id':'rotas','data':{'type':'route','nodeA':'n1','nodeB':'n2','caminho':True,'piso_tatil':True,'geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}])
        for id in ['place','other','unit']:changes.append({'id':'service-'+id,'kind':'relation','data':{'type':'access_service','from':'door','to':id,'mode':'direct','review_status':'confirmed'}})
        self.store.operate({'id':uid(),'changes':changes})
    def tearDown(self):self.temp.cleanup()
    def req(self,target='door',typ='access',purpose='exit_guidance',text='Texto fornecido para teste'):
        return {'expected_project_revision':self.store.state()['project']['revision'],'expected_rev':0,'actor':'Ricardo','record':{'target_id':target,'target_type':typ,'purpose':purpose,'text':text,'orientation_basis':'De frente para a porta, pelo lado externo.'}}
    def save(self,req):
        result=editor.prepare(req,self.store.state(),Problem)
        if result['changes']:self.store.operate({'id':uid(),'expected_project_revision':result['project_revision'],'changes':result['changes']})
        return result
    def test_distinct_scopes_departure_arrival_and_shared_access(self):
        self.save(self.req());self.save(self.req(purpose='arrival_guidance',text='Outra orientação independente'))
        self.save(self.req('unit','unit',text='Saída interna da unidade'))
        c=editor.catalog(self.store.state());door=next(t for t in c['targets'] if t['id']=='door')
        self.assertEqual(set(door['served_locality_ids']),{'place','other','unit'})
        self.assertTrue(next(t for t in c['targets'] if t['id']=='place')['issues'])
        self.assertTrue(all(e['data']['record']['review_status']=='draft' for e in c['entries']))
        self.assertEqual(len(c['entries']),3)
    def test_entry_text_does_not_hide_missing_arrival(self):
        self.save(self.req(purpose='entry_guidance'));c=editor.catalog(self.store.state())
        self.assertIn('Chegada / aproximação: texto ausente.',next(t for t in c['targets'] if t['id']=='door')['issues'])
    def test_edit_keeps_identity_provenance_history_and_demotes(self):
        rec=draft('navigation-text/original','access','door','exit_guidance','Original documental',evidence=[{'sha256':'original-docx','variant':'original'}]);rec.update(review_status='approved',fact_check_status='confirmed',reviewed_by='Revisor anterior',reviewed_at='2026-11-15T12:00:00Z',custom_provenance='preservar')
        self.store.operate({'id':uid(),'changes':[{'id':rec['id'],'kind':'source','data':{'type':'navigation_text','contract_version':'navigation-texts-v1','record':rec}}]})
        req=self.req(text='Revisão explicitamente fornecida');req.update(id=rec['id'],expected_rev=1,expected_record_revision=1,new_evidence='Complementação humana');self.save(req)
        entry=next(e for e in self.store.state()['entities'] if e['id']==rec['id']);r=entry['data']['record'];self.assertEqual(r['revision'],2);self.assertEqual(r['id'],rec['id']);self.assertEqual(r['custom_provenance'],'preservar');self.assertEqual(r['evidence_refs'][0],rec['evidence_refs'][0]);self.assertEqual(r['review_status'],'draft');self.assertEqual(r['fact_check_status'],'unverified');self.assertNotIn('reviewed_by',r);self.assertIsNone(r['audio_id'])
        with self.store.connect() as db:
            histories=[json.loads(row['changes']) for row in db.execute('SELECT changes FROM operations')]
        self.assertTrue(any(item.get('before',{}).get('data',{}).get('record',{}).get('text')=='Original documental' for history in histories for item in history if item.get('before')))
    def test_conflicts_and_retarget_are_rejected(self):
        result=self.save(self.req());e=next(x for x in self.store.state()['entities'] if x['id']==result['changes'][0]['id']);req=self.req();req.update(id=e['id'],expected_rev=e['rev'],expected_record_revision=1)
        for field,value in [('expected_project_revision',0),('expected_rev',0),('expected_record_revision',0)]:
            bad=copy.deepcopy(req);bad[field]=value
            with self.assertRaises(Problem):editor.prepare(bad,self.store.state(),Problem)
        req['record']['target_id']='place'
        with self.assertRaises(Problem):editor.prepare(req,self.store.state(),Problem)
    def test_conditions_are_typed_and_access_scope_is_explicit(self):
        req=self.req('unit','unit');req['record'].update(applicable_access_id='door',conditions=[{'entity_id':'door','entity_revision':1,'field':'poi_active','expected':False}]);self.save(req)
        e=editor.catalog(self.store.state())['entries'][0];self.assertTrue(e['runtime_status']['issues']);self.assertEqual(e['data']['record']['applicable_access_id'],'door')
        req=self.req('unit','unit');req['record']['applicable_access_id']='unrelated'
        with self.assertRaises(Problem):self.save(req)
    def test_noop_and_absence_do_not_create_records(self):
        before=self.store.state()['project']['revision'];c=editor.catalog(self.store.state());self.assertEqual(c['entries'],[]);self.assertEqual(self.store.state()['project']['revision'],before)
        result=self.save(self.req());e=next(x for x in self.store.state()['entities'] if x['id']==result['changes'][0]['id']);req=self.req();req.update(id=e['id'],expected_rev=e['rev'],expected_record_revision=1);self.assertEqual(self.save(req)['changes'],[])
    def test_geojson_portable_and_preparador_import_preserve_drafts(self):
        req=self.req('unit','unit');req['record']['applicable_access_id']='door';self.save(req)
        self.save(self.req(purpose='arrival_guidance',text='Chegada fornecida'))
        before=self.store.state();g=self.store.geojson();raw=json.dumps(g).encode()
        imported=core.import_source(raw,'map.geojson');texts=from_map_records(self.store.state()['entities'],before['project']['revision'])
        self.assertEqual(len(imported['snapshot']['navigation_texts']['entries']),2)
        self.assertEqual({r['id'] for r in imported['snapshot']['navigation_texts']['entries']},{r['id'] for r in texts['entries']})
        self.assertTrue(all(r['review_status']=='draft' for r in imported['snapshot']['navigation_texts']['entries']))
        self.assertEqual(next(e for e in imported['snapshot']['navigation_texts']['entries'] if e['target_id']=='unit')['applicable_access_id'],'door')
        portable=self.store.portable(False)
        zip_import=core.import_source(portable,'map.zip')
        self.assertEqual({e['id'] for e in zip_import['snapshot']['navigation_texts']['entries']},{e['id'] for e in texts['entries']})
        with zipfile.ZipFile(io.BytesIO(portable)) as z:
            records=json.loads(z.read('records.json'));self.assertEqual(from_map_records(records,before['project']['revision']),texts)
        self.assertEqual(self.store.state()['project']['revision'],before['project']['revision'])

    def test_missing_condition_field_is_not_explicit_null(self):
        req=self.req();req['record']['conditions']=[{'entity_id':'door','entity_revision':1,'field':'poi_active','expected':None}];self.save(req)
        item=editor.catalog(self.store.state())['entries'][0];self.assertIn('Condição não informada no cadastro.',item['runtime_status']['issues'])

if __name__=='__main__':unittest.main()
