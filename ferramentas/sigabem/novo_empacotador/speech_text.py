"""Prepare speech text using the approved dictionary; retain numeric notation."""
from .config import ConfigurationError, digest
from .pronunciation import apply_dictionary, METHOD as DICTIONARY_METHOD

CONTRACT = 'sigabem.speech-text/1'
METHOD = 'speech-text-dictionary-only/1'


def prepare_speech_text(text, audio):
    if not isinstance(audio, dict) or type(audio.get('numbers_to_words')) is not bool:
        raise ConfigurationError('audio.numbers_to_words deve ser booleano explícito')
    if audio['numbers_to_words']:
        raise ConfigurationError('Conversão automática desativada nesta implementação; use numbers_to_words=false em uma nova revisão explícita')
    if 'dictionary' not in audio:
        raise ConfigurationError('Dicionário de pronúncia deve ser explícito, mesmo quando vazio')
    stage = apply_dictionary(text, audio['dictionary'])
    body = {'format': CONTRACT, 'normalizer_revision': METHOD,
        'dictionary_method': DICTIONARY_METHOD, 'display_text': stage['display_text'],
        'synthesis_text': stage['synthesis_text'], 'dictionary_sha256': stage['dictionary_sha256'],
        'replacements': stage['replacements'], 'numbers_to_words': False,
        'automatic_number_conversion': False, 'text_ready': True}
    return {'key': digest(body), **body}
