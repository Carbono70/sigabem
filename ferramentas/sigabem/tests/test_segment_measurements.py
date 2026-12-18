import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,Problem,dumps
class Measurements(unittest.TestCase):
 def test_roundtrip_undo_geometry_and_validation(self):
  with tempfile.TemporaryDirectory() as temp:
   store=Store(Path(temp)/'one');route={'id':'test','kind':'feature','layer_id':'rotas','data':{'type':'route','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}
   store.operate({'id':uid(),'changes':[route]});before=next(e for e in store.state()['entities'] if e['id']=='test');edited=copy.deepcopy(before);edited['data'].update(measured_length_m=123.45,measured_azimuth_deg=0,tactile_block_count=321);edited['expected_rev']=edited['rev']
   op=store.operate({'id':uid(),'changes':[edited]});after=next(e for e in Store(store.root).state()['entities'] if e['id']=='test');self.assertEqual(after['data']['geometry'],before['data']['geometry']);self.assertEqual(after['data'],edited['data'])
   exported=store.geojson();raw=dumps(exported).encode();other=Store(Path(temp)/'two');plan,_,_=other.import_plan(raw,'medidas.geojson');other.import_apply(raw,{'filename':'medidas.geojson','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True});self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='test')['data'],after['data'])
   for key,value in [('measured_length_m',-1),('measured_azimuth_deg','invalid'),('tactile_block_count',1.5),('tactile_block_count',True)]:
    bad=copy.deepcopy(after);bad['expected_rev']=bad['rev'];bad['data'][key]=value
    with self.assertRaises(Problem):store.operate({'id':uid(),'changes':[bad]})
   self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='test')['data'],after['data'])
   store.undo({'operation_id':op['operation_id']});self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='test')['data'],before['data'])
   cleared=copy.deepcopy(next(e for e in store.state()['entities'] if e['id']=='test'));cleared['expected_rev']=cleared['rev'];cleared['data'].update(measured_length_m=None,measured_azimuth_deg=None,tactile_block_count=None);store.operate({'id':uid(),'changes':[cleared]})
 def test_axial_save_export_and_undo(self):
  with tempfile.TemporaryDirectory() as temp:
   store=Store(Path(temp));route={'id':'axis','kind':'feature','layer_id':'rotas','data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}
   store.operate({'id':uid(),'changes':[route]})
   for value,expected in [(130,-50),(270,90),(-90,90),(180,0),(-230,-50)]:
    before=next(e for e in store.state()['entities'] if e['id']=='axis');change=copy.deepcopy(before);change['expected_rev']=change['rev'];change['data']['measured_azimuth_deg']=value
    result=store.operate({'id':uid(),'changes':[change]});after=next(e for e in store.state()['entities'] if e['id']=='axis');self.assertEqual(after['data']['measured_azimuth_deg'],expected);self.assertEqual(after['data']['geometry'],before['data']['geometry']);self.assertEqual(next(f for f in store.geojson()['features'] if f['id']=='axis')['properties']['measured_azimuth_deg'],expected)
    store.undo({'operation_id':result['operation_id']});self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='axis')['data'],before['data'])
if __name__=='__main__':unittest.main()
