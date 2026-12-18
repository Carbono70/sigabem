"""Pinned preparation audio references preserve exact text and phase activation."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import test_speech_composition as composition_fixture
import test_manifest_validation as consumer_fixture
from novo_empacotador import speech_binding as binding
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.speech_composition import produce as compose_audio
from novo_empacotador.manifest_validation import validate_manifest


def sources(audio):
    effective = {'configuration': {'id': 'synthetic', 'audio': copy.deepcopy(audio)}}
    candidate = {'package': {'format': 'sigabem.route-choice/1', 'schema_version': 1,
        'target': 'homologation', 'stage': 'candidate', 'pairs': [],
        'configuration': {'sha256': digest(effective), 'effective': effective},
        'map': {'sha256': 'a' * 64}, 'report_sha256': digest({})},
        'report': {}, 'preparation_plan': []}
    manifest = consumer_fixture.manifest()
    first = 'Vire à esquerda. Siga 20 metros.'
    second = 'Siga 20 metros. Vire à esquerda. Vire à esquerda.'
    manifest['instructions'][0]['text'] = first
    manifest['sections'][0]['text'] = first
    manifest['routes'][0].update(overview=first, farewell_text=first)
    entries = []
    for identifier, purpose, text in [('departure', 'departure_preparation', first), ('arrival', 'arrival_guidance', second)]:
        entries.append(dict(id=identifier, revision=1, target_type='route', target_id='r',
            purpose=purpose, support_profile='visual', language='pt-BR', text=text,
            text_hash=hashlib.sha256(text.encode()).hexdigest(), orientation_basis='Synthetic test',
            review_status='draft', fact_check_status='unverified', conditions=[], evidence_refs=[], source_refs=[], review_notes=[]))
    manifest['navigation_texts'] = dict(contract_version='navigation-texts-v1', schema_version=1, entries=entries, bindings=[])
    manifest['navigation_phase_timing'] = dict(contract_version='navigation-phase-timing-v1', schema_version=1, arrival_guidance='after_final_confirmation')
    manifest['compatibility'] = dict(app_id='sigabem', min_app_version='0.21.0', required_features=['navigation-texts-v1', 'navigation-phase-timing-v1'])
    manifest['source_info'] = dict(candidate_sha256=digest(candidate), configuration_sha256=digest(effective))
    manifest['voice_info'] = dict(id='synthetic', name='Fixture', locale='pt-BR', engine='synthetic', model_revision='fixture', model_sha256='a'*64, config_sha256='b'*64, license='test', attribution='fixture', source_url='https://example.invalid/fixture', use_restriction='tests only')
    preparation = consumer_fixture.preparation(manifest)
    preparation['preparation']['blockers'] = [{'code': 'field_review_pending'}]
    preparation['sha256'] = digest(preparation['preparation'])
    return preparation, candidate


class SpeechBindingTests(unittest.TestCase):
    setUp = composition_fixture.CompositionTests.setUp
    runtime = composition_fixture.CompositionTests.runtime
    jobs = composition_fixture.CompositionTests.jobs
    encoder = composition_fixture.CompositionTests.encoder

    def material(self):
        preparation, candidate = sources(self.audio)
        planned = binding.plan(preparation, candidate)
        self.encoding_calls = 0
        production = compose_audio(planned['catalog'], self.audio, self.jobs(), self.encoder())
        return preparation, candidate, planned, production

    def rehash(self, production):
        c = production['composition']; c['key'] = digest({k:v for k,v in c.items() if k != 'key'})

    def test_inventory_pins_sources_and_distinguishes_reading_targets(self):
        preparation, candidate = sources(self.audio); result = binding.plan(preparation, candidate)
        self.assertTrue(result['complete']); self.assertEqual(len(result['catalog']), 6)
        self.assertEqual(len({r['id'] for r in result['catalog']}), 6)
        self.assertEqual(result['preparation_sha256'], preparation['sha256'])
        self.assertEqual(result['configuration_audio_sha256'], digest(self.audio))
        arrival = next(t for t in result['targets'] if t['id'] == 'arrival')
        self.assertEqual(arrival['phase'], 'arrival_guidance'); self.assertEqual(arrival['route_ids'], ['r'])

    def test_full_flow_preserves_sources_timing_gates_and_order(self):
        preparation, candidate, planned, production = self.material()
        before = copy.deepcopy((preparation, candidate))
        result = binding.bind(preparation, candidate, planned, production); manifest = result['manifest_draft']
        self.assertEqual((preparation, candidate), before)
        self.assertEqual(len(manifest['audio']), 2); self.assertEqual(len(manifest['audio_playlists']['entries']), 6)
        self.assertEqual(manifest['navigation_texts']['bindings'], [])
        self.assertEqual(manifest['navigation_phase_timing'], before[0]['preparation']['manifest_draft']['navigation_phase_timing'])
        self.assertEqual(manifest['routes'][0]['instruction_ids'], ['i'])
        self.assertTrue(manifest['instructions'][0]['confirmable'])
        self.assertEqual(result['preparation_blockers'], [{'code': 'field_review_pending'}])
        for flag in ('operational', 'approval_granted', 'phase_bindings_activated', 'archive_built'):
            self.assertFalse(result[flag])
        self.assertTrue(validate_manifest(manifest)['valid'])

    def test_wrapper_uses_only_candidate_audio_settings(self):
        preparation, candidate = sources(self.audio); self.encoding_calls = 0
        result = binding.produce(preparation, candidate, self.jobs(), self.encoder())
        self.assertEqual(result['target_count'], 6); self.assertEqual(self.encoding_calls, 1)
        # Fake engine emits identical PCM; textual identities still remain distinct.
        self.assertEqual(len(result['manifest_draft']['audio']), 2)

    def test_pending_text_is_reported_and_never_sent_to_synthesis(self):
        preparation, candidate = sources(self.audio)
        preparation['preparation']['manifest_draft']['instructions'][0]['text'] = None
        preparation['sha256'] = digest(preparation['preparation'])
        result = binding.plan(preparation, candidate)
        self.assertFalse(result['complete']); self.assertEqual(result['gaps'][0]['id'], 'i')
        jobs = Mock()
        with self.assertRaises(ConfigurationError): binding.produce(preparation, candidate, jobs, Mock())
        jobs.run.assert_not_called()

    def test_stale_preparation_and_foreign_configuration_are_rejected(self):
        preparation, candidate = sources(self.audio)
        changed = copy.deepcopy(preparation); changed['preparation']['manifest_draft']['instructions'][0]['text'] = 'Different.'
        with self.assertRaises(ConfigurationError): binding.plan(changed, candidate)
        candidate['package']['configuration']['effective']['configuration']['audio']['speed'] = 1.2
        with self.assertRaises(ConfigurationError): binding.plan(preparation, candidate)

    def test_rehashed_text_change_invalidates_existing_plan(self):
        preparation, candidate, planned, production = self.material()
        preparation['preparation']['manifest_draft']['instructions'][0]['text'] = 'Different.'
        preparation['sha256'] = digest(preparation['preparation'])
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, production)

    def test_foreign_production_configuration_or_clip_plan_is_rejected(self):
        preparation, candidate, planned, production = self.material()
        changed = copy.deepcopy(production); changed['configuration_audio_sha256'] = '0'*64
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, changed)
        production['plan']['entries'][0]['text'] = 'Different.'
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, production)

    def test_rehashed_playlist_change_or_missing_target_is_rejected(self):
        preparation, candidate, planned, production = self.material()
        changed = copy.deepcopy(production); changed['composition']['audio_playlists']['entries'][0]['text'] = 'Different.'; self.rehash(changed)
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, changed)
        production['composition']['audio_playlists']['entries'].pop(); self.rehash(production)
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, production)

    def test_modified_mp3_is_rejected_before_binding(self):
        preparation, candidate, planned, production = self.material()
        path = Path(production['composition']['files'][0]['local_path']); data = bytearray(path.read_bytes()); data[-1] ^= 1; path.write_bytes(data)
        with self.assertRaises(ConfigurationError): binding.bind(preparation, candidate, planned, production)

    def test_unknown_phase_and_existing_audio_reference_are_rejected(self):
        preparation, candidate = sources(self.audio)
        preparation['preparation']['manifest_draft']['navigation_texts']['entries'][0]['purpose'] = 'unknown'
        preparation['sha256'] = digest(preparation['preparation'])
        with self.assertRaises(ConfigurationError): binding.plan(preparation, candidate)
        preparation, candidate = sources(self.audio)
        preparation['preparation']['manifest_draft']['instructions'][0]['audio_id'] = 'existing'
        preparation['sha256'] = digest(preparation['preparation'])
        with self.assertRaises(ConfigurationError): binding.plan(preparation, candidate)

    def test_existing_approved_phase_association_is_preserved_without_new_approval(self):
        preparation, candidate = sources(self.audio); m = preparation['preparation']['manifest_draft']
        row = m['navigation_texts']['entries'][1]
        row.update(review_status='approved', fact_check_status='confirmed', reviewed_by='Synthetic reviewer', reviewed_at='2026-11-23T00:00:00Z')
        m['navigation_texts']['bindings'] = [{'route_id':'r', 'purpose':'arrival_guidance', 'text_id':'arrival'}]
        preparation['sha256'] = digest(preparation['preparation']); self.encoding_calls = 0
        result = binding.produce(preparation, candidate, self.jobs(), self.encoder())
        self.assertEqual(result['manifest_draft']['navigation_texts']['bindings'], m['navigation_texts']['bindings'])
        self.assertFalse(result['approval_granted']); self.assertTrue(validate_manifest(result['manifest_draft'])['valid'])


class WorkspaceBindingTests(unittest.TestCase):
    prepared = consumer_fixture.ManifestValidationWorkspaceTests.prepared
    tearDown = consumer_fixture.ManifestValidationWorkspaceTests.tearDown

    def setUp(self):
        import test_cuts
        original = test_cuts.fixture_toml
        with patch('test_cuts.fixture_toml', side_effect=lambda doc: original(doc) + '\n[audio]\nconcatenate_sentences = true\nnumbers_to_words = false\n'):
            consumer_fixture.ManifestValidationWorkspaceTests.setUp(self)

    # Use real workspace preparation construction, not hand-written source hashes.
    def test_binding_plan_accepts_workspace_sources_without_completing_missing_text(self):
        preparation = self.prepared(); candidate = self.w.candidate(self.key)
        result = binding.plan(preparation, candidate)
        self.assertFalse(result['complete']); self.assertTrue(result['gaps'])
        self.assertEqual(result['candidate_sha256'], digest(candidate))
        self.assertFalse(result['approval_granted'])

if __name__ == '__main__': unittest.main()
