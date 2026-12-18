"""Synthetic assessment history, policy, provenance and concurrency regressions."""
import copy, json, sys, threading, unittest, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.workspace import Conflict, Workspace
from novo_empacotador.assessment import compose
from novo_empacotador.server import make_server
import test_cuts


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        test_cuts.CutTests.setUp(self)
        self.plan = self.w.prepare_actions(self.key)
        self.story = self.w.prepare_narrative(self.plan['key'])
        self.report = self.w.prepare_inspection(self.story['key'])
        self.finding = self.report['report']['findings'][0]
    tearDown = test_cuts.CutTests.tearDown

    def change(self, status='reviewed', **values):
        return {'finding_id': self.finding['id'], 'status': status, 'note': 'Análise sintética registrada.',
                'evidence': ['Registro sintético de inspeção local'], **values}

    def save(self, revision=0, change=None, **values):
        return self.w.revise_inspection(self.report['key'], revision, [change or self.change()],
            values.get('actor', 'Revisor sintético'), values.get('reason', 'Conferência sintética'))

    def test_save_reopen_and_export_do_not_change_the_report_or_approve(self):
        original = copy.deepcopy(self.report)
        first = self.save()
        reopened = self.save(1, self.change('open', note='Reabrir para nova análise.', evidence=[]))
        self.assertEqual(first, self.w.inspection_review(first['key']))
        self.assertEqual(reopened['review']['parent_sha256'], first['sha256'])
        self.assertEqual(reopened['review']['assessments'][0]['status'], 'open')
        self.assertFalse(first['review']['approval_granted'])
        self.assertFalse(first['review']['operational'])
        self.assertEqual(self.w.inspection(self.report['key']), original)
        self.assertEqual(self.w.inspection_review_history(self.report['key'])['latest_revision'], 2)

    def test_annotating_one_occurrence_does_not_cover_other_occurrences(self):
        row = self.save()['review']
        self.assertEqual(row['summary']['with_annotation'], 1)
        self.assertEqual(row['summary']['without_annotation'], len(self.report['report']['findings'])-1)
        self.assertEqual(row['summary']['by_status'], {'reviewed': 1})

    def test_required_resolution_cannot_be_accepted_as_exception_or_removed_by_review(self):
        report = copy.deepcopy(self.report['report']); report['findings'][0]['level'] = 'require_resolution'
        with self.assertRaises(ConfigurationError):
            compose(self.report['key'], report, None, [self.change('accepted_exception')], 'Autor', 'Motivo', '2026-11-20T12:00:00+00:00')
        saved = compose(self.report['key'], report, None, [self.change()], 'Autor', 'Motivo', '2026-11-20T12:00:00+00:00')
        self.assertGreaterEqual(saved['review']['summary']['require_resolution_still_pending'], 1)

    def test_justified_exception_is_recorded_without_erasing_finding(self):
        saved = self.save(change=self.change('accepted_exception'))
        self.assertEqual(saved['review']['assessments'][0]['status'], 'accepted_exception')
        self.assertIn(self.finding, self.w.inspection(self.report['key'])['report']['findings'])

    def test_evidence_is_required_for_review_and_exception(self):
        for status in ('reviewed', 'accepted_exception'):
            with self.subTest(status=status), self.assertRaises(ConfigurationError):
                self.save(change=self.change(status, evidence=[]))
        self.assertEqual(self.w.inspection_review_history(self.report['key'])['latest_revision'], 0)

    def test_invalid_ids_statuses_metadata_and_evidence_are_rejected(self):
        invalid = [self.change(finding_id='other'), self.change(status='approved'), self.change(status=True),
            self.change(note=' '), self.change(note='x'*4001), self.change(evidence='file'),
            self.change(evidence=['repeat', 'repeat']), self.change(evidence=[' ']),
            {**self.change(), 'approval_granted': True}]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ConfigurationError): self.save(change=change)
        for values in ({'actor': ''}, {'reason': ''}):
            with self.assertRaises(ConfigurationError): self.save(**values)
        self.assertEqual(list((self.w.root/'inspection_reviews').iterdir()), [])

    def test_compare_and_swap_prevents_stale_writer_and_duplicate_batch(self):
        self.save()
        with self.assertRaises(Conflict): self.save()
        with self.assertRaises(ConfigurationError):
            self.w.revise_inspection(self.report['key'], 1, [self.change(), self.change()], 'Autor', 'Motivo')
        for revision in (True, -1, '1'):
            with self.assertRaises(ConfigurationError): self.save(revision=revision)
        self.assertEqual(self.w.inspection_review_history(self.report['key'])['latest_revision'], 1)

    def test_other_workspace_observes_latest_revision_and_conflicts(self):
        self.save()
        other = Workspace(self.w.root)
        with self.assertRaises(Conflict):
            other.revise_inspection(self.report['key'], 0, [self.change()], 'Outro', 'Motivo')

    def test_tampering_is_rejected_even_after_updating_outer_hash(self):
        saved = self.save()
        saved['review']['assessments'][0]['note'] = 'Tampered'
        saved['sha256'] = digest(saved['review'])
        self.w._path('inspection_reviews', saved['key']).write_text(json.dumps(saved), encoding='utf-8')
        with self.assertRaises(ConfigurationError): self.w.inspection_review(saved['key'])

    def test_missing_revision_is_not_silently_skipped(self):
        first = self.save(); second = self.save(1, self.change('needs_change'))
        self.w._path('inspection_reviews', first['key']).unlink()
        with self.assertRaises(ConfigurationError): self.w.inspection_review(second['key'])

    def test_new_report_does_not_inherit_annotations(self):
        original = self.save()
        cut = self.w.revise_cuts(self.key, 0, self.route, 2, 'insert', 'Autor', 'Novo corte sintético')
        story = self.w.prepare_narrative(cut['action_plan_key'])
        report = self.w.prepare_inspection(story['key'])
        self.assertEqual(self.w.inspection_review_history(report['key'])['latest_revision'], 0)
        self.assertEqual(self.w.inspection_review(original['key']), original)

    def test_http_review_history_download_and_stale_revision(self):
        server = make_server(self.w); thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        body = {'report_key': self.report['key'], 'expected_revision': 0, 'changes': [self.change()], 'actor': 'Autor', 'reason': 'Motivo'}
        def post():
            return urllib.request.urlopen(urllib.request.Request(url+'/api/revise-inspection', data=json.dumps(body).encode(),
                headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'}))
        try:
            with post() as response: saved = json.load(response)
            with urllib.request.urlopen(url+'/api/inspection-review-history/'+self.report['key']) as response:
                self.assertEqual(json.load(response)['latest_revision'], 1)
            with urllib.request.urlopen(url+'/api/inspection-reviews/'+saved['key']) as response:
                self.assertEqual(json.load(response), saved)
            with self.assertRaises(urllib.error.HTTPError) as error: post()
            self.assertEqual(error.exception.code, 409)
        finally: server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
