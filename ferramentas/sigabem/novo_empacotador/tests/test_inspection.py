"""Synthetic traceability, revision isolation and HTTP inspection regressions."""
import copy
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.inspection import build_report
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.server import make_server
from test_scripting import editorial_config, make_candidate
import test_cuts


class InspectionTests(unittest.TestCase):
    setUp = test_cuts.CutTests.setUp
    tearDown = test_cuts.CutTests.tearDown

    def story(self):
        base = self.w.prepare_actions(self.key)
        return self.w.prepare_narrative(base['key'])

    def test_frozen_report_is_reproducible_without_changing_sources(self):
        story = self.story()
        candidate_before = copy.deepcopy(self.w.candidate(self.key))
        report = self.w.prepare_inspection(story['key'])
        self.assertEqual(report, self.w.prepare_inspection(story['key']))
        self.assertEqual(report, self.w.inspection(report['key']))
        self.assertEqual(self.w.candidate(self.key), candidate_before)
        self.assertEqual(report['report']['narrative_sha256'], story['sha256'])
        self.assertFalse(report['report']['approval_granted'])
        self.assertFalse(report['report']['operational'])
        self.assertFalse(report['report']['audio_synthesized'])

    def test_source_pointers_and_links_are_exact_and_counts_are_occurrences(self):
        story = self.story()
        report = self.w.prepare_inspection(story['key'])['report']
        self.assertEqual(report['counts']['occurrences'], len(report['findings']))
        self.assertEqual(sum(report['counts']['by_level'].values()), len(report['findings']))
        self.assertEqual(len({r['id'] for r in report['findings']}), len(report['findings']))
        planned = self.w.action_plan(story['base_plan_key'])['action_plan']['routes']
        for row in report['findings']:
            if row['source']['artifact'] == 'narrative':
                value = story['narrative']
                for token in row['source']['pointer'].strip('/').split('/'):
                    value = value[int(token)] if isinstance(value, list) else value[token]
                self.assertEqual(value, row['evidence'])
            target = row['target']
            if target['route_id']:
                route = next(r for r in planned if r['route_id'] == target['route_id'])
                self.assertTrue(set(target['segment_ids']) <= {s for section in route['sections'] for s in section['segment_ids']})
                if target['action_id']:
                    section = next(s for s in route['sections'] if s['section_id'] == target['section_id'])
                    self.assertIn(target['action_id'], [a['id'] for a in section['actions']])

    def test_declared_missing_policy_is_preserved(self):
        story = self.story()
        report = self.w.prepare_inspection(story['key'])['report']
        rows = [r for r in report['findings'] if r['code'] == 'native_text_unresolved']
        self.assertTrue(rows)
        self.assertTrue(all(r['level'] == 'require_review' and r['level_basis'] == 'declared_policy' for r in rows))

    def test_all_declared_policies_keep_their_meaning(self):
        for policy in ('require_resolution', 'require_review', 'report_only'):
            doc = editorial_config(); doc['navigation_texts']['missing_text_policy'] = policy
            candidate = make_candidate(self.source, doc)
            plan = prepare_action_plan(candidate, self.source)
            rows = build_report(candidate, plan, compose_narrative(candidate, plan))['findings']
            native = [r for r in rows if r['code'] == 'native_text_unresolved']
            self.assertTrue(native)
            self.assertTrue(all(r['level'] == policy for r in native))

    def test_cut_revision_reports_its_own_section_exceptions(self):
        original = self.w.prepare_inspection(self.story()['key'])
        cut = self.w.revise_cuts(self.key, 0, self.route, 2, 'insert', 'Autor sintético', 'Testar exceção de tamanho')
        story = self.w.prepare_narrative(cut['action_plan_key'])
        report = self.w.prepare_inspection(story['key'])
        exceptions = [r for r in report['report']['findings'] if r['code'] == 'segment_target_deviation']
        self.assertTrue(exceptions)
        self.assertEqual(report['report']['section_draft_sha256'], digest(cut['preparation']))
        self.assertTrue(all(r['target']['section_id'] in {s['id'] for route in cut['preparation']['routes'] for s in route['sections']} for r in exceptions))
        self.assertEqual(report, self.w.inspection(report['key']))
        self.assertEqual(original, self.w.inspection(original['key']))

    def test_wrong_section_artifact_is_rejected(self):
        story = self.story(); sections = copy.deepcopy(self.base['preparation'])
        sections['routes'][0]['sections'][0]['length_m'] += 1
        with self.assertRaises(ConfigurationError):
            build_report(self.candidate, self.w.action_plan(story['base_plan_key'])['action_plan'], story['narrative'], sections)

    def test_undistributed_route_is_not_redirected_to_another_route(self):
        candidate = copy.deepcopy(self.candidate)
        candidate['report']['pairs'][0]['pending'].append({'code': 'condition_not_fully_verifiable', 'route_id': 'not-distributed', 'segment_ids': ['e0']})
        candidate['package']['report_sha256'] = digest(candidate['report'])
        plan = prepare_action_plan(candidate, self.source)
        report = build_report(candidate, plan, compose_narrative(candidate, plan))
        row = next(r for r in report['findings'] if r['evidence'].get('route_id') == 'not-distributed')
        self.assertFalse(row['target']['available'])
        self.assertIsNone(row['target']['route_id'])

    def test_manual_revision_creates_a_new_report_and_preserves_the_old_one(self):
        story = self.story()
        old = self.w.prepare_inspection(story['key'])
        plan = self.w.action_plan(story['base_plan_key'])['action_plan']
        route = plan['routes'][0]; section = route['sections'][0]; action = section['actions'][0]
        review = self.w.revise_actions(story['base_plan_key'], 0, [{'kind': 'action_text',
            'route_id': route['route_id'], 'section_id': section['section_id'], 'action_id': action['id'],
            'text': 'Comando sintético para revisão.', 'presentation': 'at_action'}], 'Revisor sintético', 'Resolver lacuna sintética')
        revised_story = self.w.prepare_narrative(story['base_plan_key'], review['key'])
        new = self.w.prepare_inspection(revised_story['key'])
        self.assertNotEqual(old['key'], new['key'])
        def unresolved(report):
            return [r for r in report['report']['findings'] if r['code'] == 'action_without_narration' and r['target']['action_id'] == action['id']]
        self.assertTrue(unresolved(old)); self.assertFalse(unresolved(new))
        self.assertEqual(self.w.inspection(old['key']), old)
        self.assertFalse(new['report']['approval_granted'])

    def test_tampered_record_is_rejected_even_if_its_hash_is_updated(self):
        report = self.w.prepare_inspection(self.story()['key'])
        report['report']['findings'][0]['title'] = 'Tampered'
        report['sha256'] = digest(report['report'])
        self.w._path('inspections', report['key']).write_text(json.dumps(report), encoding='utf-8')
        with self.assertRaises(ConfigurationError): self.w.inspection(report['key'])

    def test_http_generation_and_download_preserve_original_report(self):
        story = self.story()
        server = make_server(self.w)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            request = urllib.request.Request(url+'/api/prepare-inspection', data=json.dumps({'narrative_key': story['key']}).encode(),
                headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'})
            with urllib.request.urlopen(request) as response: record = json.load(response)
            with urllib.request.urlopen(url+'/api/inspections/'+record['key']) as response: downloaded = json.load(response)
            self.assertEqual(record, downloaded)
            self.assertEqual(downloaded, self.w.inspection(record['key']))
        finally:
            server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
