import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'novo_empacotador/tests'))
from test_actions import source_shape
from test_scripting import make_candidate,add_reference
from novo_empacotador import scripting
from novo_empacotador.config import ConfigurationError

class ReferenceContext(unittest.TestCase):
    def fixture(self):
        snapshot=source_shape();add_reference(snapshot)
        candidate=make_candidate(snapshot)
        route=candidate['package']['pairs'][0]['routes'][0]
        section={'end_offset':4,'end_node':'n4'}
        return snapshot,route,section

    def test_outputs_match_and_index_is_built_once(self):
        snapshot,route,section=self.fixture()
        expected=scripting.native_reference_candidates(snapshot,route,section)
        self.assertTrue(expected)
        with patch.object(scripting,'_entities',wraps=scripting._entities) as index:
            context=scripting.build_reference_context(snapshot)
            for _ in range(3):self.assertEqual(scripting.native_reference_candidates(snapshot,route,section,context=context),expected)
            self.assertEqual(index.call_count,1)

    def test_context_cannot_cross_source_or_revision(self):
        snapshot,route,section=self.fixture();context=scripting.build_reference_context(snapshot)
        with self.assertRaises(ConfigurationError):scripting.native_reference_candidates(copy.deepcopy(snapshot),route,section,context=context)
        snapshot['revision']+=1
        with self.assertRaises(ConfigurationError):scripting.native_reference_candidates(snapshot,route,section,context=context)

    def test_validation_results_are_not_cached(self):
        snapshot,route,section=self.fixture();context=scripting.build_reference_context(snapshot)
        self.assertEqual(scripting.native_reference_candidates(snapshot,route,section,context=context)[0]['issues'],[])
        source=next(e for e in snapshot['editor_records'] if e['id']=='e3')
        source['data']['piso']='Changed after index creation'
        result=scripting.native_reference_candidates(snapshot,route,section,context=context)
        self.assertIn('reference_segment_hash_stale',result[0]['issues'])
        ref=next(e for e in snapshot['editor_records'] if e['id']=='transition')
        ref['data']['review_status']='draft'
        result=scripting.native_reference_candidates(snapshot,route,section,context=context)
        self.assertIn('physical_reference_review_pending',result[0]['issues'])

if __name__=='__main__':unittest.main()
