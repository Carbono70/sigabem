"""Identity of original recordings, independent of synthesis and MP3 encoding."""
from __future__ import annotations

import copy
import math
import re

from .config import ConfigurationError, digest
from .pronunciation import validate_dictionary

CONTRACT = 'sigabem.recording-identity/1'
SYNTHESIS_FIELDS = {'engine', 'voice', 'provider_voice_id', 'model_revision',
                    'speed', 'steps', 'seed', 'dictionary', 'numbers_to_words'}
OTHER_AUDIO_FIELDS = {'audio_profile', 'concatenate_sentences',
                      'section_reuse_level', 'regeneration'}


def _require(ok, message):
    if not ok:
        raise ConfigurationError(message)


def _text(value, field):
    _require(isinstance(value, str) and bool(value.strip()), field + ': texto obrigatório')
    return value


def _sha256(value, field):
    _require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None,
             field + ': SHA-256 hexadecimal minúsculo obrigatório')
    return value


def recording_identity(text, synthesis_text, audio, *, model_inventory,
                       normalizer_revision, renderer_fingerprint, pcm_format):
    """Require resolved inputs; no defaults, model reads, synthesis or approval.

    model_inventory maps relative POSIX file names to hashes of actual bytes.
    renderer_fingerprint identifies the effective adapter/runtime implementation.
    pcm_format describes the original recording, not its distribution encoding.
    The caller must produce synthesis_text and verify those effective inputs.
    """
    _text(text, 'text')
    _text(synthesis_text, 'synthesis_text')
    _text(normalizer_revision, 'normalizer_revision')
    _sha256(renderer_fingerprint, 'renderer_fingerprint')
    _require(isinstance(audio, dict), 'audio: tabela obrigatória')
    _require(not (set(audio) - SYNTHESIS_FIELDS - OTHER_AUDIO_FIELDS),
             'audio: campo desconhecido; revisar o contrato de identidade')
    _require(SYNTHESIS_FIELDS <= set(audio), 'audio: especificação de síntese incompleta')
    settings = {key: copy.deepcopy(audio[key]) for key in SYNTHESIS_FIELDS}
    for field in ('engine', 'voice', 'provider_voice_id', 'model_revision'):
        _text(settings[field], field)
    speed = settings['speed']
    _require(type(speed) in (int, float) and math.isfinite(speed) and speed > 0,
             'speed: número finito positivo obrigatório')
    # 1 and 1.0 describe the same effective speed, including after TOML parsing.
    settings['speed'] = float(speed)
    _require(type(settings['steps']) is int and settings['steps'] > 0,
             'steps: inteiro positivo obrigatório')
    _require(type(settings['seed']) is int and 0 <= settings['seed'] <= 4294967295,
             'seed: inteiro entre 0 e 4294967295 obrigatório')
    _require(type(settings['numbers_to_words']) is bool,
             'numbers_to_words: booleano obrigatório')
    settings['dictionary'] = validate_dictionary(settings['dictionary'])
    _require(isinstance(model_inventory, dict) and bool(model_inventory),
             'model_inventory: inventário efetivo obrigatório')
    inventory = {}
    for name, sha in model_inventory.items():
        _text(name, 'model_inventory.path')
        _require(not any(c in name for c in ('\\', ':', '\x00'))
                 and all(part not in ('', '.', '..') for part in name.split('/')),
                 'model_inventory: caminho relativo POSIX obrigatório')
        inventory[name] = _sha256(sha, 'model_inventory.sha256')
    _require(isinstance(pcm_format, dict)
             and set(pcm_format) == {'container', 'sample_rate_hz', 'channels', 'sample_format'},
             'pcm_format: informar container, sample_rate_hz, channels e sample_format')
    _require(pcm_format['container'] == 'wav', 'pcm_format.container: esperado wav')
    _require(type(pcm_format['sample_rate_hz']) is int and pcm_format['sample_rate_hz'] > 0,
             'pcm_format.sample_rate_hz: inteiro positivo obrigatório')
    _require(type(pcm_format['channels']) is int and pcm_format['channels'] > 0,
             'pcm_format.channels: inteiro positivo obrigatório')
    _require(pcm_format['sample_format'] in ('pcm_s16le', 'pcm_s24le', 'pcm_f32le'),
             'pcm_format.sample_format: formato PCM não reconhecido')
    specification = {'contract': CONTRACT, 'language': 'pt-BR',
        'text': text, 'synthesis_text': synthesis_text, 'synthesis': settings,
        'model_inventory': inventory, 'normalizer_revision': normalizer_revision,
        'renderer_fingerprint': renderer_fingerprint, 'pcm_format': copy.deepcopy(pcm_format)}
    return {'key': digest(specification), 'specification': specification}


def _verified(identity):
    _require(isinstance(identity, dict) and set(identity) == {'key', 'specification'},
             'Identidade de gravação inválida')
    spec = identity['specification']
    fields = {'contract', 'language', 'text', 'synthesis_text', 'synthesis',
              'model_inventory', 'normalizer_revision', 'renderer_fingerprint', 'pcm_format'}
    _require(isinstance(spec, dict) and set(spec) == fields
             and spec['contract'] == CONTRACT and spec['language'] == 'pt-BR',
             'Contrato de identidade não reconhecido')
    # Revalidate persisted metadata; a matching claimed key is not sufficient.
    rebuilt = recording_identity(spec['text'], spec['synthesis_text'], spec['synthesis'],
        model_inventory=spec['model_inventory'], normalizer_revision=spec['normalizer_revision'],
        renderer_fingerprint=spec['renderer_fingerprint'], pcm_format=spec['pcm_format'])
    _sha256(identity['key'], 'key')
    _require(identity['key'] == rebuilt['key'] and spec == rebuilt['specification'],
             'Identidade de gravação divergente dos metadados')
    return rebuilt


def compatible(stored, requested):
    """Metadata compatibility only; the library must still verify file bytes."""
    return _verified(stored)['key'] == _verified(requested)['key']
