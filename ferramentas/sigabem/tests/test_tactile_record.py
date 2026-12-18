import sys,copy,json,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
from tactile_record import validate,SCHEMA,TYPE

def measure(value=None,source='unknown',unit='m'):
 return {'value':value,'source':source,'reference':'teste','uncertainty':None,'unit':unit}
class TactileRecord(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name));self.sid=uid();self.op([{'id':self.sid,'kind':'feature','layer_id':'rotas','data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.132,-22.899],[-43.1318,-22.899]]},'piso_tatil':True}}])
 def tearDown(self):self.tmp.cleanup()
 def op(self,changes,**kw):return self.s.operate({'id':uid(),'description':'Teste ficha','changes':changes,**kw})
 def record(self):
  st=self.s.state();r=next(e for e in st['entities'] if e['id']==self.sid)
  return {'id':uid(),'kind':'source','layer_id':None,'data':{'type':TYPE,'schema':SCHEMA,'segment_id':self.sid,'project_id':st['project']['id'],'record_version':1,'previous_record_id':None,'base_project_revision':st['project']['revision'],'base_segment_revision':r['rev'],'created_at':'2026-11-09T12:00:00Z','author':'teste','evidence':[{'id':'ev1','reference':'foto1'}],'observed':{},'adopted':{},'lengths':{k:measure() for k in ['map','field','automatic']},'endpoints':{k:{'node_id':None,'curb_marker_ids':[],'alert_set_ids':[]} for k in ['A','B']},'alert_sets':[],'junction_angles':[]}}
 def test_observation_does_not_change_route(self):
  r=self.record();before=next(e for e in self.s.state()['entities'] if e['id']==self.sid);r['data']['observed']['environment']={**measure('pending',unit='category'),'method':'ambiguous_overlap'};out=self.op([r]);self.assertEqual(before,next(e for e in self.s.state()['entities'] if e['id']==self.sid));self.s.undo({'operation_id':out['operation_id']})
 def test_state_capability_is_read_only(self):
  before=self.s.state()
  self.assertIn(SCHEMA,before['capabilities'])
  self.assertIn(SCHEMA,self.s.state(True)['capabilities'])
  self.assertEqual(before,self.s.state())
 def test_stale(self):
  r=self.record();r['data']['base_segment_revision']=0
  with self.assertRaises(Problem):self.op([r])
 def test_immutable(self):
  r=self.record();self.op([r]);r['expected_rev']=1;r['data']['author']='changed'
  with self.assertRaises(Problem):self.op([r])
 def test_duplicate_versions(self):
  r=self.record();other=copy.deepcopy(r);other['id']=uid()
  with self.assertRaises(Problem):self.op([r,other])
 def test_adopted_requires_review(self):
  r=self.record();r['data']['adopted']['piso_tatil']=measure(True,unit='boolean')
  with self.assertRaises(Problem):self.op([r])
 def test_dimensions_counts_and_occurrences(self):
  r=self.record();r['data']['observed'].update(spans=[{'from_a_m':0,'to_a_m':3,'distance_reference':'map','dimensions':{'width':measure(.4,'field')},'counts_by_type':{'directional':measure(10,'field','count')}}],occurrences=[{'from_a_m':2,'distance_reference':'field','observation':measure('broken','field','category')}]);self.op([r])
 def test_fractional_count_rejected(self):
  r=self.record();r['data']['observed']['spans']=[{'from_a_m':0,'to_a_m':1,'distance_reference':'map','counts_by_type':{'directional':measure(1.5,'field','count')}}]
  with self.assertRaises(Problem):self.op([r])
 def test_intersection_not_cover_proof(self):
  r=self.record();r['data']['observed']['environment']={**measure('indoor',unit='category'),'method':'building_intersection'}
  with self.assertRaises(Problem):self.op([r])
 def test_endpoint_angle_rejected(self):
  r=self.record();r['data']['endpoints']['A']['angle_deg']=90
  with self.assertRaises(Problem):self.op([r])
 def test_oriented_pair(self):
  r=self.record();r['data']['junction_angles']=[{'node_id':'historical-node','incoming':{'segment_id':self.sid,'endpoint':'B','direction':'A_to_B'},'outgoing':{'segment_id':'other-historical-edge','endpoint':'A','direction':'A_to_B'},'convention':'signed_turn_degrees','measurements':{k:measure(90,k,'deg') for k in ['map','field','automatic']}}];self.op([r])
 def test_roundtrip(self):
  r=self.record();self.op([r]);raw=json.dumps(self.s.geojson()).encode();decoded,_,_=self.s.decode_import(raw,'test.geojson');self.assertEqual(next(e for e in decoded if e['id']==r['id'])['data'],r['data'])
 def test_cannot_silently_reapply_undone(self):
  r=self.record();op=self.op([r]);self.s.undo({'operation_id':op['operation_id']});old=next(e for e in self.s.state(True)['entities'] if e['id']==r['id']);r['expected_rev']=old['rev']
  with self.assertRaises(Problem):self.op([r])
 def test_next_version(self):
  r=self.record();self.op([r]);v=self.record();v['data'].update(record_version=2,previous_record_id=r['id']);self.op([v])
if __name__=='__main__':unittest.main()
