"""Producer extension metadata stays tied to the frozen candidate."""
import copy
import json
import unittest
import threading
import urllib.request
import test_cuts as fixture
from novo_empacotador.operational_metadata import contract_plan
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.server import make_server


class OperationalMetadataTests(unittest.TestCase):
    setUp=fixture.CutTests.setUp
    tearDown=fixture.CutTests.tearDown

    def test_plan_is_deterministic_and_does_not_change_candidate(self):
        original=copy.deepcopy(self.candidate)
        plan=contract_plan(self.candidate)
        self.assertEqual(plan,contract_plan(self.candidate));self.assertEqual(original,self.candidate)
        self.assertEqual(plan['candidate_sha256'],digest(self.candidate))
        self.assertFalse(plan['operational']);self.assertFalse(plan['approval_granted'])

    def test_every_distributed_route_keeps_rank_cost_and_native_pair(self):
        plan=contract_plan(self.candidate)
        entries=plan['producer_route_ranking']['entries']
        self.assertEqual(len(entries),sum(len(pair['routes']) for pair in self.candidate['package']['pairs']))
        for pair in self.candidate['package']['pairs']:
            for i,route in enumerate(pair['routes']):
                self.assertIn({'route_id':route['id'],'pair_id':pair['id'],'rank':i+1,'equivalent_m':route['score']['equivalent_m'],'recommended':route['is_recommended']},entries)

    def test_versioned_timing_is_explicit_without_approving_native_texts(self):
        plan=contract_plan(self.candidate)
        self.assertEqual(plan['min_app_version'],'0.20.0')
        self.assertEqual(plan['navigation_phase_timing']['arrival_guidance'],'after_final_confirmation')
        self.assertNotIn('navigation_texts',plan);self.assertNotIn('voice_info',plan)

    def test_altered_candidate_cannot_export_metadata(self):
        candidate=copy.deepcopy(self.candidate);candidate['package']['pairs'][0]['routes'][0]['is_recommended']=False
        with self.assertRaises(ConfigurationError):contract_plan(candidate)

    def test_http_plan_is_readonly_and_matches_exact_candidate(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            before=self.w.catalogue()
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/operational-contract/{self.key}') as response:
                result=json.load(response)
            self.assertEqual(result,contract_plan(self.candidate));self.assertEqual(self.w.catalogue(),before)
        finally:server.shutdown();server.server_close();thread.join()
