"""Original-recording identity invalidation; no synthesizer or legacy import."""
import copy
import json
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.recording_identity import recording_identity, compatible


class RecordingIdentityTests(unittest.TestCase):
    def setUp(self):
        self.audio = dict(engine='synthetic-engine', voice='synthetic-voice',
            provider_voice_id='synthetic-provider', model_revision='synthetic-model-v1',
            speed=1.15, steps=10, seed=42, dictionary=[], numbers_to_words=True,
            audio_profile='A3', concatenate_sentences=True, regeneration='changed_only')
        self.options = dict(model_inventory={'model.bin': 'a' * 64},
            normalizer_revision='synthetic-normalizer/1', renderer_fingerprint='b' * 64,
            pcm_format=dict(container='wav', sample_rate_hz=24000, channels=1, sample_format='pcm_s16le'))

    def build(self, text='Siga 20 metros.', spoken='Siga vinte metros.'):
        return recording_identity(text, spoken, self.audio, **self.options)

    def test_every_synthesis_choice_invalidates_reuse(self):
        baseline = self.build()
        changes = dict(engine='other-engine', voice='other-voice', provider_voice_id='other-id',
            model_revision='other-revision', speed=1.2, steps=11, seed=43,
            dictionary=[dict(written='Y', spoken='ípsulon', approved=True)], numbers_to_words=False)
        for field, value in changes.items():
            with self.subTest(field=field):
                original = self.audio[field]
                self.audio[field] = value
                self.assertFalse(compatible(baseline, self.build()))
                self.audio[field] = original

    def test_changed_model_bytes_runtime_normalizer_and_pcm_invalidate(self):
        baseline = self.build()
        changes = dict(model_inventory={'model.bin': 'c' * 64},
            normalizer_revision='synthetic-normalizer/2', renderer_fingerprint='d' * 64,
            pcm_format=dict(container='wav', sample_rate_hz=48000, channels=1, sample_format='pcm_s16le'))
        for field, value in changes.items():
            with self.subTest(field=field):
                original = self.options[field]
                self.options[field] = value
                self.assertFalse(compatible(baseline, self.build()))
                self.options[field] = original

    def test_both_displayed_and_spoken_text_are_exact(self):
        baseline = self.build()
        for args in [('Siga 21 metros.', 'Siga vinte metros.'),
                     ('Siga 20 metros.', 'Siga vinte e um metros.'),
                     ('Siga 20 metros. ', 'Siga vinte metros.')]:
            self.assertFalse(compatible(baseline, self.build(*args)))
        self.assertEqual(baseline['specification']['text'], 'Siga 20 metros.')
        self.assertEqual(baseline['specification']['synthesis_text'], 'Siga vinte metros.')

    def test_distribution_and_route_choices_do_not_invalidate_original_recording(self):
        baseline = self.build()
        self.audio.update(audio_profile='high-96', concatenate_sentences=False,
                          section_reuse_level=70, regeneration='always')
        self.assertTrue(compatible(baseline, self.build()))

    def test_corruption_or_unknown_fields_cannot_be_matched(self):
        baseline = self.build()
        for field, value in [('key', '0' * 64), ('specification', {})]:
            damaged = copy.deepcopy(baseline)
            damaged[field] = value
            with self.assertRaises(ConfigurationError):
                compatible(damaged, baseline)
        damaged = copy.deepcopy(baseline)
        damaged['specification']['synthesis']['voice'] = 'changed'
        with self.assertRaises(ConfigurationError):
            compatible(damaged, baseline)
        self.audio['future_engine_option'] = True
        with self.assertRaises(ConfigurationError):
            self.build()

    def test_missing_or_invalid_effective_inputs_rejected(self):
        for key, value in [('speed', True), ('speed', float('nan')), ('steps', True),
                           ('seed', -1), ('numbers_to_words', 'yes'), ('voice', '')]:
            with self.subTest(key=key, value=value):
                original = self.audio[key]
                self.audio[key] = value
                with self.assertRaises(ConfigurationError):
                    self.build()
                self.audio[key] = original
        for inventory in ({}, {'../model': 'a' * 64}, {'/model': 'a' * 64},
                          {'C:/model': 'a' * 64}, {'model': 'not-a-hash'}):
            self.options['model_inventory'] = inventory
            with self.assertRaises(ConfigurationError):
                self.build()

    def test_round_trip_order_and_mutable_input_isolation(self):
        self.audio['dictionary'] = [dict(written='Y', spoken='ípsulon', approved=True)]
        audio_before, options_before = copy.deepcopy(self.audio), copy.deepcopy(self.options)
        original = self.build()
        self.assertEqual(self.audio, audio_before)
        self.assertEqual(self.options, options_before)
        self.assertTrue(compatible(original, json.loads(json.dumps(original))))
        self.audio['dictionary'][0]['spoken'] = 'changed'
        self.options['pcm_format']['channels'] = 2
        self.assertEqual(original['specification']['synthesis']['dictionary'][0]['spoken'], 'ípsulon')
        self.assertEqual(original['specification']['pcm_format']['channels'], 1)
        self.audio = dict(reversed(list(audio_before.items())))
        self.options = options_before
        self.assertEqual(original, self.build())
        self.audio['speed'] = 1
        one = self.build()
        self.audio['speed'] = 1.0
        self.assertEqual(one, self.build())

    def test_approved_configuration_is_accepted_without_modifying_it(self):
        path = Path(__file__).resolve().parents[4] / 'dados/documentacao/novo-empacotador/Exemplo-configuracao-apoio-visual-v5.toml'
        self.audio = tomllib.loads(path.read_text(encoding='utf-8'))['audio']
        self.assertEqual(self.build()['specification']['synthesis']['provider_voice_id'], 'F3')
        # Metadata support is not an adapter capability or a synthesis test.


if __name__ == '__main__':
    unittest.main()
