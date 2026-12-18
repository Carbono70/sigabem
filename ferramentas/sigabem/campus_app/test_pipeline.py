import copy,json,tempfile,unittest,wave
from pathlib import Path
from compile_map import build_graph,alternatives,components,compile_snapshot
from generate_audio import cached_valid,key_for
from package_bundle import validate

def segment(id,a,b):return {'id':id,'geometry':{'type':'LineString','coordinates':[a,b]},'piso_tatil':True,'number':id}
class PipelineTests(unittest.TestCase):
    def test_bundle_rejects_missing_reference(self):
        p={'format':'campus-accessible-navigation','schema_version':1,'pois':[{'id':'A'},{'id':'B'}],'audio':[],'instructions':[],
           'routes':[{'id':'r','origin':'A','destination':'B','status':'draft','eligible':False,'instruction_ids':['missing']}]}
        with self.assertRaises(ValueError):validate(p)
    def test_bundle_rejects_draft_eligible(self):
        p={'format':'campus-accessible-navigation','schema_version':1,'pois':[{'id':'A'},{'id':'B'}],'audio':[],'instructions':[],
           'routes':[{'id':'r','origin':'A','destination':'B','status':'draft','eligible':True,'instruction_ids':[]}]}
        with self.assertRaises(ValueError):validate(p)
    def test_bundle_rejects_path_traversal(self):
        p={'format':'campus-accessible-navigation','schema_version':1,'pois':[],'routes':[],'instructions':[],
           'audio':[{'id':'a','path':'audio/../../secret'}]}
        with self.assertRaises(ValueError):validate(p)
    def test_no_proximity_join(self):
        s={'nodes':{},'segments':[segment('1',[0,0],[1,0]),segment('2',[1.00000001,0],[2,0])]}
        g,_,_,_=build_graph(s);self.assertEqual(len(set(components(g).values())),2)
    def test_inconsistent_node_is_excluded(self):
        seg=segment('1',[0,0],[1,0]);seg['nodeA']='n'
        g,_,_,issues=build_graph({'nodes':{'n':[0,1]},'segments':[seg]})
        self.assertFalse(g);self.assertEqual(issues[0]['issue'],'node_coordinate_mismatch')
    def test_crossing_lines_are_not_joined(self):
        s={'nodes':{},'segments':[segment('1',[0,0],[1,1]),segment('2',[0,1],[1,0])]}
        g,_,_,_=build_graph(s);self.assertEqual(len(set(components(g).values())),2)
    def test_identical_coordinates_do_not_merge_distinct_endpoints(self):
        s={'nodes':{},'segments':[segment('1',[0,0],[1,0]),segment('2',[1,0],[2,0])]}
        g,_,_,_=build_graph(s);self.assertEqual(len(set(components(g).values())),2)
    def test_explicit_node_roundoff(self):
        a=segment('1',[0,0],[1,0]);b=segment('2',[1+1e-14,0],[2,0]);a['nodeB']='n';b['nodeA']='n'
        g,_,_,_=build_graph({'nodes':{'n':[1,0]},'segments':[a,b]});self.assertEqual(len(set(components(g).values())),1)
    def test_poi_link_takes_precedence_over_visual_position(self):
        edge=segment('1',[0,0],[.001,0]);edge.update(nodeA='n1',nodeB='n2')
        s={'revision':1,'nodes':{'n1':[0,0],'n2':[.001,0]},'segments':[edge],
           'pois':[{'id':'A','source_id':'a','coordinates':[0,0],'active':True,'destination':True,'source_node_id':'n2'},
                   {'id':'B','source_id':'b','coordinates':[0,0],'active':True,'destination':True,'source_node_id':'n1'}]}
        p,a=compile_snapshot(s);self.assertEqual(a['entrances'][0]['explicit_node'],'node:n2');self.assertGreater(p['routes'][0]['distance_m'],100);self.assertFalse(p['routes'][0]['eligible']);self.assertEqual(a['pairs'][0]['status'],'connected_explicit_entrances');self.assertEqual(p['routes'][0]['conditions'][0]['status'],'documented')
    def test_loopless_alternatives_distinct(self):
        g={'a':[('b','ab',1),('c','ac',1)],'b':[('a','ab',1),('d','bd',1)],'c':[('a','ac',1),('d','cd',2)],'d':[('b','bd',1),('c','cd',2)]}
        paths=alternatives(g,'a','d',3);self.assertEqual(len(paths),2)
        self.assertEqual([p['cost'] for p in paths],[2,3]);self.assertTrue(all(len(p['nodes'])==len(set(p['nodes'])) for p in paths))
    def test_nearest_access_never_approved(self):
        s={'revision':1,'nodes':{},'segments':[segment('1',[0,0],[0.001,0])],
            'pois':[{'id':x,'source_id':x,'coordinates':c,'active':True,'destination':True} for x,c in [('A',[0,0]),('B',[0.001,0])]]}
        p,a=compile_snapshot(s);self.assertEqual(len(p['routes']),2)
        self.assertTrue(all(not r['eligible'] and r['status']=='draft' for r in p['routes']));self.assertEqual(p['instructions'],[])
    def test_audio_identity_changes(self):
        self.assertNotEqual(key_for('um','m','c',1),key_for('dois','m','c',1))
        self.assertNotEqual(key_for('um','m','c',1),key_for('um','new','c',1))
    def test_corrupt_audio_not_reused(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'x.wav';f.write_bytes(b'broken');f.with_suffix('.sha256').write_text('0'*64)
            self.assertFalse(cached_valid(f))
if __name__=='__main__':unittest.main()
