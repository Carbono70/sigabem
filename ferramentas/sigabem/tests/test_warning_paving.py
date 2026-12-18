import copy,io,json,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid

class WarningPaving(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'map')
  self.store.operate({'id':uid(),'changes':[{'id':'path','kind':'feature','layer_id':'rotas','data':{'type':'route','rampa':True,'piso_tatil':False,'acessivel':False,'warning_tactile_paving':True,'geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}]})
 def tearDown(self):self.tmp.cleanup()
 def entity(self,id='path'):return next(e for e in self.store.state()['entities'] if e['id']==id)
 def save(self,e):return self.store.operate({'id':uid(),'changes':[{**e,'expected_rev':e['rev']}]})
 def test_independence_legacy_history_and_undo(self):
  before=self.entity();self.assertNotIn('warning_tactile_paving_a',before['data']);self.assertNotIn('warning_tactile_paving_b',before['data'])
  e=copy.deepcopy(before);e['data'].update(warning_tactile_paving_a=True,warning_tactile_paving_a_evidence='Observação fornecida A',warning_tactile_paving_b=False);op=self.save(e)
  after=self.entity();self.assertTrue(after['data']['warning_tactile_paving']);self.assertFalse(after['data']['warning_tactile_paving_b'])
  for k in ['geometry','piso_tatil','acessivel']:self.assertEqual(before['data'][k],after['data'][k])
  self.store.undo({'operation_id':op['operation_id']});self.assertEqual(self.entity()['data'],before['data'])
 def test_validation_and_explicit_point_scope(self):
  for field,value in [('warning_tactile_paving_a',1),('warning_tactile_paving_b','false'),('warning_tactile_paving_a_evidence',True)]:
   e=self.entity();e['data'][field]=value
   with self.assertRaises(Problem):self.save(e)
  point={'id':'obstacle','kind':'feature','layer_id':'poi-simbolos','data':{'type':'point','warning_tactile_paving':False,'geometry':{'type':'Point','coordinates':[-43.13,-22.89]},'warning_tactile_paving_association':{'segment_id':'path','scope':'A'}}}
  self.store.operate({'id':uid(),'changes':[point]});self.assertNotIn('warning_tactile_paving_a',self.entity()['data'])
  e=self.entity('obstacle');e['data']['warning_tactile_paving_association']['segment_id']='missing'
  with self.assertRaises(Problem):self.save(e)
 def test_reverse_order_swaps_only_observed_ends(self):
  e=self.entity();e['data'].update(warning_tactile_paving_a=True,warning_tactile_paving_a_evidence='A observado');self.save(e)
  self.store.operate({'id':uid(),'changes':[{'id':'point','kind':'feature','layer_id':'poi-simbolos','data':{'type':'point','geometry':{'type':'Point','coordinates':[-43.13,-22.89]},'warning_tactile_paving_association':{'segment_id':'path','scope':'A'}}}]})
  old=self.entity();e=copy.deepcopy(old);e['data']['geometry']['coordinates'].reverse();op=self.save(e);after=self.entity()['data']
  self.assertNotIn('warning_tactile_paving_a',after);self.assertTrue(after['warning_tactile_paving_b']);self.assertEqual(after['warning_tactile_paving_b_evidence'],'A observado');self.assertEqual(self.entity('point')['data']['warning_tactile_paving_association']['scope'],'B')
  self.store.undo({'operation_id':op['operation_id']});self.assertEqual(self.entity()['data'],old['data']);self.assertEqual(self.entity('point')['data']['warning_tactile_paving_association']['scope'],'A')
 def test_geojson_and_portable_roundtrip(self):
  e=self.entity();e['data'].update(warning_tactile_paving_a=False,warning_tactile_paving_b=None,warning_tactile_paving_a_evidence='Registro A');self.save(e)
  self.store.operate({'id':uid(),'changes':[{'id':'point','kind':'feature','layer_id':'poi-simbolos','data':{'type':'point','warning_tactile_paving':True,'warning_tactile_paving_association':{'segment_id':'path','scope':'B'},'geometry':{'type':'Point','coordinates':[-43.131,-22.89]}}}]})
  for name,raw in [('map.geojson',json.dumps(self.store.geojson()).encode()),('map.zip',self.store.portable(False))]:
   other=Store(Path(self.tmp.name)/name);plan,_,_=other.import_plan(raw,name);other.import_apply(raw,{'filename':name,'expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
   actual=next(e for e in other.state()['entities'] if e['id']=='path');self.assertEqual(actual['data'],self.entity()['data'])
   self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='point')['data'],self.entity('point')['data'])
  with zipfile.ZipFile(io.BytesIO(self.store.portable(False))) as z:self.assertEqual(next(e for e in json.loads(z.read('records.json')) if e['id']=='path')['data'],self.entity()['data'])

if __name__=='__main__':unittest.main()
