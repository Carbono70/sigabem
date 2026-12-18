import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,dumps
class CompassPersistence(unittest.TestCase):
 def test_export_import_restore_and_undo(self):
  with tempfile.TemporaryDirectory() as temp:
   store=Store(Path(temp)/'source');base={'id':'compass','kind':'feature','layer_id':'rotas','data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.13,-22.895],[-43.1301,-22.894]]}}};store.operate({'id':uid(),'changes':[base]});old=next(e for e in store.state()['entities'] if e['id']=='compass');edited=copy.deepcopy(old);edited['expected_rev']=old['rev'];edited['data'].update(compass_reference='magnetic',compass_date='2026-11-01',compass_azimuth_deg=-50,measured_magnetic_azimuth_deg=-50,measured_azimuth_deg=-73.0263,magnetic_declination_deg=-23.0263,magnetic_model='WMM2025',magnetic_altitude_m=0,compass_location=[-43.13005,-22.8945]);op=store.operate({'id':uid(),'changes':[edited]})
   saved=next(e for e in store.state()['entities'] if e['id']=='compass');self.assertEqual(saved['data']['geometry'],old['data']['geometry'])
   raw=dumps(store.geojson()).encode();other=Store(Path(temp)/'target');plan,_,_=other.import_plan(raw,'compass.geojson');other.import_apply(raw,{'filename':'compass.geojson','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True});self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='compass')['data'],saved['data'])
   backup=store.backup();store.restore_test(backup);store.undo({'operation_id':op['operation_id']});self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='compass')['data'],old['data'])
if __name__=='__main__':unittest.main()
