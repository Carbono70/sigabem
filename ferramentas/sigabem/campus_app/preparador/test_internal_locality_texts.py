import copy,unittest
import core,interconnection,internal_locality_texts as texts,visual_workflow as wf
from test_project_workflow import project

class InternalLocalityTests(unittest.TestCase):
    def shared(self):
        p=project();pois=p['source']['snapshot']['pois'];pois[1]['source_node_id']=pois[0]['source_node_id'];return p
    def test_shared_access_passes_workflow_and_bulk_does_not_generate_route(self):
        p=self.shared()
        for step in ('map','selection'):wf.approve(p,step,'Synthetic reviewer')
        r=wf.refresh_connections(p);wf.approve(p,'connections','Synthetic reviewer')
        self.assertEqual(r['shared_access'],2);self.assertEqual(wf.status(p)['next_step'],'routes')
        generated=core.add_all_routes(p)
        self.assertEqual(generated['shared_access'],2);self.assertEqual(generated['unavailable'],0);self.assertEqual(p['routes'],[])
        self.assertEqual(len(p['internal_locality_texts']['entries']),2)
        self.assertTrue(all(e['arrival_text']==e['departure_text']=='' for e in p['internal_locality_texts']['entries']))
        self.assertEqual(core.texts(p),[])
    def test_repeated_test_preserves_existing_drafts_source_and_audio(self):
        p=self.shared();p['audio']={'keep':{'reviewed':True}};before=copy.deepcopy(p['source'])
        r=interconnection.check(p);texts.prepare(p,r);e=p['internal_locality_texts']['entries'][0]
        texts.update(p,[{**e,'arrival_text':'Rascunho existente','departure_text':''}]);texts.prepare(p,r)
        self.assertEqual(p['internal_locality_texts']['entries'][0]['arrival_text'],'Rascunho existente')
        self.assertEqual(p['source'],before);self.assertEqual(p['audio'],{'keep':{'reviewed':True}})
    def test_equal_unknown_nodes_do_not_bypass_missing_graph_access(self):
        p=self.shared()
        for poi in p['source']['snapshot']['pois']:poi['source_node_id']='missing'
        r=interconnection.check(p);self.assertFalse(r['all_pairs_have_route']);self.assertEqual(r['shared_access'],0)
        self.assertTrue(all(x['status']=='access_pending' for x in r['pairs']))

if __name__=='__main__':unittest.main()
