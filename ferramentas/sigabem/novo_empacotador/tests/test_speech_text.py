"""Dictionary-only text flow with explicit, versioned numbers_to_words=false."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.speech_text import prepare_speech_text
from novo_empacotador.recording_identity import recording_identity
from novo_empacotador.workspace import Workspace

ROOT=Path(__file__).resolve().parents[4]

class SpeechTextTests(unittest.TestCase):
    def audio(self):
        return dict(numbers_to_words=False,dictionary=[dict(written='Y',spoken='ípsulon',approved=True)])

    def test_numeric_notation_codes_dates_and_phones_remain_exact(self):
        text='Bloco Y: 20 metros, 2 degraus. Sala A12, 23/11/2026, (21) 2222-3333.'
        result=prepare_speech_text(text,self.audio())
        self.assertEqual(result['display_text'],text)
        self.assertEqual(result['synthesis_text'],text.replace(' Y:', ' ípsulon:'))
        self.assertFalse(result['automatic_number_conversion'])
        self.assertFalse(result['numbers_to_words'])
        self.assertTrue(result['text_ready'])

    def test_requested_conversion_is_rejected_instead_of_silently_ignored(self):
        audio=self.audio();audio['numbers_to_words']=True
        with self.assertRaisesRegex(ConfigurationError,'numbers_to_words=false'):
            prepare_speech_text('20 metros.',audio)

    def test_flag_and_dictionary_must_be_explicit_and_valid(self):
        for audio in (None,{},dict(numbers_to_words=0,dictionary=[]),
                dict(numbers_to_words='false',dictionary=[]),dict(numbers_to_words=False),
                dict(numbers_to_words=False,dictionary=None)):
            with self.subTest(audio=audio),self.assertRaises(ConfigurationError):
                prepare_speech_text('20 metros.',audio)
        self.assertEqual(prepare_speech_text('20 metros.',dict(numbers_to_words=False,dictionary=[]))['synthesis_text'],'20 metros.')

    def test_inputs_unchanged_and_identity_of_text_is_reproducible(self):
        audio=self.audio();before=copy.deepcopy(audio)
        first=prepare_speech_text('Bloco Y.',audio)
        self.assertEqual(audio,before)
        self.assertEqual(first,prepare_speech_text('Bloco Y.',audio))
        audio['dictionary'][0]['spoken']='outra'
        self.assertNotEqual(first['key'],prepare_speech_text('Bloco Y.',audio)['key'])

    def test_preparation_feeds_recording_identity_with_conversion_disabled(self):
        audio=self.audio();audio.update(engine='fixture',voice='fixture',provider_voice_id='fixture',model_revision='fixture/1',speed=1,steps=10,seed=42)
        prepared=prepare_speech_text('Y: 20 metros.',audio)
        identity=recording_identity(prepared['display_text'],prepared['synthesis_text'],audio,
            normalizer_revision=prepared['normalizer_revision'],model_inventory={'fixture':'a'*64},renderer_fingerprint='b'*64,
            pcm_format=dict(container='wav',sample_rate_hz=24000,channels=1,sample_format='pcm_s16le'))
        self.assertEqual(identity['specification']['synthesis_text'],'ípsulon: 20 metros.')
        self.assertFalse(identity['specification']['synthesis']['numbers_to_words'])

class SpeechConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Workspace(self.tmp.name);self.addCleanup(self.w.consumer_tests.close)
        source=ROOT/'dados/novo-empacotador/configurations/d2d7d6a6746b919963bdbcb3faad5a41-r4.json'
        record=json.loads(source.read_text(encoding='utf-8'))
        self.base=self.w.import_configuration(record['toml'],record['adjustments_toml'])

    def test_edit_creates_revision_and_preserves_all_other_choices(self):
        original=copy.deepcopy(self.base)
        revised=self.w.revise_configuration(self.base['key'],{'audio.numbers_to_words':False},'User postponed automatic conversion')
        self.assertEqual(revised['revision'],self.base['revision']+1)
        expected=copy.deepcopy(self.base['document']);expected['revision']+=1;expected['audio']['numbers_to_words']=False
        expected['change_note']='User postponed automatic conversion'
        self.assertEqual(revised['document'],expected)
        self.assertEqual(revised['adjustments_toml'],self.base['adjustments_toml'])
        self.assertEqual(self.w.configuration(self.base['key'])[0]['toml'],original['toml'])
        self.assertTrue(self.base['document']['audio']['numbers_to_words'])
        self.assertIn('20 metros',prepare_speech_text('Y: 20 metros.',revised['document']['audio'])['synthesis_text'])

    def test_non_boolean_edit_never_creates_a_revision(self):
        for bad in (0,1,None,'false'):
            with self.assertRaises(ConfigurationError):
                self.w.revise_configuration(self.base['key'],{'audio.numbers_to_words':bad},'Invalid fixture')
        self.assertEqual(len(self.w.catalogue()['configurations']),1)

if __name__=='__main__':unittest.main()
