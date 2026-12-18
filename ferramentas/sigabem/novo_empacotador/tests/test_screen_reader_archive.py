"""Text-only export keeps source/gates, rejects tampering, and verifies ZIP."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import test_manifest_validation as fixture
from novo_empacotador import screen_reader_archive as export
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.server import make_server
from novo_empacotador.archive_import import validate_archive


def source():
    manifest = fixture.manifest()
    manifest.update(schema_version=2, publication_status='draft', voice_info={'id': 'old'}, audio=[{'path': 'audio/old.mp3'}])
    manifest['compatibility'] = {'app_id': 'sigabem', 'min_app_version': '0.22.0', 'required_features': ['voice-info-v1', 'recorded-audio-v1']}
    manifest['instructions'][0]['audio_ids'] = ['old']
    manifest['routes'][0]['overview_audio_id'] = 'old'
    manifest['audio_playlists'] = {'entries': []}
    record = fixture.preparation(manifest)
    record['preparation'].update(blockers=[{'code': 'field_review_pending'}], asset_requirements={'cover_reference_present': False, 'issues': [], 'required': []})
    record['sha256'] = digest(record['preparation'])
    return record


def accept(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {'accepted': True, 'manifest': json.loads(archive.read('manifest.json')), 'audio_verified_count': 0, 'errors': []}


class ScreenReaderArchiveTests(unittest.TestCase):
    def test_explicit_minimum_requires_fixed_consumer_without_mutating_source(self):
        record=source();before=copy.deepcopy(record)
        with patch.object(export,'validate_archive',side_effect=accept):
            receipt,data=export.build(record,minimum_app_version='0.24.0')
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(json.loads(archive.read('manifest.json'))['compatibility']['min_app_version'],'0.24.0')
        self.assertEqual(receipt['export_options'],{'minimum_app_version':'0.24.0'})
        self.assertEqual(record,before)
        for value in ('0.22.0','0.24','00.24.0',True):
            with self.assertRaises(ConfigurationError):export.project_text(record,minimum_app_version=value)
    def test_real_consumer_imports_and_rehearses_without_recordings(self):
        record = source()
        # Provenance alone cannot supply an operational locality selection.
        record['preparation']['manifest_draft']['routes'][0]['source_request'] = {'origin_locality_id': 'unprojected-native-locality'}
        record['sha256'] = digest(record['preparation'])
        receipt, data = export.build(record)
        result = validate_archive(data, navigation=True)
        self.assertTrue(result['accepted']); self.assertEqual(result['audio_verified_count'], 0)
        self.assertTrue(result['navigation']['passed'])
        self.assertFalse(receipt['approval_granted'])

    def test_deterministic_text_archive_preserves_sources_and_blockers(self):
        record = source(); before = copy.deepcopy(record)
        with patch.object(export, 'validate_archive', side_effect=accept) as importer:
            receipt, data = export.build(record)
            self.assertEqual((receipt, data), export.build(record))
            self.assertEqual(importer.call_count, 2)
        self.assertEqual(record, before)
        self.assertEqual(receipt['preparation_blockers'], before['preparation']['blockers'])
        self.assertFalse(receipt['approval_granted']); self.assertFalse(receipt['operational_export_available'])
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ['INSTRUCOES.html', 'LEIA-ME.txt', 'TEXTOS-EM-REVISAO.txt', 'manifest.json'])
            html = archive.read('INSTRUCOES.html').decode()
            self.assertIn('<html lang="pt-BR">', html)
            self.assertIn('<nav aria-label="Trajetos">', html)
            self.assertIn('Escolha um trajeto pela origem', html)
            self.assertIn('<h3>Partindo de ', html)
            self.assertIn('Fictício — Opção 1', html)
            self.assertIn('<ol>', html); self.assertNotIn('<script', html)
            manifest = json.loads(archive.read('manifest.json'))
            self.assertIn('Não está aprovado', archive.read('LEIA-ME.txt').decode())
        self.assertEqual(manifest['audio'], [])
        self.assertEqual(manifest['audio_mode'], 'screen_reader')
        self.assertNotIn('voice_info', manifest); self.assertNotIn('audio_playlists', manifest)
        self.assertNotIn('audio_ids', manifest['instructions'][0]); self.assertNotIn('overview_audio_id', manifest['routes'][0])
        self.assertEqual(manifest['compatibility']['required_features'], [export.FEATURE])
        self.assertEqual(manifest['package_id'], before['preparation']['identity']['package_id'] + '-leitor-tela')
        self.assertEqual(manifest['publication_status'], 'interface_test')
        self.assertTrue(manifest['routes'][0]['interface_test']); self.assertFalse(manifest['routes'][0]['eligible'])
        self.assertEqual(manifest['sections'][0]['text'], manifest['instructions'][0]['text'])

    def test_missing_text_is_explicitly_non_operational_and_recorded(self):
        record = source(); record['preparation']['manifest_draft']['instructions'][0]['text'] = 'Siga XX metros.'
        record['sha256'] = digest(record['preparation'])
        with patch.object(export, 'validate_archive', side_effect=accept):
            receipt, data = export.build(record)
        self.assertEqual(receipt['content_gaps'][0]['original_text'], 'Siga XX metros.')
        self.assertEqual(accept(data)['manifest']['instructions'][0]['text'], export.UNAVAILABLE)

    def test_tampered_source_and_eligible_route_rejected_before_import(self):
        record = source(); record['preparation']['manifest_draft']['instructions'][0]['text'] = 'Changed'
        with self.assertRaises(ConfigurationError): export.build(record)
        record['preparation']['manifest_draft']['routes'][0]['eligible'] = True
        record['sha256'] = digest(record['preparation'])
        with self.assertRaises(ConfigurationError): export.build(record)

    def test_importer_rejection_and_hidden_audio_rejected(self):
        for result in ({'accepted': False, 'errors': ['incompatível']}, {'accepted': True, 'manifest': {}, 'audio_verified_count': 1}):
            with patch.object(export, 'validate_archive', return_value=result):
                with self.assertRaises(ConfigurationError): export.build(source())

    def test_existing_zip_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'map.zip'
            export.write_new(path, b'verified')
            with self.assertRaises(ConfigurationError): export.write_new(path, b'new')
            self.assertEqual(path.read_bytes(), b'verified')
            self.assertEqual(list(Path(folder).glob('*.tmp')), [])

    def test_text_manifest_and_expanded_archive_budgets_fail_closed(self):
        with patch.object(export, 'validate_archive') as importer:
            with patch.object(export, 'MAX_TEXT_MANIFEST', 1):
                with self.assertRaisesRegex(ConfigurationError, 'Manifesto textual'):
                    export.build(source())
            with patch.object(export, 'MAX_EXPANDED', 1):
                with self.assertRaisesRegex(ConfigurationError, 'expandido'):
                    export.build(source())
            importer.assert_not_called()

    def test_local_download_and_receipt_use_exact_preparation(self):
        server = make_server(object()); worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
        try:
            with patch.object(export, 'build_from_workspace', return_value=({'archive_bytes': 8}, b'verified')) as build:
                base = f'http://127.0.0.1:{server.server_port}/api/screen-reader-packages/' + 'a'*64
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(base + '/archive') as response:
                    self.assertEqual(response.headers['Content-Type'], 'application/zip')
                    self.assertEqual(response.read(), b'verified')
                with opener.open(base + '/report') as response:
                    self.assertEqual(json.load(response), {'archive_bytes': 8})
                self.assertEqual(build.call_count, 2)
                self.assertEqual(build.call_args.args[1], 'a'*64)
        finally:
            server.shutdown(); worker.join(); server.server_close()


if __name__ == '__main__':
    unittest.main()
