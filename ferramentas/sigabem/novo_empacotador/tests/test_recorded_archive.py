"""Candidate archive bytes, real importer and preserved approval boundaries."""
import copy
import hashlib
import json
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import test_voice_metadata as voice_fixture
import test_map_assets as asset_fixture
from novo_empacotador import recorded_archive, speech_binding, voice_metadata
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.archive_import import validate_archive


class RecordedArchiveTests(unittest.TestCase):
    setUp = voice_fixture.VoiceMetadataTests.setUp
    runtime = voice_fixture.VoiceMetadataTests.runtime
    jobs = voice_fixture.VoiceMetadataTests.jobs
    encoder = voice_fixture.VoiceMetadataTests.encoder

    def sources(self):
        preparation, candidate = voice_fixture.VoiceMetadataTests.sources(self)
        body = preparation['preparation']; body['manifest_draft']['publication_status'] = 'draft'
        body['asset_requirements'] = dict(cover_reference_present=False, required=[], issues=[])
        preparation['sha256'] = digest(body)
        return preparation, candidate

    def material(self, preparation=None, candidate=None):
        if preparation is None: preparation, candidate = self.sources()
        self.encoding_calls = 0
        bound = speech_binding.produce(preparation, candidate, self.jobs(), self.encoder())
        voiced = voice_metadata.complete(bound, candidate, self.jobs().library, self.model, self.expected)
        return preparation, candidate, voiced

    def output(self):
        preparation, candidate, voiced = self.material(); path = self.root / 'candidate.zip'
        receipt = recorded_archive.assemble(preparation, voiced, path)
        return preparation, voiced, path, receipt

    def rehash(self, voiced):
        voiced['manifest_sha256'] = digest(voiced['manifest_draft'])
        voiced['key'] = digest({k:v for k,v in voiced.items() if k != 'key'})

    def test_complete_candidate_contains_exact_audio_license_and_manifest(self):
        preparation, voiced, path, receipt = self.output()
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(len(archive.namelist()), 4)
            manifest = json.loads(archive.read('manifest.json'))
            self.assertEqual(manifest, voiced['manifest_draft'])
            self.assertEqual(archive.read('VOZ-LICENCA.txt'), voiced['text_assets'][0]['text'].encode())
            for item in voiced['files']:
                self.assertEqual(archive.read(item['path']), Path(item['local_path']).read_bytes())
                self.assertEqual(archive.getinfo(item['path']).compress_type, zipfile.ZIP_STORED)
        self.assertEqual(receipt['audio_verified_count'], 2)
        self.assertEqual(receipt['archive_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(receipt['preparation_blockers'], preparation['preparation']['blockers'])
        self.assertTrue(receipt['archive_built']); self.assertFalse(receipt['approval_granted']); self.assertFalse(receipt['operational_export_available'])
        self.assertTrue(validate_archive(path.read_bytes())['accepted'])

    def test_repeated_assembly_is_deterministic_and_sources_remain_unchanged(self):
        preparation, candidate, voiced = self.material(); before = copy.deepcopy((preparation, voiced))
        first = recorded_archive.assemble(preparation, voiced, self.root / 'one.zip')
        second = recorded_archive.assemble(preparation, voiced, self.root / 'two.zip')
        self.assertEqual(first, second); self.assertEqual((self.root / 'one.zip').read_bytes(), (self.root / 'two.zip').read_bytes())
        self.assertEqual((preparation, voiced), before)

    def test_modified_mp3_leaves_no_destination_or_staging_file(self):
        preparation, candidate, voiced = self.material(); source = Path(voiced['files'][0]['local_path'])
        data = bytearray(source.read_bytes()); data[-1] ^= 1; source.write_bytes(data)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')
        self.assertFalse((self.root / 'bad.zip').exists()); self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_changed_license_is_rejected(self):
        preparation, candidate, voiced = self.material(); voiced['text_assets'][0]['text'] += 'Changed'; self.rehash(voiced)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')

    def test_rehashed_non_audio_content_change_is_rejected(self):
        preparation, candidate, voiced = self.material(); voiced['manifest_draft']['instructions'][0]['text'] = 'Changed'; self.rehash(voiced)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')

    def test_dropped_preparation_blockers_are_rejected(self):
        preparation, candidate, voiced = self.material(); voiced['preparation_blockers'] = []; self.rehash(voiced)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')

    def test_eligible_or_non_draft_routes_cannot_enter_candidate_writer(self):
        for change in ({'eligible':True}, {'status':'approved'}, {'interface_test':True}):
            preparation, candidate = self.sources(); preparation['preparation']['manifest_draft']['routes'][0].update(change)
            preparation['sha256'] = digest(preparation['preparation']); preparation, candidate, voiced = self.material(preparation, candidate)
            with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')

    def test_unsafe_audio_path_is_rejected(self):
        preparation, candidate, voiced = self.material(); voiced['files'][0]['path'] = '../escape.mp3'; voiced['manifest_draft']['audio'][0]['path'] = '../escape.mp3'; self.rehash(voiced)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')

    def test_existing_destination_is_never_overwritten(self):
        preparation, candidate, voiced = self.material(); destination = self.root / 'exists.zip'; destination.write_bytes(b'preserve')
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, destination)
        self.assertEqual(destination.read_bytes(), b'preserve')

    def test_real_import_rejection_prevents_publication(self):
        preparation, candidate, voiced = self.material()
        with patch('novo_empacotador.recorded_archive.validate_archive', return_value={'accepted':False}):
            with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')
        self.assertFalse((self.root / 'bad.zip').exists()); self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_wrong_consumer_audio_count_prevents_publication(self):
        preparation, candidate, voiced = self.material(); actual = recorded_archive.validate_archive
        def changed(data):
            result = actual(data); result['audio_verified_count'] = 0; return result
        with patch('novo_empacotador.recorded_archive.validate_archive', side_effect=changed):
            with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')
        self.assertFalse((self.root / 'bad.zip').exists())

    def test_manifest_size_limit_cleans_up_temporary_archive(self):
        preparation, candidate, voiced = self.material()
        with patch('novo_empacotador.recorded_archive.MAX_MANIFEST', 1):
            with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'bad.zip')
        self.assertFalse((self.root / 'bad.zip').exists()); self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_frozen_cover_is_required_and_preserved(self):
        preparation, candidate = self.sources(); body = preparation['preparation']; cover = asset_fixture.COVER
        descriptor = dict(path='assets/map-photo.jpg', mime_type='image/jpeg', bytes=len(cover), sha256=hashlib.sha256(cover).hexdigest(), width=1600, height=900, alt='Capa sintética de teste.')
        body.update(adaptation_key='a'*64, adaptation_sha256='b'*64)
        body['manifest_draft']['map_media'] = dict(schema_version=1, photo=descriptor)
        assets = dict(adaptation_key=body['adaptation_key'], adaptation_sha256=body['adaptation_sha256'], map_media=copy.deepcopy(body['manifest_draft']['map_media']))
        record = dict(key=digest(assets), sha256=digest(assets), assets=assets)
        body.update(asset_set_key=record['key'], asset_set_sha256=record['sha256'])
        body['asset_requirements'].update(cover_reference_present=True, bytes_verified=True, required=[{'photo_id':'synthetic'}])
        preparation['sha256'] = digest(body); preparation, candidate, voiced = self.material(preparation, candidate)
        with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, self.root / 'missing.zip', asset_record=record)
        receipt = recorded_archive.assemble(preparation, voiced, self.root / 'covered.zip', asset_record=record, photo_data=cover)
        with zipfile.ZipFile(self.root / 'covered.zip') as archive:
            self.assertEqual(archive.read('assets/map-photo.jpg'), cover)
            self.assertEqual(archive.getinfo('assets/map-photo.jpg').compress_type, zipfile.ZIP_STORED)
        self.assertTrue(receipt['consumer_import_accepted'])

    def test_only_known_audit_payloads_are_projected(self):
        preparation, candidate = self.sources(); preparation['preparation']['manifest_draft']['pois'][0]['source_metadata'] = {'synthetic_audit':['duplicate']*100}
        preparation['sha256'] = digest(preparation['preparation']); preparation, candidate, voiced = self.material(preparation, candidate)
        receipt = recorded_archive.assemble(preparation, voiced, self.root / 'projected.zip')
        self.assertEqual(len(receipt['removed_audit']), 1)
        with zipfile.ZipFile(self.root / 'projected.zip') as archive:
            manifest = json.loads(archive.read('manifest.json'))
        self.assertNotIn('source_metadata', manifest['pois'][0]); self.assertIn('source_info', manifest)
        self.assertIn('source_metadata', preparation['preparation']['manifest_draft']['pois'][0])

    def test_destination_created_during_import_is_preserved(self):
        preparation, candidate, voiced = self.material(); actual = recorded_archive.validate_archive; destination = self.root / 'race.zip'
        def created(data):
            result = actual(data); destination.write_bytes(b'another writer'); return result
        with patch('novo_empacotador.recorded_archive.validate_archive', side_effect=created):
            with self.assertRaises(ConfigurationError): recorded_archive.assemble(preparation, voiced, destination)
        self.assertEqual(destination.read_bytes(), b'another writer')
        self.assertEqual(list(self.root.glob('*.tmp')), [])

if __name__ == '__main__': unittest.main()
