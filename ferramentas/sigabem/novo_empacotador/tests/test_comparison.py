"""Synthetic exact-context comparison and immutable source regressions."""
import copy, json, sys, threading, unittest, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.comparison import compare
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.server import make_server
import test_assessment

CONTEXT = {'support_profile': 'visual', 'purpose': 'walking_guidance'}


class ComparisonTests(unittest.TestCase):
    setUp = test_assessment.AssessmentTests.setUp
    tearDown = test_assessment.AssessmentTests.tearDown

    def compare(self, old=None, new=None, context=None):
        return compare('a'*64, old or self.report['report'], 'b'*64,
                       new or copy.deepcopy(self.report['report']), CONTEXT, context or CONTEXT)

    def revised_report(self):
        plan = self.plan['action_plan']; route = plan['routes'][0]; section = route['sections'][0]; action = section['actions'][0]
        review = self.w.revise_actions(self.plan['key'], 0, [{'kind': 'action_text', 'route_id': route['route_id'],
            'section_id': section['section_id'], 'action_id': action['id'], 'text': 'Instrução sintética revisada.', 'presentation': 'at_action'}],
            'Autor sintético', 'Revisão sintética')
        story = self.w.prepare_narrative(self.plan['key'], review['key'])
        return self.w.prepare_inspection(story['key'])

    def test_identical_evidence_is_unchanged_without_approval(self):
        result = self.compare()
        self.assertTrue(all(row['status'] == 'unchanged_evidence' for row in result['groups']))
        self.assertEqual(result['summary']['source_occurrences'], len(self.report['report']['findings']))
        self.assertFalse(result['approval_granted']); self.assertFalse(result['assessments_transferred'])

    def test_collection_index_shift_does_not_invent_new_findings(self):
        modified = copy.deepcopy(self.report['report'])
        for row in modified['findings']:
            row['source']['pointer'] = row['source']['pointer'].replace('/0/', '/100/')
            row['id'] = row['id']+'-shifted'
        self.assertTrue(all(g['status'] == 'unchanged_evidence' for g in self.compare(new=modified)['groups']))

    def test_changed_evidence_or_policy_remains_a_distinct_comparison_state(self):
        modified = copy.deepcopy(self.report['report'])
        modified['findings'][0]['level'] = 'require_resolution'
        modified['findings'][0]['evidence']['detail'] = 'Nova evidência sintética'
        self.assertEqual(self.compare(new=modified)['summary']['groups_by_status']['changed_evidence'], 1)

    def test_missing_and_new_are_not_called_resolved(self):
        modified = copy.deepcopy(self.report['report'])
        modified['findings'][0]['code'] = 'new_synthetic_finding'
        result = self.compare(new=modified)
        self.assertEqual(result['summary']['groups_by_status']['new'], 1)
        self.assertEqual(result['summary']['groups_by_status']['no_longer_reported'], 1)
        self.assertNotIn('resolved', result['summary']['groups_by_status'])

    def test_multiple_candidates_require_manual_comparison(self):
        old = copy.deepcopy(self.report['report'])
        duplicate = copy.deepcopy(old['findings'][0]); duplicate['id'] += '-duplicate'
        duplicate['source']['pointer'] = duplicate['source']['pointer'].rsplit('/', 1)[0]+'/999'
        old['findings'].append(duplicate)
        ambiguous = [g for g in self.compare(old=old)['groups'] if g['status'] == 'ambiguous']
        self.assertEqual(len(ambiguous), 1)
        self.assertEqual(len(ambiguous[0]['source_findings']), 2)
        self.assertEqual(len(ambiguous[0]['destination_findings']), 1)

    def test_native_route_change_is_not_matched_by_name_or_code(self):
        modified = copy.deepcopy(self.report['report'])
        row = next(r for r in modified['findings'] if r['target']['route_id'])
        row['target']['route_id'] = 'another-native-route'
        result = self.compare(new=modified)
        self.assertIn('new', result['summary']['groups_by_status'])
        self.assertIn('no_longer_reported', result['summary']['groups_by_status'])

    def test_other_project_profile_purpose_and_same_report_are_rejected(self):
        other = copy.deepcopy(self.report['report']); other['map']['id'] = 'other-project'
        with self.assertRaises(ConfigurationError): self.compare(new=other)
        for context in ({**CONTEXT, 'support_profile': 'mobility'}, {**CONTEXT, 'purpose': 'other'}):
            with self.assertRaises(ConfigurationError): self.compare(context=context)
        with self.assertRaises(ConfigurationError):
            compare('a', self.report['report'], 'a', self.report['report'], CONTEXT, CONTEXT)

    def test_workbench_comparison_is_reproducible_and_preserves_sources(self):
        revised = self.revised_report(); original = copy.deepcopy(self.report)
        result = self.w.prepare_inspection_comparison(self.report['key'], revised['key'])
        self.assertEqual(result, self.w.prepare_inspection_comparison(self.report['key'], revised['key']))
        self.assertEqual(result, self.w.inspection_comparison(result['key']))
        self.assertEqual(self.w.inspection(self.report['key']), original)
        self.assertIn('no_longer_reported', result['comparison']['summary']['groups_by_status'])

    def test_assessments_are_not_transferred_to_destination(self):
        self.w.revise_inspection(self.report['key'], 0, [{'finding_id': self.finding['id'], 'status': 'needs_change',
            'note': 'Requer correção sintética.', 'evidence': []}], 'Autor', 'Motivo')
        revised = self.revised_report()
        self.w.prepare_inspection_comparison(self.report['key'], revised['key'])
        self.assertEqual(self.w.inspection_review_history(revised['key'])['latest_revision'], 0)
        self.assertEqual(self.w.inspection_review_history(self.report['key'])['latest_revision'], 1)

    def test_catalogue_marks_bad_records_without_hiding_good_sources(self):
        bad = self.w.root/'inspections'/('0'*64+'.json'); bad.write_text('null', encoding='utf-8')
        catalogue = self.w.inspection_sources()
        self.assertEqual([row['key'] for row in catalogue['reports']], [self.report['key']])
        self.assertEqual(len(catalogue['issues']), 1)

    def test_tampered_comparison_cannot_be_accepted_by_rehashing(self):
        revised = self.revised_report()
        result = self.w.prepare_inspection_comparison(self.report['key'], revised['key'])
        result['comparison']['groups'][0]['status'] = 'resolved'
        result['sha256'] = digest(result['comparison'])
        self.w._path('inspection_comparisons', result['key']).write_text(json.dumps(result), encoding='utf-8')
        with self.assertRaises(ConfigurationError): self.w.inspection_comparison(result['key'])

    def test_http_comparison_and_download(self):
        revised = self.revised_report(); server = make_server(self.w)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            request = urllib.request.Request(url+'/api/compare-inspections', data=json.dumps({
                'source_key': self.report['key'], 'destination_key': revised['key']}).encode(),
                headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'})
            with urllib.request.urlopen(request) as response: result = json.load(response)
            with urllib.request.urlopen(url+'/api/inspection-comparisons/'+result['key']) as response:
                self.assertEqual(json.load(response), result)
            with urllib.request.urlopen(url+'/api/inspection-sources') as response:
                self.assertEqual(len(json.load(response)['reports']), 2)
        finally: server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
