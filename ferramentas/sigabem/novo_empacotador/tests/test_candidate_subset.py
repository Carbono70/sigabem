import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from test_routes import Graph,edge,configure,document,request,build_candidate
from novo_empacotador.candidate_subset import project,verify
from novo_empacotador.contract import validate_candidate
from novo_empacotador.config import ConfigurationError

class CandidateSubsetTests(unittest.TestCase):
    def source(self):
        graph=Graph(['o','a','d'],[edge('t1','o','a',30),edge('t2','a','d',30),edge('short',length=5,piso_tatil=False)])
        candidate=build_candidate(graph,configure(document()),[request()])
        routes=candidate['package']['pairs'][0]['routes'];assert len(routes)==2
        return candidate,routes[1]['id']
    def test_preserves_recommendation_paths_pairs_and_search_evidence(self):
        parent,excluded=self.source();before=copy.deepcopy(parent)
        child=project(parent,[excluded],parent_key='source',actor='Teste',reason='Aguardar conferência')
        self.assertTrue(validate_candidate(child));self.assertTrue(verify(child,parent,parent_key='source'))
        pair=child['package']['pairs'][0]
        self.assertEqual(pair['request'],parent['package']['pairs'][0]['request'])
        self.assertEqual(pair['routes'],parent['package']['pairs'][0]['routes'][:1])
        self.assertEqual(len(child['preparation_plan']),1)
        removed=next(r for r in child['report']['pairs'][0]['candidate_inventory'] if r['id']==excluded)
        self.assertFalse(removed['selected']);self.assertTrue(removed['oriented_segments'])
        self.assertEqual(child['package']['configuration'],parent['package']['configuration']);self.assertEqual(parent,before)
    def test_refuses_recommended_unknown_or_duplicate_exclusions(self):
        parent,excluded=self.source();recommended=parent['package']['pairs'][0]['recommended_route_id']
        for ids in [[recommended],['foreign'],[excluded,excluded],[]]:
            with self.assertRaises(ConfigurationError):project(parent,ids,parent_key='source',actor='Teste',reason='Teste')
    def test_replay_rejects_changed_route_even_with_self_consistent_digest(self):
        from novo_empacotador.config import digest
        parent,excluded=self.source();child=project(parent,[excluded],parent_key='source',actor='Teste',reason='Teste')
        child['package']['pairs'][0]['routes'][0]['distance_m']+=1
        with self.assertRaises(ConfigurationError):verify(child,parent,parent_key='source')
    def test_same_inputs_are_reproducible_and_no_approval_is_added(self):
        parent,excluded=self.source();kwargs=dict(parent_key='source',actor='Teste',reason='Teste')
        child=project(parent,[excluded],**kwargs)
        self.assertEqual(child,project(parent,[excluded],**kwargs))
        self.assertFalse(child['report']['distribution_selection']['approval_granted'])
        self.assertTrue(all(s=='not_evaluated' for s in child['package']['approval'].values()))

if __name__=='__main__':unittest.main()
