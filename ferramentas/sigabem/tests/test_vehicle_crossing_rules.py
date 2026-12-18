import copy,io,json,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
import vehicle_crossing_rules as v
from shapely.geometry import LineString
ORIGIN=v.XY(-43.13,-22.89)
def ll(x,y):return list(v.LL(ORIGIN[0]+x,ORIGIN[1]+y))
def route(id,points,**fields):return {'id':id,'kind':'feature','layer_id':'rotas','expected_rev':0,'data':{'type':'route','piso_tatil':False,'geometry':{'type':'LineString','coordinates':[ll(*p) for p in points]},**fields}}

class Rules(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.s=Store(Path(self.temp.name))
 def tearDown(self):self.temp.cleanup()
 def op(self,changes):return self.s.operate({'id':uid(),'changes':changes})
 def entity(self,id):return next(e for e in self.s.state()['entities'] if e['id']==id)
 def edit(self,id,**fields):
  e=self.entity(id);e['expected_rev']=e['rev'];e['data'].update(fields);return self.op([e])
 def test_geometry_only_transverse_interiors_are_positive(self):
  road=LineString([(0,-10),(0,10)])
  examples=[([(-5,0),(5,0)],'transverse_crossing'),([(-5,0),(0,0)],'endpoint_touch'),([(0,-5),(0,5)],'longitudinal_overlap'),([(.05,-5),(.05,5)],'near_only'),([(-.1,-5),(.1,5)],'oblique_or_tangential_touch'),([(-5,-1),(0,0),(-5,1)],'oblique_or_tangential_touch')]
  for points,kind in examples:self.assertIn(kind,[x['kind'] for x in v.relation(LineString(points),road)])
  self.assertEqual(v.relation(LineString([(1,-5),(1,5)]),road),[])
 def test_priority_unknowns_inconsistency_and_sources(self):
  self.op([route('road',[(0,-10),(0,10)],rua=True),route('tactile',[(-5,0),(5,0)],piso_tatil=True,faixa_pedestre=True),route('crosswalk',[(20,0),(30,0)],faixa_pedestre=True),route('cross',[(-5,2),(5,2)]),route('unknown',[(30,2),(40,2)]),route('touch',[(-5,4),(0,4)]),route('bridge',[(-5,6),(5,6)],bridge=True)])
  p={x['id']:x for x in v.plan(self.s.state())['decisions']}
  self.assertFalse(p['tactile']['value']);self.assertIn('piso_tatil_e_faixa_pedestre',p['tactile']['issues']);self.assertIn('piso_tatil_cruza_rua_mapeada',p['tactile']['issues'])
  self.assertTrue(p['crosswalk']['value']);self.assertTrue(p['cross']['value']);self.assertEqual(p['cross']['road_evidence'][0]['road_id'],'road')
  for id in ['unknown','touch','bridge']:self.assertIsNone(p[id]['value'])
 def test_apply_audit_backup_idempotence_export_and_undo(self):
  self.op([route('t',[(0,0),(5,0)],piso_tatil=True),route('u',[(10,0),(15,0)]),route('f',[(20,0),(25,0)],faixa_pedestre=True)])
  before={x['id']:x for x in self.s.state()['entities']};result=v.apply(self.s,self.s.state()['project']['revision'],Problem)
  self.assertTrue(result['checkpoint']['status']=='verificado');self.assertFalse(self.entity('t')['data']['vehicle_crossing']);self.assertTrue(self.entity('f')['data']['vehicle_crossing']);self.assertNotIn('vehicle_crossing',self.entity('u')['data'])
  self.assertEqual(v.apply(self.s,result['revision'],Problem)['changed'],0)
  for id in ['t','f','u']:self.assertEqual(self.entity(id)['data']['geometry'],before[id]['data']['geometry']);self.assertNotIn('parking_access',self.entity(id)['data']);self.assertNotIn('vehicle_risk',self.entity(id)['data'])
  self.assertEqual(v.plan(self.s.state())['changes'],[])
  for name,raw in [('map.geojson',json.dumps(self.s.geojson()).encode()),('map.zip',self.s.portable(False))]:
   other=Store(Path(self.temp.name)/name);p,_,_=other.import_plan(raw,name);other.import_apply(raw,{'filename':name,'expected_revision':p['revision'],'checksum':p['checksum'],'confirm_collisions':True});self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='t')['data'],self.entity('t')['data'])
  self.s.undo({'operation_id':result['operation_id']});self.assertNotIn('vehicle_crossing',self.entity('t')['data']);self.assertFalse(v.enabled({e['id']:e for e in self.s.state()['entities']}))
 def test_human_observations_and_conflicts_are_never_erased(self):
  review={'scope':'attributes_only','evidence':'Relato original','reviewed_by':'Ricardo','reviewed_at':'2026-11-17T12:00:00-03:00'}
  self.op([route('t',[(0,0),(5,0)],piso_tatil=True,vehicle_crossing=True,parking_access=False,vehicle_risk='present',vehicle_conditions_review=review),route('u',[(10,0),(15,0)],vehicle_crossing=False,vehicle_conditions_review=review)])
  v.apply(self.s,self.s.state()['project']['revision'],Problem)
  t=self.entity('t')['data'];self.assertTrue(t['vehicle_crossing']);self.assertEqual(t['vehicle_crossing_rule']['status'],'conflict');self.assertEqual(t['vehicle_conditions_review'],review);self.assertFalse(t['parking_access']);self.assertEqual(t['vehicle_risk'],'present');self.assertFalse(self.entity('u')['data']['vehicle_crossing'])
 def test_policy_applies_to_future_edits_and_withdraws_unsupported_automatic_value(self):
  self.op([route('t',[(0,0),(5,0)],piso_tatil=True)]);v.apply(self.s,self.s.state()['project']['revision'],Problem)
  self.edit('t',piso_tatil=False);self.assertNotIn('vehicle_crossing',self.entity('t')['data'])
  self.edit('t',faixa_pedestre=True);self.assertTrue(self.entity('t')['data']['vehicle_crossing'])
  self.edit('t',piso_tatil=True);self.assertFalse(self.entity('t')['data']['vehicle_crossing']);self.assertIn('piso_tatil_e_faixa_pedestre',self.entity('t')['data']['vehicle_crossing_rule']['issues'])
 def test_road_geometry_change_recomputes_dependents_atomically(self):
  self.op([route('road',[(0,-10),(0,10)],rua=True),route('path',[(-5,0),(5,0)])]);v.apply(self.s,self.s.state()['project']['revision'],Problem)
  self.assertTrue(self.entity('path')['data']['vehicle_crossing']);op=self.edit('road',geometry={'type':'LineString','coordinates':[ll(20,-10),ll(20,10)]})
  self.assertNotIn('vehicle_crossing',self.entity('path')['data']);self.s.undo({'operation_id':op['operation_id']});self.assertTrue(self.entity('path')['data']['vehicle_crossing'])
 def test_missing_tactile_flag_is_not_false(self):
  self.op([route('f',[(0,0),(5,0)],faixa_pedestre=True)]);e=self.entity('f');del e['data']['piso_tatil'];e['expected_rev']=e['rev'];self.op([e])
  item=v.plan(self.s.state())['decisions'][0];self.assertIsNone(item['rule']);self.assertIn('piso_tatil_nao_informado',item['issues'])

if __name__=='__main__':unittest.main()
