import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
import vehicle_conditions as v
import vehicle_crossing_rules as rules
REVIEW={'scope':'attributes_only','evidence':'Observação original','reviewed_by':'Ricardo','reviewed_at':'2026-11-17T12:00:00-03:00'}
class ConditionsV2(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'one')
  self.s.operate({'id':uid(),'changes':[{'id':'path','kind':'feature','layer_id':'rotas','data':{'type':'route','piso_tatil':False,'vehicle_crossing':True,'parking_access':True,'vehicle_risk':'present','vehicle_conditions_review':copy.deepcopy(REVIEW),'geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}]})
 def tearDown(self):self.tmp.cleanup()
 def entity(self):return next(e for e in self.s.state()['entities'] if e['id']=='path')
 def request(self,**kw):
  e=self.entity();return {'id':e['id'],'expected_rev':e['rev'],'expected_project_revision':self.s.state()['project']['revision'],'vehicle_crossing':True,'vehicle_crossing_type':'other','evidence':'Nova observação','reviewed_by':'Ricardo',**kw}
 def test_migration_preserves_exact_legacy_and_evidence_and_is_idempotent(self):
  original=self.entity();data=v.migrated(original,'2026-11-17T15:00:00Z')
  for k in ['parking_access','vehicle_risk','vehicle_crossing','vehicle_conditions_review','geometry']:self.assertEqual(data[k],original['data'][k])
  self.assertEqual(data['vehicle_crossing_type'],'parking_access');self.assertEqual(data['vehicle_conditions_legacy'][0]['values']['vehicle_conditions_review'],REVIEW);self.assertEqual(data['vehicle_crossing_type_review']['source_review'],REVIEW);self.assertEqual(v.migrated({**original,'data':data},'later'),data)
 def test_no_negative_or_risk_inference(self):
  for crossing,parking in [(True,False),(False,True),(None,True)]:
   e=self.entity();e['data'].update(vehicle_crossing=crossing,parking_access=parking,vehicle_risk='present');d=v.migrated(e,'now');self.assertEqual(d.get('vehicle_crossing'),crossing);self.assertNotIn('vehicle_crossing_type',d)
 def test_automatic_legacy_evidence_not_promoted(self):
  e=self.entity();e['data']['vehicle_conditions_review']['reviewed_by']='Regra automática do projeto / autorização de Ricardo';d=v.migrated(e,'now');self.assertEqual(d['vehicle_crossing_type_review']['review_status'],'imported_requires_review');self.assertIn('legacy_type_evidence_requires_review',v.projection(d)['issues'])
 def test_prepare_save_preserves_old_fields_and_reviews(self):
  before=self.entity();p=v.prepare(self.request(),self.s.state(),Problem);self.assertEqual(self.entity(),before)
  self.s.operate({'id':uid(),'changes':p['changes']});after=self.entity()['data'];self.assertEqual(after['vehicle_crossing_type'],'other');self.assertEqual(after['vehicle_risk'],'present');self.assertTrue(after['parking_access']);self.assertEqual(after['vehicle_conditions_legacy'][0]['values']['vehicle_conditions_review'],REVIEW);self.assertEqual(after['vehicle_conditions_review']['evidence'],'Nova observação')
 def test_unknown_and_false_clear_only_active_type_not_legacy(self):
  for value in [False,None]:
   p=v.prepare(self.request(vehicle_crossing=value,vehicle_crossing_type='street',evidence='Presença revista' if value is False else '',reviewed_by='Ricardo' if value is False else ''),self.s.state(),Problem);d=p['changes'][0]['data'];v.validate(d,Problem);self.assertEqual(d['vehicle_crossing_type'],'unknown');self.assertTrue(d['parking_access']);self.assertEqual(d['vehicle_risk'],'present');self.assertTrue(d['vehicle_conditions_history'])
 def test_validation_and_conflicts(self):
  for kw in [{'vehicle_crossing_type':'risk'},{'vehicle_crossing':1},{'evidence':''},{'reviewed_by':''},{'expected_rev':99},{'expected_project_revision':99}]:
   with self.assertRaises(Problem):v.prepare(self.request(**kw),self.s.state(),Problem)
  with self.assertRaises(Problem):v.validate({'vehicle_crossing':False,'vehicle_crossing_type':'street'},Problem)
 def test_export_import_and_undo_preserve_new_and_old(self):
  state=self.s.state();changes=v.migration_plan(state);op=self.s.operate({'id':uid(),'changes':changes});expected=self.entity()['data']
  for name,raw in [('map.geojson',json.dumps(self.s.geojson()).encode()),('map.zip',self.s.portable(False))]:
   other=Store(Path(self.tmp.name)/name);p,_,_=other.import_plan(raw,name);other.import_apply(raw,{'filename':name,'expected_revision':p['revision'],'checksum':p['checksum'],'confirm_collisions':True});self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='path')['data'],expected);self.assertEqual(next(e for e in other.state()['entities'] if e['id']==v.POLICY_ID)['data'],v.policy())
  self.s.undo({'operation_id':op['operation_id']});self.assertNotIn('vehicle_crossing_type',self.entity()['data']);self.assertEqual(self.entity()['data']['vehicle_conditions_review'],REVIEW)
 def test_automatic_withdrawal_archives_type(self):
  e=self.entity();e['data']={'type':'route','piso_tatil':False,'faixa_pedestre':True,'geometry':e['data']['geometry']};e['expected_rev']=e['rev'];self.s.operate({'id':uid(),'changes':[e]});rules.apply(self.s,self.s.state()['project']['revision'],Problem)
  e=self.entity();e['expected_rev']=e['rev'];e['data'].update(vehicle_conditions_contract=v.CONTRACT,vehicle_crossing_type='street');self.s.operate({'id':uid(),'changes':[e]})
  e=self.entity();e['expected_rev']=e['rev'];e['data']['piso_tatil']=True;self.s.operate({'id':uid(),'changes':[e]});d=self.entity()['data'];self.assertFalse(d['vehicle_crossing']);self.assertEqual(d['vehicle_crossing_type'],'unknown');self.assertEqual(d['vehicle_conditions_history'][-1]['values']['vehicle_crossing_type'],'street')
 def test_roads_are_not_applicable_and_not_editable_as_crossings(self):
  e=self.entity();e['expected_rev']=e['rev'];e['data']['rua']=True;self.s.operate({'id':uid(),'changes':[e]})
  with self.assertRaises(Problem):v.prepare(self.request(),self.s.state(),Problem)
  projection=v.projection(self.entity()['data']);self.assertFalse(projection['applicable']);self.assertFalse(projection['type_applicable'])
  row=next(x for x in rules.inventory(self.s.state())['items'] if x['id']=='path');self.assertFalse(row['needs_resolution']);self.assertEqual(row['vehicle_conditions']['not_applicable_reason'],'road_segment')
  self.assertIsNone(next(x for x in rules.plan(self.s.state())['decisions'] if x['id']=='path')['rule'])
 def test_legacy_fields_are_read_only_after_migration(self):
  self.s.operate({'id':uid(),'changes':v.migration_plan(self.s.state())})
  e=self.entity();e['expected_rev']=e['rev'];e['data']['vehicle_risk']='absent'
  with self.assertRaises(Problem):self.s.operate({'id':uid(),'changes':[e]})

if __name__=='__main__':unittest.main()
