"""Synthetic bounded ZIP, exact selection and portable evidence regressions."""
import base64, copy, io, json, struct, sys, threading, time, unittest, urllib.request, warnings, zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.dossier import validate, encoded, sha
from novo_empacotador.server import make_server
from novo_empacotador.workspace import set_toml
import test_assessment
import test_comparison


def rewrite(data, replacements=None, extra=None, refresh=False, manifest_update=None):
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    files.update(replacements or {})
    if refresh:
        manifest = json.loads(files['manifest.json'])
        for entry in manifest['files']:
            entry['sha256'] = sha(files[entry['name']]); entry['size'] = len(files[entry['name']])
        if manifest_update: manifest_update(manifest)
        files['manifest.json'] = encoded(manifest)
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items(): archive.writestr(name, raw)
        if extra: archive.writestr(*extra)
    return output.getvalue()


class DossierTests(unittest.TestCase):
    setUp = test_assessment.AssessmentTests.setUp
    tearDown = test_assessment.AssessmentTests.tearDown
    change = test_assessment.AssessmentTests.change
    save = test_assessment.AssessmentTests.save
    revised_report = test_comparison.ComparisonTests.revised_report

    def basic(self):
        record = self.w.prepare_dossier(self.report['key'])
        return record, self.w.dossier_archive(record['key'])

    def test_basic_archive_reproduces_report_and_original_configuration(self):
        before = copy.deepcopy(self.report); record, data = self.basic(); checked = validate(data)
        self.assertTrue(checked['valid']); self.assertEqual(checked['dossier_key'], record['key'])
        self.assertEqual(self.w.dossier(record['key']), record)
        self.assertEqual(self.w.inspection(self.report['key']), before)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIn('current/sections.json', archive.namelist())
            self.assertEqual(archive.read('configuration/configuration.toml').decode(), self.cfg['toml'])
            self.assertFalse(any(name.startswith('assessments/') for name in archive.namelist()))
        self.assertFalse(checked['approval_granted']); self.assertFalse(checked['operational'])

    def test_archive_is_reproducible_in_the_same_runtime(self):
        record, data = self.basic()
        self.assertEqual(self.w.prepare_dossier(self.report['key']), record)
        self.assertEqual(self.w.dossier_archive(record['key']), data)

    def test_only_selected_historical_assessment_and_its_parents_are_included(self):
        first = self.save(); self.save(1, self.change('open', evidence=[]))
        record = self.w.prepare_dossier(self.report['key'], first['key'])
        data = self.w.dossier_archive(record['key']); validate(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIn('assessments/revision-00001.json', archive.namelist())
            self.assertNotIn('assessments/revision-00002.json', archive.namelist())
        self.save(2, self.change('needs_change'))
        self.assertEqual(data, self.w.dossier_archive(record['key']))

    def test_history_chain_is_exported_in_full_to_the_selected_revision(self):
        first = self.save(); second = self.save(1, self.change('open', evidence=[]))
        record = self.w.prepare_dossier(self.report['key'], second['key'])
        data = self.w.dossier_archive(record['key']); validate(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(json.loads(archive.read('assessments/revision-00001.json')), first)
            self.assertEqual(json.loads(archive.read('assessments/revision-00002.json')), second)

    def test_comparison_and_its_source_evidence_are_portable(self):
        destination = self.revised_report()
        compared = self.w.prepare_inspection_comparison(self.report['key'], destination['key'])
        record = self.w.prepare_dossier(destination['key'], comparison_key=compared['key'])
        data = self.w.dossier_archive(record['key']); validate(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(json.loads(archive.read('comparison/source-inspection.json')), self.report)
            self.assertIn('comparison/source-sections.json', archive.namelist())

    def test_foreign_assessment_or_wrong_comparison_destination_is_rejected(self):
        assessed = self.save(); destination = self.revised_report()
        compared = self.w.prepare_inspection_comparison(self.report['key'], destination['key'])
        with self.assertRaises(ConfigurationError): self.w.prepare_dossier(destination['key'], assessed['key'])
        with self.assertRaises(ConfigurationError): self.w.prepare_dossier(self.report['key'], comparison_key=compared['key'])

    def test_manual_cut_sections_are_preserved(self):
        cut = self.w.revise_cuts(self.key, 0, self.route, 2, 'insert', 'Autor', 'Corte sintético')
        story = self.w.prepare_narrative(cut['action_plan_key']); report = self.w.prepare_inspection(story['key'])
        record = self.w.prepare_dossier(report['key']); data = self.w.dossier_archive(record['key']); validate(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(json.loads(archive.read('current/sections.json')), cut['preparation'])

    def test_configuration_include_text_and_comments_are_preserved_without_executing_paths(self):
        text = set_toml(self.cfg['toml'], '', 'id', 'synthetic-dossier-include')
        text += '\n[adjustments]\nfile="ajustes/exemplo.toml"\nrevision=1\n'
        included = '# Comentário sintético preservado\r\nschema_version=1\r\nid="synthetic-dossier-include"\r\nrevision=1\r\nentries=[]\r\n'
        config = self.w.import_configuration(text, included)
        job = self.w.start(self.map['key'], config['key'], [{'origin_id': 'o', 'destination_id': 'd'}])
        for _ in range(500):
            done = self.w.job(job['key'])
            if done['status'] not in ('queued', 'running'): break
            time.sleep(.01)
        self.assertEqual(done['status'], 'completed')
        plan = self.w.prepare_actions(done['candidate_key']); story = self.w.prepare_narrative(plan['key'])
        inspected = self.w.prepare_inspection(story['key']); record = self.w.prepare_dossier(inspected['key'])
        data = self.w.dossier_archive(record['key']); validate(data)
        self.assertEqual(record['manifest']['configuration_include_reference'], 'ajustes/exemplo.toml')
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.read('configuration/adjustments.toml').decode(), included)
            self.assertEqual(archive.read('configuration/configuration.toml').decode(), text)

    def test_tampered_bytes_and_duplicate_files_are_rejected(self):
        _, data = self.basic()
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'LEIA-ME.txt': b'Tampered'}))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            duplicate = rewrite(data, extra=('LEIA-ME.txt', b'duplicate'))
        with self.assertRaises(ConfigurationError): validate(duplicate)

    def test_missing_required_file_is_rejected_even_if_manifest_is_adjusted(self):
        _, data = self.basic()
        with zipfile.ZipFile(io.BytesIO(data)) as source: files = {name: source.read(name) for name in source.namelist()}
        files.pop('current/sections.json'); manifest = json.loads(files['manifest.json'])
        manifest['files'] = [entry for entry in manifest['files'] if entry['name'] != 'current/sections.json']
        files['manifest.json'] = encoded(manifest); output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as archive:
            for name, raw in files.items(): archive.writestr(name, raw)
        with self.assertRaises(ConfigurationError): validate(output.getvalue())

    def test_unknown_or_traversal_names_and_links_are_rejected_without_extraction(self):
        _, data = self.basic()
        for name in ('../outside.txt', '/absolute.txt', 'C:/outside.txt', 'current\\outside.json', 'run.exe'):
            with self.subTest(name=name), self.assertRaises(ConfigurationError): validate(rewrite(data, extra=(name, b'x')))
        info = zipfile.ZipInfo('assessments/revision-99999.json'); info.external_attr = 0o120777 << 16
        with self.assertRaises(ConfigurationError): validate(rewrite(data, extra=(info, b'outside')))

    def test_corrupt_or_oversized_archives_are_rejected(self):
        _, data = self.basic()
        for raw in (b'not a zip', data[:30]):
            with self.assertRaises(ConfigurationError): validate(raw)
        with patch('novo_empacotador.dossier.MAX_ARCHIVE', 10):
            with self.assertRaises(ConfigurationError): validate(data)
        with patch('novo_empacotador.dossier.MAX_EXPANDED', 10):
            with self.assertRaises(ConfigurationError): validate(data)
        corrupt = bytearray(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive: offset = archive.getinfo('LEIA-ME.txt').header_offset
        name_size, extra_size = struct.unpack_from('<HH', corrupt, offset+26)
        corrupt[offset+30+name_size+extra_size] = 7  # Invalid DEFLATE block type.
        with self.assertRaises(ConfigurationError): validate(bytes(corrupt))

    def test_duplicate_json_fields_and_approval_flags_are_rejected(self):
        _, data = self.basic()
        with zipfile.ZipFile(io.BytesIO(data)) as archive: raw = archive.read('manifest.json')
        duplicated = raw.replace(b'"format":', b'"format":"other","format":', 1)
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'manifest.json': duplicated}))
        manifest = json.loads(raw); manifest['approval_granted'] = True
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'manifest.json': encoded(manifest)}))

    def test_rehashed_report_or_configuration_cannot_replace_source_content(self):
        _, data = self.basic(); record = copy.deepcopy(self.report)
        record['report']['findings'][0]['title'] = 'Altered evidence'; record['sha256'] = digest(record['report'])
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'current/inspection.json': encoded(record)}, refresh=True))
        changed = set_toml(self.cfg['toml'], '', 'change_note', 'Changed meaning')
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'configuration/configuration.toml': changed.encode()}, refresh=True))

    def test_rehashed_assessment_history_is_replayed_not_trusted(self):
        assessment = self.save(); record = self.w.prepare_dossier(self.report['key'], assessment['key'])
        data = self.w.dossier_archive(record['key']); assessment['review']['assessments'][0]['note'] = 'Tampered'
        assessment['sha256'] = digest(assessment['review'])
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'assessments/revision-00001.json': encoded(assessment)}, refresh=True))

    def test_rehashed_comparison_status_is_recomputed(self):
        destination = self.revised_report(); compared = self.w.prepare_inspection_comparison(self.report['key'], destination['key'])
        record = self.w.prepare_dossier(destination['key'], comparison_key=compared['key']); data = self.w.dossier_archive(record['key'])
        compared['comparison']['groups'][0]['status'] = 'resolved'; compared['key'] = digest(compared['comparison']); compared['sha256'] = compared['key']
        with self.assertRaises(ConfigurationError): validate(rewrite(data, {'comparison/comparison.json': encoded(compared)}, refresh=True,
            manifest_update=lambda manifest: manifest['sources'].update(comparison_key=compared['key'])))

    def test_http_prepare_download_and_check_do_not_extract_or_modify_sources(self):
        server = make_server(self.w); thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        def post(path, value):
            request = urllib.request.Request(url+path, data=json.dumps(value).encode(), headers={'Content-Type': 'application/json', 'X-SigaBem-Local': '1'})
            with urllib.request.urlopen(request) as response: return json.load(response)
        try:
            record = post('/api/prepare-dossier', {'inspection_key': self.report['key']})
            with urllib.request.urlopen(url+'/api/dossiers/'+record['key']+'/archive') as response:
                self.assertEqual(response.headers['Content-Type'], 'application/zip'); data = response.read()
            checked = post('/api/check-dossier', {'base64': base64.b64encode(data).decode()})
            self.assertTrue(checked['valid']); self.assertEqual(checked['dossier_key'], record['key'])
            self.assertEqual(self.w.inspection(self.report['key']), self.report)
        finally: server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
