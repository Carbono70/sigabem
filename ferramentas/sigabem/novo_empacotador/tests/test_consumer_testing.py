"""Synthetic failure, cancellation, provenance and coverage orchestration tests."""
import copy, json, sys, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.consumer_testing import ConsumerTests, TestBusy, BASE, SERVICE, WORKER, file_sha, validate_result, expected_preview
from novo_empacotador.server import make_server
import test_assessment


class ConsumerTestsTests(unittest.TestCase):
    def setUp(self):
        test_assessment.AssessmentTests.setUp(self)
        self.dossier = self.w.prepare_dossier(self.report['key'])
        self.env = {'ready': True, 'issues': [], 'runtime': {}, 'consumer': {'base': BASE, 'service': SERVICE,
            'version': 'synthetic', 'build_sha256': 'a'*64}, 'engine': {'worker_sha256': file_sha(WORKER)}}
    def tearDown(self):
        self.w.consumer_tests.close(); test_assessment.AssessmentTests.tearDown(self)

    def manager(self, executor, probe=None):
        manager = ConsumerTests(self.w, probe or (lambda: copy.deepcopy(self.env)), executor)
        self.w.consumer_tests = manager
        return manager

    def wait(self, manager, key):
        for _ in range(400):
            job = manager.job(key)
            if job['status'] not in ('queued', 'running'): return job
            time.sleep(.01)
        self.fail('Synthetic consumer job did not finish')

    def fail(self, *args): raise OSError('Synthetic engine failure')

    def test_engine_failure_is_archived_before_job_is_terminal(self):
        manager = self.manager(self.fail); original = self.w._write; observed = []
        def write(kind, key, record):
            if kind == 'consumer_runs': observed.append(manager.job(key)['status'])
            return original(kind, key, record)
        self.w._write = write
        key = manager.start(self.dossier['key'])['key']; job = self.wait(manager, key)
        self.assertEqual(job['status'], 'failed'); self.assertEqual(job['record_key'], key)
        self.assertEqual(observed, ['running'])
        record = manager.record(key)
        self.assertIn('Synthetic engine failure', record['run']['result']['checks'][0]['message'])
        self.assertFalse(record['run']['approval_granted']); self.assertFalse(record['run']['audio_tested'])

    def test_missing_environment_prevents_any_engine_execution(self):
        called = []
        manager = self.manager(lambda *args: called.append(True), lambda: {**self.env, 'ready': False, 'issues': ['Synthetic missing browser']})
        with self.assertRaises(ConfigurationError): manager.start(self.dossier['key'])
        self.assertFalse(called); self.assertFalse(manager.jobs)

    def test_remote_target_is_refused_even_if_probe_claims_ready(self):
        changed = copy.deepcopy(self.env); changed['consumer']['base'] = 'https://example.invalid'
        manager = self.manager(self.fail, lambda: changed)
        with self.assertRaises(ConfigurationError): manager.start(self.dossier['key'])
        self.assertFalse(manager.jobs)

    def test_build_change_is_recorded_and_cannot_consolidate_stale_results(self):
        calls = []
        def probe():
            env = copy.deepcopy(self.env)
            if calls: env['consumer']['build_sha256'] = 'b'*64
            calls.append(True); return env
        def engine(job, sha, env):
            expected = expected_preview((manager.folder(job['key'])/'preview.json').read_bytes())
            return manager.failure(job, sha, expected, 'Synthetic check failure')
        manager = self.manager(engine, probe)
        key = manager.start(self.dossier['key'])['key']; self.wait(manager, key)
        body = manager.record(key)['run']
        self.assertEqual(body['result']['status'], 'failed')
        self.assertIn('mudou', body['result']['checks'][0]['message'])
        self.assertNotEqual(body['consumer']['build_sha256'], body['environment_after']['consumer']['build_sha256'])

    def test_concurrent_start_is_refused_and_cancellation_is_pinned(self):
        entered = threading.Event(); release = threading.Event()
        def engine(*args):
            entered.set(); release.wait(5); raise OSError('Synthetic interrupted engine')
        manager = self.manager(engine); first = manager.start(self.dossier['key'])
        try:
            self.assertTrue(entered.wait(2))
            with self.assertRaises(TestBusy): manager.start(self.dossier['key'])
            manager.cancel(first['key']); release.set(); done = self.wait(manager, first['key'])
            self.assertEqual(done['status'], 'cancelled')
            self.assertEqual(manager.record(first['key'])['run']['dossier_key'], self.dossier['key'])
            with self.assertRaises(TestBusy): manager.cancel(first['key'])
        finally: release.set()

    def test_unbound_or_empty_success_is_replaced_by_an_engine_failure(self):
        manager = self.manager(lambda *args: {'status': 'passed'})
        key = manager.start(self.dossier['key'])['key']; done = self.wait(manager, key)
        self.assertEqual(done['status'], 'failed')
        self.assertIn('fontes', manager.record(key)['run']['result']['checks'][0]['message'])

    def test_input_corruption_and_tampered_record_are_detected(self):
        manager = self.manager(self.fail); key = manager.start(self.dossier['key'])['key']; self.wait(manager, key)
        path = manager.folder(key)/'preview.json'; original = path.read_bytes(); path.write_bytes(original+b' ')
        with self.assertRaises(ConfigurationError): manager.record(key)
        path.write_bytes(original)
        record = manager.record(key); record['run']['approval_granted'] = True
        record['sha256'] = digest(record['run'])
        self.w._path('consumer_runs', key).write_text(json.dumps(record), encoding='utf-8')
        with self.assertRaises(ConfigurationError): manager.record(key)

    def test_evidence_and_job_paths_cannot_escape_the_run(self):
        manager = self.manager(self.fail); key = manager.start(self.dossier['key'])['key']; self.wait(manager, key)
        for name in ('../preview.json', 'preview.json', 'not-declared.png'):
            with self.assertRaises(ConfigurationError): manager.evidence(key, name)
        for invalid in ('../outside', 'a'*64, '', None):
            with self.assertRaises(ConfigurationError): manager.job(invalid)

    def test_artifact_failure_is_not_mistaken_for_a_passing_run(self):
        manager = self.manager(self.fail)
        key = 'b'*32; folder = manager.folder(key); folder.mkdir()
        (folder/'desktop.png').write_bytes(b'not a png')
        with self.assertRaises(ConfigurationError): manager.artifacts(key, ['desktop.png'])
        with self.assertRaises(ConfigurationError): manager.artifacts(key, ['../desktop.png'])

    def test_persistence_failure_does_not_leave_a_running_job_or_fake_record(self):
        manager = self.manager(self.fail); original = self.w._write
        def write(kind, key, record):
            if kind == 'consumer_runs': raise OSError('Synthetic full disk')
            return original(kind, key, record)
        self.w._write = write
        key = manager.start(self.dossier['key'])['key']; done = self.wait(manager, key)
        self.assertEqual(done['status'], 'failed'); self.assertIsNone(done['record_key'])
        self.assertEqual(done['phase'], 'archive_failed'); self.assertIn('Synthetic full disk', done['error'])

    def test_partial_coverage_cannot_claim_complete_success(self):
        expected = {'routes': {'r': 'p'}, 'sections': {('r', 's')}, 'empty_pairs': set()}
        result = {'format': 'sigabem.consumer-probe/1', 'run_id': 'a'*32, 'dossier_key': 'b'*64,
            'preview_sha256': 'c'*64, 'status': 'passed', 'checks': [], 'coverage': {'complete': True},
            'blocked_requests': [], 'browser_errors': [], 'evidence_files': ['desktop.png', 'mobile.png']}
        with self.assertRaises(ConfigurationError): validate_result(result, 'a'*32, 'b'*64, 'c'*64, expected)

    def test_shared_section_ids_are_scoped_by_route_and_not_counted_twice(self):
        expected = {'routes': {'r1': 'p', 'r2': 'p'}, 'sections': {('r1', 's'), ('r2', 's')}, 'empty_pairs': set(),
            'segments_by_route': {'r1': ['e'], 'r2': ['e']}, 'segments_by_section': {('r1', 's'): ['e'], ('r2', 's'): ['e']}}
        result = {'format': 'sigabem.consumer-probe/1', 'run_id': 'a'*32, 'dossier_key': 'b'*64, 'preview_sha256': 'c'*64,
            'status': 'failed', 'checks': [{'id': 'check-0001', 'code': 'section_view', 'status': 'failed',
            'target': {'pair_id': 'p', 'route_id': 'r1', 'section_id': 's', 'segment_ids': ['e']}, 'evidence': []}],
            'coverage': {'routes_planned': 2, 'sections_planned': 2, 'empty_pairs_planned': 0,
                'routes_checked': 0, 'sections_checked': 1, 'empty_pairs_checked': 0, 'complete': False}}
        validate_result(result, 'a'*32, 'b'*64, 'c'*64, expected)
        duplicate = copy.deepcopy(result['checks'][0]); duplicate['id'] = 'check-0002'; result['checks'].append(duplicate)
        with self.assertRaises(ConfigurationError): validate_result(result, 'a'*32, 'b'*64, 'c'*64, expected)

    def test_wrong_segment_links_are_refused_even_on_a_known_route(self):
        expected = {'routes': {'r': 'p'}, 'sections': set(), 'segments_by_route': {'r': ['native']}, 'segments_by_section': {}, 'empty_pairs': set()}
        result = {'format': 'sigabem.consumer-probe/1', 'run_id': 'a'*32, 'dossier_key': 'b'*64, 'preview_sha256': 'c'*64,
            'status': 'failed', 'checks': [{'id': 'check-0001', 'code': 'route_view', 'status': 'failed',
            'target': {'pair_id': 'p', 'route_id': 'r', 'section_id': None, 'segment_ids': ['foreign']}, 'evidence': []}]}
        with self.assertRaises(ConfigurationError): validate_result(result, 'a'*32, 'b'*64, 'c'*64, expected)

    def test_history_survives_manager_restart_without_rerunning_browser(self):
        manager = self.manager(self.fail); key = manager.start(self.dossier['key'])['key']; self.wait(manager, key)
        other = ConsumerTests(self.w, lambda: self.env, lambda *args: self.fail('must not run'))
        self.assertEqual(other.job(key)['status'], 'failed')
        self.assertEqual(other.history(self.dossier['key'])['runs'][0]['key'], key)

    def test_http_environment_start_status_history_and_report(self):
        manager = self.manager(self.fail); server = make_server(self.w)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(url+'/api/consumer-test-environment') as response:
                self.assertNotIn('runtime', json.load(response))
            request = urllib.request.Request(url+'/api/consumer-tests', data=json.dumps({'dossier_key': self.dossier['key']}).encode(),
                headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'})
            with urllib.request.urlopen(request) as response: job = json.load(response)
            self.wait(manager, job['key'])
            with urllib.request.urlopen(url+'/api/consumer-test-runs/'+job['key']) as response:
                self.assertEqual(json.load(response)['run']['dossier_key'], self.dossier['key'])
            with urllib.request.urlopen(url+'/api/consumer-test-history/'+self.dossier['key']) as response:
                self.assertEqual(len(json.load(response)['runs']), 1)
        finally: server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
