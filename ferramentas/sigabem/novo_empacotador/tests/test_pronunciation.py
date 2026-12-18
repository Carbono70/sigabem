"""Exact display preservation and non-cascading, approved pronunciation edits."""
import copy
from pathlib import Path
import sys
import tomllib
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.pronunciation import apply_dictionary, validate_dictionary
from novo_empacotador.recording_identity import recording_identity, compatible


def entry(written, spoken, approved=True):
    return dict(written=written, spoken=spoken, approved=approved)


class PronunciationTests(unittest.TestCase):
    def test_approved_words_match_case_without_changing_embedded_letters(self):
        text = 'Bloco Y, y! NY Y2 _Y Y_ Y.'
        result = apply_dictionary(text, [entry('Y', 'ípsulon')])
        self.assertEqual(result['display_text'], text)
        self.assertEqual(result['synthesis_text'], 'Bloco ípsulon, ípsulon! NY Y2 _Y Y_ ípsulon.')
        self.assertEqual(len(result['replacements']), 3)

    def test_longest_phrase_wins_and_dictionary_order_does_not_change_speech(self):
        dictionary = [entry('Y', 'ípsulon'), entry('Bloco Y', 'bloco ípsulon')]
        text = 'Vá ao BLOCO Y. Depois, Y.'
        result = apply_dictionary(text, dictionary)
        self.assertEqual(result['synthesis_text'], 'Vá ao bloco ípsulon. Depois, ípsulon.')
        self.assertEqual([r['matched_text'] for r in result['replacements']], ['BLOCO Y', 'Y'])
        reversed_result = apply_dictionary(text, list(reversed(dictionary)))
        self.assertEqual(result['synthesis_text'], reversed_result['synthesis_text'])
        self.assertEqual(result['replacements'], reversed_result['replacements'])

    def test_replacements_are_not_recursively_processed(self):
        result = apply_dictionary('Y X', [entry('Y', 'X'), entry('X', 'outra')])
        self.assertEqual(result['synthesis_text'], 'X outra')
        self.assertEqual(len(result['replacements']), 2)

    def test_unapproved_and_empty_dictionary_leave_exact_original_text(self):
        text = 'Campus Y: 20 metros.\r\n  Dois espaços.'
        for dictionary in ([], [entry('campus', 'câmpus', False)]):
            result = apply_dictionary(text, dictionary)
            self.assertEqual(result['synthesis_text'], text)
            self.assertEqual(result['replacements'], [])
            self.assertTrue(result['stage_only'])
            self.assertFalse(result['numbers_processed'])

    def test_unicode_casefold_expansion_has_original_character_offsets(self):
        text = 'Árvore: Straße e STRASSE. İ.'
        result = apply_dictionary(text, [entry('straße', 'rua'), entry('i', 'letra')])
        self.assertEqual(result['synthesis_text'], 'Árvore: rua e rua. İ.')
        for r in result['replacements']:
            self.assertEqual(text[r['source_start']:r['source_end']], r['matched_text'])
        self.assertEqual([r['matched_text'] for r in result['replacements']], ['Straße', 'STRASSE'])

    def test_whitespace_punctuation_and_unmatched_unicode_are_preserved(self):
        text = '  (Y)\r\nCafé e cafe\u0301; Bloco  Y!'
        result = apply_dictionary(text, [entry('Y', 'ípsulon'), entry('café', 'cafê'), entry('Bloco Y', 'bloco ípsulon')])
        self.assertEqual(result['display_text'], text)
        self.assertEqual(result['synthesis_text'], '  (ípsulon)\r\ncafê e cafe\u0301; Bloco  ípsulon!')

    def test_invalid_or_casefold_duplicate_entries_fail_before_applying(self):
        for dictionary in (None, {}, [entry('', 'x')], [entry('Y', '')],
                           [entry('Y', 'x', 1)], [entry('Y', 'x'), entry('y', 'z', False)],
                           [entry('Straße', 'x'), entry('STRASSE', 'z')], [{'written': 'Y'}]):
            with self.subTest(dictionary=dictionary), self.assertRaises(ConfigurationError):
                apply_dictionary('Y', dictionary)
        for text in (None, '', '   '):
            with self.assertRaises(ConfigurationError): apply_dictionary(text, [])

    def test_input_isolation_and_approved_v5_entry(self):
        path = Path(__file__).resolve().parents[4] / 'dados/documentacao/novo-empacotador/Exemplo-configuracao-apoio-visual-v5.toml'
        dictionary = tomllib.loads(path.read_text(encoding='utf-8'))['audio']['dictionary']
        original = copy.deepcopy(dictionary)
        result = apply_dictionary('Siga até o Bloco Y no campus.', dictionary)
        self.assertEqual(result['synthesis_text'], 'Siga até o Bloco ípsulon no campus.')
        self.assertEqual(dictionary, original)
        validated = validate_dictionary(dictionary); validated[0]['spoken'] = 'changed'
        result['replacements'][0]['spoken'] = 'changed'
        self.assertEqual(dictionary, original)

    def test_prepared_text_and_method_feed_identity_without_overwriting_display(self):
        dictionary = [entry('Y', 'ípsulon')]
        settings = dict(engine='fixture', voice='fixture', provider_voice_id='fixture',
            model_revision='fixture/1', speed=1, steps=10, seed=42, dictionary=dictionary, numbers_to_words=False)
        options = dict(model_inventory={'fixture': 'a'*64}, renderer_fingerprint='b'*64,
            pcm_format=dict(container='wav', sample_rate_hz=24000, channels=1, sample_format='pcm_s16le'))
        text = 'Bloco Y.'
        result = apply_dictionary(text, dictionary)
        first = recording_identity(text, result['synthesis_text'], settings,
            normalizer_revision=result['method_version'], **options)
        settings['dictionary'] = [entry('Y', 'outro')]
        revised = apply_dictionary(text, settings['dictionary'])
        second = recording_identity(text, revised['synthesis_text'], settings,
            normalizer_revision=revised['method_version'], **options)
        self.assertFalse(compatible(first, second))
        self.assertEqual(first['specification']['text'], second['specification']['text'])


if __name__ == '__main__': unittest.main()
