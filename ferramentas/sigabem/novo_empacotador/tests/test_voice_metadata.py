"""Voice inventory, license byte preservation and original-record linkage."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import test_speech_binding as binding_fixture
from novo_empacotador import speech_binding, voice_metadata
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.model_inventory import inventory_files
from novo_empacotador.manifest_validation import validate_manifest


class VoiceMetadataTests(unittest.TestCase):
    runtime = binding_fixture.SpeechBindingTests.runtime
    jobs = binding_fixture.SpeechBindingTests.jobs
    encoder = binding_fixture.SpeechBindingTests.encoder

    def setUp(self):
        binding_fixture.SpeechBindingTests.setUp(self)
        source = Path(__file__).resolve().parents[2] / 'campus_app/models/audition/supertonic-2/LICENSE'
        (self.model / 'LICENSE').write_bytes(source.read_bytes())
        self.expected = inventory_files(self.model, list(self.expected))

    def sources(self):
        preparation, candidate = binding_fixture.sources(self.audio)
        del preparation['preparation']['manifest_draft']['voice_info']
        preparation['sha256'] = digest(preparation['preparation'])
        return preparation, candidate

    def material(self):
        preparation, candidate = self.sources(); self.encoding_calls = 0
        bound = speech_binding.produce(preparation, candidate, self.jobs(), self.encoder())
        return preparation, candidate, bound

    def complete(self, bound, candidate):
        return voice_metadata.complete(bound, candidate, self.jobs().library, self.model, self.expected)

    def rehash(self, bound):
        bound['manifest_sha256'] = digest(bound['manifest_draft'])
        bound['key'] = digest({k:v for k,v in bound.items() if k != 'key'})

    def test_describe_hashes_exact_file_groups_and_preserves_license(self):
        result = voice_metadata.describe(self.audio, self.model, self.expected)
        info = result['voice_info']; asset = result['license_asset']
        self.assertEqual(info['model_sha256'], digest({k:v for k,v in self.expected.items() if k.endswith('.onnx')}))
        self.assertEqual(info['config_sha256'], digest({k:v for k,v in self.expected.items() if k.endswith('.json')}))
        self.assertEqual(info['model_inventory'], self.expected)
        self.assertTrue(asset['text'].endswith((self.model / 'LICENSE').read_bytes().decode('utf-8')))
        self.assertEqual(asset['sha256'], hashlib.sha256(asset['text'].encode()).hexdigest())
        self.assertEqual(asset['bytes'], len(asset['text'].encode()))
        self.assertEqual(info['name'], 'Ana'); self.assertEqual(info['provider_voice_id'], 'F3')
        self.assertFalse(result['approval_granted'])

    def test_complete_adds_real_metadata_without_mutating_sources_or_reapproving(self):
        preparation, candidate, bound = self.material(); before = copy.deepcopy((preparation, candidate, bound)); calls = len(self.calls)
        result = self.complete(bound, candidate)
        self.assertEqual((preparation, candidate, bound), before); self.assertEqual(len(self.calls), calls)
        self.assertEqual(result['manifest_draft']['voice_info']['model_inventory'], self.expected)
        self.assertEqual(len(result['recording_sources']), 2); self.assertEqual(result['text_assets'][0]['path'], 'VOZ-LICENCA.txt')
        self.assertEqual(result['preparation_blockers'], bound['preparation_blockers'])
        self.assertTrue(result['voice_metadata_completed']); self.assertFalse(result['approval_granted']); self.assertFalse(result['archive_built'])
        original = copy.deepcopy(bound['manifest_draft']); actual = copy.deepcopy(result['manifest_draft'])
        del actual['voice_info']; actual['compatibility']['required_features'].remove('voice-info-v1')
        self.assertEqual(actual, original)
        self.assertTrue(validate_manifest(result['manifest_draft'])['valid'])

    def test_changed_model_file_is_rejected(self):
        (self.model / 'config.json').write_bytes(b'different')
        with self.assertRaises(ConfigurationError): voice_metadata.describe(self.audio, self.model, self.expected)

    def test_foreign_license_is_rejected_even_with_a_matching_requested_inventory(self):
        (self.model / 'LICENSE').write_text('A different license', encoding='utf-8')
        expected = inventory_files(self.model, list(self.expected))
        with self.assertRaises(ConfigurationError): voice_metadata.describe(self.audio, self.model, expected)

    def test_missing_or_extra_model_inventory_is_rejected(self):
        for expected in ({}, {**self.expected, 'foreign.json':'a'*64}):
            with self.assertRaises(ConfigurationError): voice_metadata.describe(self.audio, self.model, expected)

    def test_different_candidate_is_rejected_before_metadata(self):
        preparation, candidate, bound = self.material()
        candidate['report']['extra'] = True
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_missing_original_provenance_requires_explicit_rebuild(self):
        preparation, candidate, bound = self.material()
        del bound['manifest_draft']['audio'][0]['original_record']; self.rehash(bound)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_wrong_voice_parameters_cannot_be_relabelled_as_current_voice(self):
        preparation, candidate, bound = self.material()
        config = candidate['package']['configuration']; config['effective']['configuration']['audio']['speed'] = 1.2
        config['sha256'] = digest(config['effective'])
        bound['candidate_sha256'] = digest(candidate); bound['configuration_sha256'] = config['sha256']
        bound['manifest_draft']['source_info'].update(candidate_sha256=digest(candidate), configuration_sha256=config['sha256']); self.rehash(bound)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_changed_original_wav_is_rejected(self):
        preparation, candidate, bound = self.material()
        sha = bound['manifest_draft']['audio'][0]['source_sha256']; path = self.root / 'library/blobs' / (sha + '.wav')
        data = bytearray(path.read_bytes()); data[-1] ^= 1; path.write_bytes(data)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_changed_distribution_mp3_is_rejected(self):
        preparation, candidate, bound = self.material()
        path = Path(bound['files'][0]['local_path']); data = bytearray(path.read_bytes()); data[-1] ^= 1; path.write_bytes(data)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_existing_voice_metadata_cannot_be_silently_replaced(self):
        preparation, candidate, bound = self.material()
        bound['manifest_draft']['voice_info'] = {'name':'Other'}; self.rehash(bound)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

    def test_rehashed_physical_text_change_is_rejected_against_original(self):
        preparation, candidate, bound = self.material()
        clip = bound['manifest_draft']['audio'][0]; clip['text'] = 'Foreign text.'; clip['text_hash'] = hashlib.sha256(clip['text'].encode()).hexdigest(); self.rehash(bound)
        with self.assertRaises(ConfigurationError): self.complete(bound, candidate)

if __name__ == '__main__': unittest.main()
