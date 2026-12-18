import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
from locality_records import export_state

class LocalityContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name))
    def tearDown(self):self.temp.cleanup()
    def op(self,changes,**kw):return self.store.operate({'id':uid(),'description':'Teste de localidades','session':'test','changes':changes,**kw})
    def place(self,id='place',**kw):return {'id':id,'kind':'source','layer_id':None,'expected_rev':0,'data':{'type':'locality_record','schema_version':1,'name':id,'locality_type':'building','operational_status':'unknown','destination_selection':'undecided','representation_ids':[],**kw}}
    def entity(self,id):return next(e for e in self.store.state()['entities'] if e['id']==id)
    def edit(self,id,**kw):e=self.entity(id);return {'id':id,'expected_rev':e['rev'],'data':{**copy.deepcopy(e['data']),**kw}}
    def test_cycle_rejected_atomically(self):
        self.op([self.place('a'),self.place('b')]);before=self.store.state()['project']['revision']
        with self.assertRaises(Problem):self.op([self.edit('a',parent_locality_id='b'),self.edit('b',parent_locality_id='a')])
        self.assertEqual(before,self.store.state()['project']['revision'])
    def test_dangling_reference_blocks_deletion(self):
        self.op([self.place('a'),self.place('b',building_locality_id='a')])
        with self.assertRaises(Problem):self.op([{'id':'a','expected_rev':1,'deleted':True}])
        self.assertTrue(self.entity('a'))
    def test_unknown_and_inactive_are_preserved(self):
        self.op([self.place(operational_status='inactive',destination_selection='included')]);d=export_state(self.store.state());self.assertEqual(d['localities'][0]['data']['operational_status'],'inactive');self.assertEqual(d['selection_policy'],'same_list_for_origin_and_destination')
    def test_derived_region_not_physical_representation(self):
        shape={'id':'region','kind':'feature','layer_id':'limite','expected_rev':0,'data':{'type':'polygon','geometry':{'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,0]]]},'generated_by':'outdoor-partition-v1'}}
        # The protected layer has to be unlocked explicitly in this isolated fixture.
        layer=self.entity('limite');self.op([{'id':'limite','expected_rev':layer['rev'],'data':{**layer['data'],'locked':False}}])
        with self.assertRaises(Problem):self.op([shape,self.place(representation_ids=['region'])])
    def test_access_relation_and_stale_revision(self):
        self.op([self.place()]);point={'id':'door','kind':'feature','layer_id':'poi-simbolos','expected_rev':0,'data':{'type':'point','name':'Porta','geometry':{'type':'Point','coordinates':[0,0]},'access_availability':'unknown','navigation_enabled':'disabled'}}
        rel={'id':'service','kind':'relation','layer_id':None,'expected_rev':0,'data':{'type':'access_service','from':'door','to':'place','mode':'own_external_access','review_status':'confirmed'}}
        self.op([point,rel]);self.assertEqual(len(export_state(self.store.state())['accesses']),1)
        stale=self.edit('place',name='Velho');self.op([self.edit('place',name='Atual')])
        with self.assertRaises(Problem):self.op([stale])
        self.assertEqual(self.entity('place')['data']['name'],'Atual')
    def test_invalid_parent_type(self):
        with self.assertRaises(Problem):self.op([self.place('area',locality_type='area'),self.place('unit',locality_type='unit_establishment',building_locality_id='area')])
    def test_undo_and_geojson_roundtrip_preserve_source_and_relations(self):
        self.op([self.place()]);original=self.entity('place')['data'];r=self.op([self.edit('place',name='Novo')]);self.store.undo({'operation_id':r['operation_id']})
        self.assertEqual(self.entity('place')['data'],original)
        raw=json.loads(json.dumps(self.store.geojson()));self.assertTrue(any(e.get('data',{}).get('type')=='locality_record' for e in raw['gragoata']['records']))
if __name__=='__main__':unittest.main()
