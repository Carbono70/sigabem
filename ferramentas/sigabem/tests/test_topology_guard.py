import unittest,tempfile,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
A=[-43.133,-22.899];B=[-43.1329,-22.899];C=[-43.133,-22.8989]
class TopologyTests(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.s=Store(Path(self.temp.name)/'db')
 def tearDown(self):self.temp.cleanup()
 def op(self,c):return self.s.operate({'id':uid(),'changes':c})
 def route(self,id,a,b,n=None):return {'id':id,'kind':'feature','layer_id':'rotas','expected_rev':0,'data':{'type':'route','geometry':{'type':'LineString','coordinates':[a,b]},'nodeA':n}}
 def fixture(self):
  self.op([{'id':'n','kind':'node','expected_rev':0,'data':{'coordinate':A}},self.route('a',A,B,'n'),self.route('b',A,C,'n'),{'id':'test-poi','kind':'feature','layer_id':'poi-simbolos','expected_rev':0,'data':{'type':'point','geometry':{'type':'Point','coordinates':B},'navigation_node_id':'n'}}])
 def test_node_move_and_poi_position_preserved(self):
  self.fixture();p=[A[0]+.00001,A[1]];self.op([{'id':'n','kind':'node','expected_rev':1,'data':{'coordinate':p}}]);es={e['id']:e for e in self.s.state()['entities']};self.assertEqual(es['a']['data']['geometry']['coordinates'][0],p);self.assertEqual(es['b']['data']['geometry']['coordinates'][0],p);self.assertEqual(es['test-poi']['data']['geometry']['coordinates'],B)
 def test_explicit_precision_not_proximity(self):
  self.fixture();e=next(e for e in self.s.state()['entities'] if e['id']=='a');e['data']['geometry']['coordinates'][0]=[A[0]+1e-14,A[1]];self.op([{**e,'expected_rev':e['rev']}]);self.op([self.route('unlinked',A,B)]);es={e['id']:e for e in self.s.state()['entities']};self.assertIsNone(es['unlinked']['data']['nodeA']);self.assertEqual(es['a']['data']['geometry']['coordinates'][0],es['n']['data']['coordinate'])
 def test_missing_link_and_delete_rejected(self):
  self.fixture()
  with self.assertRaises(Problem):self.op([{'id':'n','expected_rev':1,'deleted':True}])
  with self.assertRaises(Problem):self.op([{'id':'p2','kind':'feature','layer_id':'poi-simbolos','data':{'type':'point','geometry':{'type':'Point','coordinates':B},'navigation_node_id':'missing'}}])
 def test_filtered_export_import_poi_link(self):
  self.fixture();raw=self.s.geojson('poi-simbolos');records,_,_=self.s.decode_import(json.dumps(raw).encode(),'x.geojson');by={e['id']:e for e in records};self.assertIn('n',by);self.assertEqual(by['test-poi']['data']['navigation_node_id'],'n')
if __name__=='__main__':unittest.main()
