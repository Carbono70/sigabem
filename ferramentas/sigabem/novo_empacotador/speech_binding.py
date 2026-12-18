"""Source-pinned audio bindings; preserves draft gates and navigation timing."""
import copy
import hashlib
import math
import re
from pathlib import Path

from .config import ConfigurationError, digest
from .contract import validate_candidate
from .model_inventory import _signature
from .speech_composition import plan as clip_plan, produce as produce_clips

FORMAT = 'sigabem.speech-binding-plan/1'
PHASES = {'alternative_summary', 'journey_overview', 'departure_preparation',
          'arrival_guidance', 'destination_entry', 'farewell'}


def _require(ok, message):
    if not ok:
        raise ConfigurationError(message)


def _text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def plan(preparation, candidate, *, method_version='speech-binding/1'):
    """Inventory exact existing text, never infer a missing sentence or phase."""
    _require(method_version in ('speech-binding/1', 'speech-binding/2'), 'Unsupported speech binding method')
    body = preparation['preparation']
    _require(preparation.get('sha256') == digest(body), 'Preparation hash differs')
    validate_candidate(candidate)
    manifest = body['manifest_draft']
    source = manifest.get('source_info', {})
    config = candidate['package']['configuration']
    _require(source.get('candidate_sha256') == digest(candidate), 'Candidate differs from preparation')
    _require(source.get('configuration_sha256') == config['sha256'], 'Configuration differs from preparation')
    _require(all(manifest.get(k) == body['identity'].get(k) for k in ('package_id', 'package_version')), 'Package identity differs')
    _require(not manifest.get('audio') and 'audio_playlists' not in manifest, 'Preparation already contains recordings')
    audio = config['effective']['configuration'].get('audio')
    _require(isinstance(audio, dict), 'Candidate audio configuration required')
    _require(type(audio.get('concatenate_sentences')) is bool, 'Explicit concatenate_sentences required')
    routes = manifest.get('routes', [])
    route_ids = [r['id'] for r in routes]
    _require(len(route_ids) == len(set(route_ids)), 'Duplicate route ID')
    contexts = {}
    for route in routes:
        for field in ('instruction_ids', 'section_ids'):
            for identifier in route[field]:
                contexts.setdefault((field, identifier), []).append(route['id'])
    navigation = manifest.get('navigation_texts', {})
    phases = {}
    for binding in navigation.get('bindings', []):
        _require(binding.get('route_id') in route_ids and binding.get('purpose') in PHASES, 'Invalid existing phase binding')
        phases.setdefault(binding['text_id'], []).append(copy.deepcopy(binding))
    catalog = []; targets = []; gaps = []; known = set(); narrations = set()

    def add(collection, row, field, reference, route_context, phase=None, optional=False):
        identity = (collection, row['id'], reference)
        _require(identity not in known, 'Duplicate audio target')
        known.add(identity)
        _require(not row.get(reference), 'Existing audio reference cannot be replaced')
        text = row.get(field)
        if optional and (text is None or text == ''):
            return
        target = {'collection': collection, 'id': row['id'], 'text_field': field,
                  'audio_field': reference, 'source_sha256': digest(row),
                  'route_ids': sorted(set(route_context)), 'phase': phase}
        if not isinstance(text, str) or not text.strip():
            gaps.append({**target, 'code': 'text_unresolved'})
            return
        _require(not isinstance(row.get('text_hash'), str) or row['text_hash'] == _text_hash(text), 'Text hash differs at '+row['id'])
        # Reuse exact narration only. Targets, scopes, phases and source hashes
        # remain separate; this never activates a binding or changes its text.
        identifier = 'speech:' + digest(identity if method_version == 'speech-binding/1' else
            {'text_sha256': _text_hash(text), 'configuration_audio_sha256': digest(audio)})
        if identifier not in narrations:
            catalog.append({'id': identifier, 'text': text}); narrations.add(identifier)
        targets.append({**target, 'audio_id': identifier, 'text_sha256': _text_hash(text)})

    for collection, context_field in (('instructions', 'instruction_ids'), ('sections', 'section_ids')):
        for row in manifest.get(collection, []):
            add(collection, row, 'text', 'audio_id', contexts.get((context_field, row['id']), []))
    for row in navigation.get('entries', []):
        phase = row.get('purpose')
        _require(phase in PHASES, 'Unsupported navigation text purpose')
        context = [b['route_id'] for b in phases.get(row['id'], [])]
        if row.get('target_type') == 'route':
            _require(row.get('target_id') in route_ids, 'Navigation text belongs to foreign route')
            context.append(row['target_id'])
        add('navigation_texts', row, 'text', 'audio_id', context, phase)
    for row in routes:
        add('routes', row, 'overview', 'overview_audio_id', [row['id']], 'journey_overview', optional=True)
        add('routes', row, 'farewell_text', 'farewell_audio_id', [row['id']], 'farewell', optional=True)
    value = {'format': FORMAT, 'preparation_key': preparation['key'],
             'preparation_sha256': preparation['sha256'], 'source_manifest_sha256': digest(manifest),
             'candidate_sha256': source['candidate_sha256'], 'configuration_sha256': config['sha256'],
             'configuration_audio_sha256': digest(audio), 'concatenate_sentences': audio['concatenate_sentences'],
             'catalog': catalog, 'targets': targets, 'gaps': gaps,
             'phase_bindings_sha256': digest(navigation.get('bindings', [])),
             'phase_timing_sha256': digest(manifest.get('navigation_phase_timing')),
             'complete': not gaps and bool(catalog), 'approval_granted': False}
    if method_version != 'speech-binding/1': value['method_version'] = method_version
    return {'key': digest(value), **value}


def _verify_files(composition):
    descriptors = {a['path']: a for a in composition['audio']}
    _require(len(descriptors) == len(composition['audio']), 'Duplicate physical audio path')
    files = composition['files']
    _require(len(files) == len(descriptors) and {f['path'] for f in files} == set(descriptors), 'Audio file inventory differs')
    # Shared bytes may have distinct textual identities: read each source once.
    checked = set()
    for item in files:
        entry = descriptors[item['path']]
        _require(item['sha256'] == entry['sha256'], 'File descriptor hash differs')
        signature = (item['local_path'], item['sha256'], item['bytes'])
        if signature in checked:
            continue
        path = Path(item['local_path']); before = _signature(path.stat())
        total = 0; hasher = hashlib.sha256()
        with path.open('rb') as stream:
            while chunk := stream.read(1024 * 1024):
                total += len(chunk); hasher.update(chunk)
        _require(_signature(path.stat()) == before and total == item['bytes'] and hasher.hexdigest() == item['sha256'], 'MP3 bytes differ before binding')
        checked.add(signature)


def bind(preparation, candidate, binding_plan, production):
    expected = plan(preparation, candidate, method_version=binding_plan.get('method_version', 'speech-binding/1'))
    _require(binding_plan == expected and expected['complete'], 'Binding plan changed or has unresolved text')
    expected_clips = clip_plan(expected['catalog'], expected['concatenate_sentences'])
    _require(production.get('plan') == expected_clips, 'Produced clips belong to another text plan')
    _require(production.get('configuration_audio_sha256') == expected['configuration_audio_sha256'], 'Produced voice configuration differs')
    composition = production['composition']
    _require(composition.get('key') == digest({k: v for k, v in composition.items() if k != 'key'}) and composition.get('plan_key') == expected_clips['key'], 'Composition hash or source differs')
    _require(composition.get('format') == 'sigabem.speech-composition/1' and composition.get('approval_granted') is False, 'Unsupported or approved composition')
    physical = {a['id']: a for a in composition['audio']}
    playlists = composition['audio_playlists']
    _require(playlists.get('contract_version') == 'recorded-audio-playlists-v1' and playlists.get('schema_version') == 1, 'Unsupported playlist contract')
    entries = {e['id']: e for e in playlists['entries']}
    _require(len(physical) == len(composition['audio']) and len(entries) == len(playlists['entries']) and not set(physical).intersection(entries), 'Duplicate audio IDs')
    _require(set(entries) == {row['id'] for row in expected['catalog']}, 'Playlists missing or foreign')
    used = set()
    for row in expected['catalog']:
        entry = entries[row['id']]; text = ''; duration = 0
        for part in entry['parts']:
            clip = physical.get(part['audio_id']); separator = part['separator_after']
            _require(clip is not None and isinstance(separator, str) and re.fullmatch(r'[ \t\r\n]*', separator) is not None, 'Invalid physical clip or separator')
            _require(clip['text_hash'] == _text_hash(clip['text']), 'Physical text hash differs')
            _require(type(clip['duration_seconds']) in (int, float) and math.isfinite(clip['duration_seconds']) and clip['duration_seconds'] > 0, 'Invalid physical clip duration')
            text += clip['text'] + separator; duration += clip['duration_seconds']; used.add(clip['id'])
        _require(text == row['text'] == entry['text'] and entry['text_hash'] == _text_hash(text), 'Playlist differs from exact target text')
        _require(math.isfinite(duration) and duration > 0 and abs(duration - entry['duration_seconds']) < 1e-9, 'Playlist duration differs')
    _require(used == set(physical), 'Foreign unused physical clip')
    _verify_files(composition)
    manifest = copy.deepcopy(preparation['preparation']['manifest_draft'])
    indexes = {key: {r['id']: r for r in manifest.get(key, [])} for key in ('instructions', 'sections', 'routes')}
    indexes['navigation_texts'] = {r['id']: r for r in manifest.get('navigation_texts', {}).get('entries', [])}
    for target in expected['targets']:
        indexes[target['collection']][target['id']][target['audio_field']] = target['audio_id']
    manifest['audio'] = copy.deepcopy(composition['audio'])
    manifest['audio_playlists'] = copy.deepcopy(playlists)
    compatibility = manifest['compatibility']
    compatibility['required_features'] = sorted(set(compatibility['required_features'] + ['recorded-audio-v1', 'recorded-audio-playlists-v1', 'mp3-audio-v1']))
    version = tuple(int(n) for n in compatibility['min_app_version'].split('.'))
    if version < (0, 17, 1):
        compatibility['min_app_version'] = '0.17.1'
    value = {'format': 'sigabem.speech-binding/1', 'binding_plan_key': expected['key'],
             'preparation_key': preparation['key'], 'preparation_sha256': preparation['sha256'],
             'candidate_sha256': expected['candidate_sha256'], 'configuration_sha256': expected['configuration_sha256'],
             'composition_key': composition['key'], 'job_ids': copy.deepcopy(production['job_ids']),
             'manifest_draft': manifest, 'manifest_sha256': digest(manifest),
             'files': copy.deepcopy(composition['files']), 'target_count': len(expected['targets']),
             'preparation_blockers': copy.deepcopy(preparation['preparation'].get('blockers', [])),
             'phase_bindings_activated': False, 'voice_metadata_completed': False,
             'archive_built': False, 'operational': False, 'approval_granted': False}
    return {'key': digest(value), **value}


def produce(preparation, candidate, jobs, encoding_cache, *, method_version='speech-binding/1'):
    binding_plan = plan(preparation, candidate, method_version=method_version)
    _require(binding_plan['complete'], 'Unresolved preparation text; inspect binding plan gaps before synthesis')
    audio = candidate['package']['configuration']['effective']['configuration']['audio']
    production = produce_clips(binding_plan['catalog'], audio, jobs, encoding_cache)
    return bind(preparation, candidate, binding_plan, production)
