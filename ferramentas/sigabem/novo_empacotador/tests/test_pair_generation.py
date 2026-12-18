"""Synthetic batch selection, native contexts, bounded coverage and API tests."""
import json
import threading
import urllib.request
import unittest
import test_workspace as fixture
from test_workspace import CONFIG, snapshot
from novo_empacotador.config import ConfigurationError
from novo_empacotador.pair_generation import plan_pairs
from novo_empacotador.workspace import Conflict
from novo_empacotador.server import make_server


def native():
    source = snapshot()
    source['localities'] = [{'id': value, 'name': value, 'destination_selection': 'included', 'review_status': 'confirmed'} for value in ('A', 'B', 'C')]
    source['pois'] = [{'id': 'a', 'source_node_id': 'o', 'served_locality_ids': ['A']},
        {'id': 'b', 'source_node_id': 'd', 'served_locality_ids': ['B']},
        {'id': 'c', 'source_node_id': 'm', 'served_locality_ids': ['C']}]
    return source


class PairGenerationTests(unittest.TestCase):
    setUp = fixture.WorkspaceTests.setUp
    tearDown = fixture.WorkspaceTests.tearDown
    wait = fixture.WorkspaceTests.wait

    def sources(self, source=None, text=None):
        return self.w.import_map(source or native()), self.w.import_configuration(text or CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=["A","B","C"]\npairs="all_directed"\n')

    def preview(self, source=None, text=None):
        mapped, config = self.sources(source, text)
        return self.w.preview_configured_pairs(mapped['key'], config['key'])

    def test_all_directed_has_both_directions_and_no_self_pairs(self):
        plan = self.preview()
        self.assertTrue(plan['ready']); self.assertEqual(plan['total_pairs'], 6)
        self.assertEqual({(p['origin_locality_id'],p['destination_locality_id']) for p in plan['pairs']}, {(a,b) for a in 'ABC' for b in 'ABC' if a != b})

    def test_multiple_accesses_expand_without_intra_locality_routes(self):
        source=native();source['pois'].append({'id':'a2','source_node_id':'m','served_locality_ids':['A']})
        plan=self.preview(source)
        self.assertTrue(plan['ready']);self.assertEqual(plan['total_pairs'],10)
        self.assertFalse(any(p['origin_locality_id']==p['destination_locality_id'] for p in plan['pairs']))

    def test_shared_access_keeps_distinct_locality_contexts(self):
        source=native();source['pois']=[{'id':'shared','source_node_id':'o','served_locality_ids':['A','B','C']}]
        plan=self.preview(source)
        self.assertEqual(plan['total_pairs'],6);self.assertTrue(plan['ready'])
        self.assertTrue(all(p['origin_id']==p['destination_id']=='shared' for p in plan['pairs']))

    def test_explicit_locality_pairs_are_directed_and_expand_accesses(self):
        source=native();source['pois'].append({'id':'a2','source_node_id':'m','served_locality_ids':['A']})
        text=CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=["A","B"]\npairs="explicit"\nexplicit_pairs=[{origin_id="A",destination_id="B"}]\n'
        plan=self.preview(source,text)
        self.assertTrue(plan['ready']);self.assertEqual(plan['total_pairs'],2)
        self.assertTrue(all(p['destination_id']=='b' for p in plan['pairs']))

    def test_empty_selection_never_falls_back(self):
        plan=self.preview(text=CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=[]\n')
        self.assertFalse(plan['ready']);self.assertEqual(plan['pairs'],[])

    def test_missing_or_unavailable_selected_access_blocks_whole_batch(self):
        source=native();source['pois'][0]['access_availability']='unavailable'
        plan=self.preview(source)
        self.assertFalse(plan['ready']);self.assertIn('selected_locality_without_eligible_access',[i['code'] for i in plan['issues']])

    def test_invalid_native_link_not_silently_excluded(self):
        source=native();source['pois'][0]['source_node_id']='absent'
        plan=self.preview(source)
        self.assertFalse(plan['ready']);self.assertEqual(plan['total_pairs'],6)
        self.assertIn('invalid_native_pair_context',[i['code'] for i in plan['issues']])

    def test_map_defaults_are_resolved_in_frozen_map(self):
        source=native();source['localities'][2]['destination_selection']='excluded'
        plan=self.preview(source,CONFIG+'\n[selection]\nmode="map_defaults"\n')
        self.assertTrue(plan['ready']);self.assertEqual(plan['total_pairs'],2)

    def test_role_permissions_are_honored_without_reverse_inference(self):
        source=native();source['pois'][0]['origin']=False
        plan=self.preview(source)
        self.assertTrue(plan['ready'])
        self.assertFalse(any(p['origin_id']=='a' for p in plan['pairs']))
        self.assertTrue(any(p['destination_id']=='a' for p in plan['pairs']))

    def test_pair_limit_is_exact_and_never_generates_partial_batch(self):
        source=native();source['pois']=[{'id':str(i),'source_node_id':'o'} for i in range(46)]
        mapped, config=self.sources(source,CONFIG)
        plan=self.w.preview_configured_pairs(mapped['key'],config['key'])
        self.assertEqual(plan['total_pairs'],2070);self.assertEqual(len(plan['pairs']),2000)
        self.assertFalse(plan['complete']);self.assertFalse(plan['ready'])
        with self.assertRaises(ConfigurationError):self.w.start_configured(mapped['key'],config['key'],plan['key'])
        self.assertFalse(self.w.jobs)

    def test_preview_is_deterministic_and_stale_key_cannot_start(self):
        mapped, config=self.sources()
        one=self.w.preview_configured_pairs(mapped['key'],config['key'])
        self.assertEqual(one,self.w.preview_configured_pairs(mapped['key'],config['key']))
        with self.assertRaises(Conflict):self.w.start_configured(mapped['key'],config['key'],'stale')
        self.assertFalse(self.w.jobs)

    def test_batch_candidate_contains_every_previewed_context(self):
        mapped, config=self.sources()
        plan=self.w.preview_configured_pairs(mapped['key'],config['key'])
        job=self.wait(self.w.start_configured(mapped['key'],config['key'],plan['key'])['key'])
        self.assertEqual(job['status'],'completed');self.assertEqual(job['total'],6)
        candidate=self.w.candidate(job['candidate_key'])
        self.assertEqual(len(candidate['package']['pairs']),6)
        self.assertEqual(len(candidate['report']['pairs']),6)

    def test_invalid_pair_modes_and_records_are_rejected(self):
        for suffix in ('pairs="unknown"','pairs="explicit"','pairs="explicit"\nexplicit_pairs=[{origin_id="A",destination_id="A"}]', 'explicit_pairs=[{origin_id="A",destination_id="B"},{origin_id="A",destination_id="B"}]'):
            with self.assertRaises(ConfigurationError):self.w.import_configuration(CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=["A","B"]\n'+suffix)

    def test_preview_and_batch_generation_through_http(self):
        mapped,config=self.sources();server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            def post(path,data):
                request=urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
                with urllib.request.urlopen(request) as response:return json.load(response)
            body={'map_key':mapped['key'],'configuration_key':config['key']}
            plan=post('/api/configured-pairs',body)
            job=post('/api/jobs/configured',{**body,'expected_plan_key':plan['key']})
            self.assertEqual(self.wait(job['key'])['status'],'completed')
        finally:server.shutdown();server.server_close();thread.join()
