"""Synthetic regressions for malformed inputs and the current web template."""
import json
import sys
import tomllib
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, configure
import test_workspace as fixtures


class InputReviewTests(unittest.TestCase):
    setUp = fixtures.WorkspaceTests.setUp
    tearDown = fixtures.WorkspaceTests.tearDown

    def test_malformed_access_records_are_rejected_before_archiving(self):
        for record in (None, 'access', [], 1):
            source = fixtures.snapshot()
            source['pois'] = [record]
            with self.subTest(record=record), self.assertRaises(ConfigurationError):
                self.w.import_map(source)
        self.assertEqual(self.w.catalogue()['maps'], [])

    def test_malformed_pair_is_rejected_before_starting_a_job(self):
        config = configure(tomllib.loads(fixtures.CONFIG))
        for pair in (None, [], 'pair', {'origin_id': [], 'destination_id': 'destination'}):
            with self.subTest(pair=pair), self.assertRaises(ConfigurationError):
                self.w._requests(fixtures.snapshot(), config, [pair])
        self.assertEqual(self.w.jobs, {})

    def test_configuration_tables_cannot_be_scalar_or_array(self):
        for field in ('origin', 'selection', 'recommendation', 'adjustments', 'sections', 'editorial', 'navigation_texts'):
            for value in (False, [], 'invalid'):
                doc = tomllib.loads(fixtures.CONFIG)
                doc[field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ConfigurationError):
                    configure(doc)
        with self.assertRaises(ConfigurationError):
            configure([])

    def test_invalid_library_records_do_not_hide_healthy_versions(self):
        healthy = self.w.import_configuration(fixtures.CONFIG)
        for index, value in enumerate((None, [], {}, {'key': 'wrong', 'revision': 'one'})):
            path = self.w.root / 'configurations' / (str(index)*32 + '.json')
            path.write_text(json.dumps(value), encoding='utf-8')
        catalogue = self.w.catalogue()
        self.assertEqual([row['key'] for row in catalogue['configurations']], [healthy['key']])
        self.assertEqual(len(catalogue['issues']), 4)


class HttpInputReviewTests(unittest.TestCase):
    setUp = fixtures.HttpTests.setUp
    tearDown = fixtures.HttpTests.tearDown
    send = fixtures.HttpTests.send

    def test_template_includes_current_approved_narrative_expressions(self):
        with urllib.request.urlopen(self.url + '/api/template') as response:
            template = json.load(response)
        doc = tomllib.loads(template['toml'])
        self.assertIn('metric_distance', doc['editorial']['templates'])
        self.assertIn('checkpoint_reference', doc['editorial']['templates'])
        configure(doc, tomllib.loads(template['adjustments_toml']))

    def test_ambiguous_json_and_nonfinite_numbers_are_rejected(self):
        for raw in (b'{"snapshot": {}, "snapshot": null}', b'{"snapshot": NaN}', b'{"snapshot": Infinity}', b'{"snapshot": 1e999}'):
            request = urllib.request.Request(self.url + '/api/maps', data=raw,
                headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'})
            with self.subTest(raw=raw), self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request)
            self.assertEqual(error.exception.code, 400)
            message = json.load(error.exception)['error']
            self.assertRegex(message, 'JSON')
        self.assertEqual(self.w.catalogue()['maps'], [])

    def test_bad_map_and_configuration_return_json_without_losing_the_service(self):
        source = fixtures.snapshot()
        source['pois'] = [None]
        for path, value in (('/api/maps', {'snapshot': source}),
                            ('/api/configurations', {'toml': fixtures.CONFIG + '\norigin = false\n'})):
            # Put the invalid origin at the root, before the first TOML table.
            if path.endswith('configurations'):
                value['toml'] = fixtures.CONFIG.replace('[calculation]', 'origin = false\n[calculation]')
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                self.send(path, value)
            self.assertEqual(error.exception.code, 400)
            self.assertIsInstance(json.load(error.exception)['error'], str)
        with urllib.request.urlopen(self.url + '/api/health') as response:
            self.assertEqual(response.status, 200)
        self.assertEqual(self.w.catalogue()['maps'], [])
        self.assertEqual(self.w.catalogue()['configurations'], [])


if __name__ == '__main__':
    unittest.main()
