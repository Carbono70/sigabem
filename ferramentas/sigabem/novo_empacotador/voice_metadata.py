"""Verified local voice metadata and license asset; no archive or approval."""
import copy
import hashlib
import json
from pathlib import Path

from .config import ConfigurationError, digest
from .contract import validate_candidate
from .model_inventory import verify_inventory
from .recording_identity import recording_identity
from .recording_library import MAX_METADATA_BYTES
from .speech_renderer import MODEL_FILES, REVISION, validate_settings
from .speech_text import prepare_speech_text
from .speech_binding import _verify_files

FORMAT = 'sigabem.voice-metadata/1'
LICENSE_PATH = 'VOZ-LICENCA.txt'
LICENSE_SHA256 = '0d944a9110fed9a9602d60e0423a272903e7bd21ab060490774efc77c2275e9f'
ATTRIBUTION = 'Supertone; Ana é o nome de apresentação da voz F3, não autoria do modelo.'
SOURCE = 'https://huggingface.co/Supertone/supertonic-2'


def _require(ok, message):
    if not ok:
        raise ConfigurationError(message)


def describe(audio, model_root, expected_inventory):
    """Describe only the supported explicit model/voice and freshly checked bytes."""
    audio = validate_settings(audio)
    _require(isinstance(expected_inventory, dict) and set(expected_inventory) == set(MODEL_FILES),
             'Complete selected model inventory required')
    inventory = verify_inventory(model_root, expected_inventory)
    _require(inventory['LICENSE'] == LICENSE_SHA256, 'License differs from the selected local model catalog')
    try:
        raw = (Path(model_root) / 'LICENSE').read_bytes()
        _require(hashlib.sha256(raw).hexdigest() == inventory['LICENSE'], 'License changed during metadata preparation')
        license_text = raw.decode('utf-8')
        _require(bool(license_text.strip()), 'Empty model license')
    except (OSError, UnicodeError) as error:
        raise ConfigurationError('Model license could not be read: ' + str(error)) from error
    models = {name: sha for name, sha in inventory.items() if name.endswith('.onnx')}
    configs = {name: sha for name, sha in inventory.items() if name.endswith('.json')}
    _require(len(models) == 4 and len(configs) == 4, 'Unsupported model hash inventory')
    info = {'id': 'ana', 'name': 'Ana', 'locale': 'pt-BR', 'engine': 'supertonic-2',
            'model': 'supertonic-2', 'provider_voice_id': 'F3', 'model_revision': REVISION,
            'model_sha256': digest(models), 'config_sha256': digest(configs),
            'hash_method': 'sha256-of-canonical-json-sorted-file-to-sha256-map; UTF-8; compact separators',
            'model_hash_files': sorted(models), 'config_hash_files': sorted(configs),
            'model_inventory': copy.deepcopy(inventory), 'license': 'OpenRAIL-M',
            'license_file': LICENSE_PATH, 'source_license_sha256': inventory['LICENSE'],
            'attribution': ATTRIBUTION, 'source_url': SOURCE,
            'use_restriction': 'Sujeito à licença OpenRAIL-M e suas restrições de uso; ver VOZ-LICENCA.txt.',
            'generation': 'local', 'speed': audio['speed'], 'total_steps': audio['steps'], 'seed': audio['seed']}
    header = ATTRIBUTION + '\n' + SOURCE + '\nRevisão: ' + REVISION + '\nVoz sintética gerada localmente.\n\n'
    text = header + license_text
    encoded = text.encode('utf-8')
    asset = {'path': LICENSE_PATH, 'text': text, 'sha256': hashlib.sha256(encoded).hexdigest(), 'bytes': len(encoded)}
    verify_inventory(model_root, inventory)
    body = {'format': FORMAT, 'voice_info': info, 'license_asset': asset,
            'configuration_audio_sha256': digest(audio), 'approval_granted': False}
    return {'key': digest(body), **body}


def complete(binding, candidate, library, model_root, expected_inventory):
    """Add voice metadata after tracing every physical clip to its original WAV."""
    _require(binding.get('format') == 'sigabem.speech-binding/1', 'Speech binding required')
    _require(binding.get('key') == digest({k:v for k,v in binding.items() if k != 'key'}), 'Binding hash differs')
    _require(binding.get('approval_granted') is False and binding.get('operational') is False, 'Only unapproved internal binding accepted')
    validate_candidate(candidate)
    config = candidate['package']['configuration']
    _require(binding['candidate_sha256'] == digest(candidate) and binding['configuration_sha256'] == config['sha256'], 'Candidate or configuration differs from audio binding')
    original = binding['manifest_draft']
    _require(binding['manifest_sha256'] == digest(original), 'Bound manifest hash differs')
    _require('voice_info' not in original, 'Existing voice metadata cannot be silently replaced')
    audio = config['effective']['configuration']['audio']
    metadata = describe(audio, model_root, expected_inventory)
    inventory = metadata['voice_info']['model_inventory']
    _require(bool(original.get('audio')), 'No physical clips to identify')
    verified = {}; sources = []
    for clip in original['audio']:
        provenance = clip.get('original_record')
        _require(isinstance(provenance, dict) and set(provenance) == {'identity_key', 'record_key', 'encoding_key'}, 'Physical clip requires explicit original-record provenance')
        key = digest({'identity_key': provenance['identity_key'], 'encoding_key': provenance['encoding_key']})
        _require(clip['id'] == 'clip:' + key and clip['path'] == 'audio/' + key + '.mp3', 'Physical clip identity differs from provenance')
        pair = (provenance['identity_key'], provenance['record_key'])
        if pair not in verified:
            try:
                path = library._record_path(*pair)
                with path.open('rb') as stream:
                    raw = stream.read(MAX_METADATA_BYTES + 1)
                _require(len(raw) <= MAX_METADATA_BYTES, 'Original recording metadata exceeds limit')
                saved = json.loads(raw)
                verified[pair] = library.get(saved['identity'], pair[1])
            except (OSError, ValueError, KeyError) as error:
                raise ConfigurationError('Original recording could not be verified: ' + str(error)) from error
        record = verified[pair]
        _require(record is not None and record['identity']['key'] == pair[0], 'Original identity differs from clip')
        spec = record['identity']['specification']
        _require(spec['text'] == clip['text'] and record['file_sha256'] == clip['source_sha256'], 'Clip text or WAV differs from original')
        prepared = prepare_speech_text(clip['text'], audio)
        expected = recording_identity(prepared['display_text'], prepared['synthesis_text'], audio,
            model_inventory=inventory, normalizer_revision=prepared['normalizer_revision'],
            renderer_fingerprint=spec['renderer_fingerprint'], pcm_format=spec['pcm_format'])
        _require(record['identity'] == expected, 'Original voice, model, dictionary or synthesis settings differ from declaration')
        sources.append({'audio_id': clip['id'], **copy.deepcopy(provenance), 'file_sha256': record['file_sha256']})
    _verify_files({'audio': original['audio'], 'files': binding['files']})
    manifest = copy.deepcopy(original)
    manifest['voice_info'] = copy.deepcopy(metadata['voice_info'])
    compatibility = manifest['compatibility']
    compatibility['required_features'] = sorted(set(compatibility['required_features'] + ['voice-info-v1']))
    body = {'format': 'sigabem.voiced-draft/1', 'binding_key': binding['key'],
            'preparation_key': binding['preparation_key'], 'preparation_sha256': binding['preparation_sha256'],
            'candidate_sha256': binding['candidate_sha256'], 'configuration_sha256': binding['configuration_sha256'],
            'metadata': metadata, 'recording_sources': sources, 'manifest_draft': manifest,
            'manifest_sha256': digest(manifest), 'files': copy.deepcopy(binding['files']),
            'text_assets': [copy.deepcopy(metadata['license_asset'])],
            'preparation_blockers': copy.deepcopy(binding['preparation_blockers']),
            'voice_metadata_completed': True, 'phase_bindings_activated': False,
            'archive_built': False, 'operational': False, 'approval_granted': False}
    return {'key': digest(body), **body}
