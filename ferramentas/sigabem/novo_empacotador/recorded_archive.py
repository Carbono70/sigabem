"""Atomic candidate ZIP with verified recordings; does not activate navigation."""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

from .config import ConfigurationError, digest
from .distribution import project
from .package_files import MANIFEST, PHOTO, MAX_MANIFEST, MAX_ARCHIVE, verify_assets
from .release_candidate import non_recording_projection
from .manifest_validation import validate_manifest
from .archive_import import validate_archive
from .model_inventory import _signature

CHUNK = 1024 * 1024
LICENSE = 'VOZ-LICENCA.txt'
REHEARSAL_FEATURE = 'recorded-interface-test-v1'
LARGE_MANIFEST = 128 * 1024 * 1024


def _require(ok, message):
    if not ok:
        raise ConfigurationError(message)


def _hash(path):
    hasher = hashlib.sha256(); size = 0
    with Path(path).open('rb') as stream:
        while chunk := stream.read(CHUNK):
            size += len(chunk); hasher.update(chunk)
    return hasher.hexdigest(), size


def _checked_envelope(record, field=None):
    if field:
        _require(record.get('sha256') == digest(record[field]), 'Source envelope hash differs')
    else:
        _require(record.get('key') == digest({k:v for k,v in record.items() if k != 'key'}), 'Audio envelope hash differs')


def assemble(preparation, voiced, destination, *, asset_record=None, photo_data=None, interface_test=False):
    """Create a complete-file draft ZIP, verified by the real consumer before publish.

    No operational or approval gate is waived. Destination must be new and its
    parent must exist. Temporary bytes are deleted if any verification fails.
    """
    _checked_envelope(preparation, 'preparation'); _checked_envelope(voiced)
    body = preparation['preparation']; source = voiced['manifest_draft']
    _require(voiced.get('format') == 'sigabem.voiced-draft/1' and voiced.get('voice_metadata_completed') is True, 'Completed local voice metadata required')
    _require(voiced.get('approval_granted') is False and voiced.get('operational') is False, 'Only an unapproved draft may enter candidate assembly')
    _require(voiced['preparation_key'] == preparation['key'] and voiced['preparation_sha256'] == preparation['sha256'], 'Audio belongs to another preparation')
    _require(voiced['manifest_sha256'] == digest(source), 'Voiced manifest changed')
    _require(voiced['preparation_blockers'] == body['blockers'], 'Preparation blockers changed')
    _require(non_recording_projection(source) == non_recording_projection(body['manifest_draft']), 'Audio draft changes non-recording preparation content')
    _require(source.get('publication_status') == 'draft' and all(r.get('status') == 'draft' and r.get('eligible') is False and not r.get('interface_test') for r in source['routes']), 'Candidate writer requires draft, ineligible routes')
    _require(not source.get('review_resources'), 'Additional graphic resources require a separate verified asset contract')
    pending = verify_assets(preparation, asset_record, photo_data)
    _require(not pending, 'Frozen map assets are incomplete')
    metadata = voiced['metadata']; _checked_envelope(metadata)
    _require(metadata.get('format') == 'sigabem.voice-metadata/1' and metadata['voice_info'] == source['voice_info'], 'Voice metadata differs from manifest')
    text_assets = voiced['text_assets']
    _require(text_assets == [metadata['license_asset']], 'License asset differs from verified metadata')
    license_asset = text_assets[0]
    _require(license_asset['path'] == LICENSE and source['voice_info'].get('license_file') == LICENSE, 'Unsupported license path')
    license_data = license_asset['text'].encode('utf-8')
    _require(len(license_data) == license_asset['bytes'] and hashlib.sha256(license_data).hexdigest() == license_asset['sha256'], 'License bytes differ')
    physical = {a['path']: a for a in source['audio']}
    files = voiced['files']
    _require(bool(physical) and len(physical) == len(source['audio']) and len(files) == len(physical) and {f['path'] for f in files} == set(physical), 'Recording inventory differs')
    for item in files:
        _require(re.fullmatch(r'audio/[a-f0-9]{64}\.mp3', item['path']) is not None, 'Unsafe or unsupported recording path')
        _require(type(item['bytes']) is int and 0 < item['bytes'] <= MAX_ARCHIVE and item['sha256'] == physical[item['path']]['sha256'], 'Recording descriptor differs')
    manifest, removed = project(source)
    _require(type(interface_test) is bool, 'Explicit interface test boolean required')
    metadata_defaults = []
    if interface_test:
        _require(body['identity'].get('purpose') == 'interface_test', 'Preparation must explicitly request interface rehearsal')
        manifest.update(schema_version=2, publication_status='interface_test')
        for route in manifest['routes']: route['interface_test'] = True
        compatibility = manifest['compatibility']
        # This explicit current-consumer contract also permits the campus-sized
        # provenance manifest. Legacy ordinary candidates retain their budget.
        compatibility['required_features'] = sorted(set(compatibility['required_features']) | {REHEARSAL_FEATURE, 'large-package-v1'})
        compatibility['min_app_version'] = max(compatibility['min_app_version'], '0.25.0', key=lambda v: tuple(map(int,v.split('.'))))
        # Older adapters emitted draft prose without the consumer's required
        # metadata containers. Match the explicit text-rehearsal projection:
        # represent absent evidence as absent, never as approval or a fact.
        for row in manifest.get('navigation_texts', {}).get('entries', []):
            defaults = {'orientation_basis': 'Orientação física não verificada; somente ensaio da interface.',
                        'conditions': [], 'evidence_refs': [], 'source_refs': [], 'review_notes': []}
            missing = [field for field in defaults if field not in row]
            if missing:
                _require(row.get('review_status') == 'draft' and row.get('fact_check_status') == 'unverified', 'Incomplete approved phase metadata cannot be inferred')
                for field in missing: row[field] = copy.deepcopy(defaults[field])
                metadata_defaults.append({'text_id': row['id'], 'fields': missing, 'meaning': 'Missing evidence remains unspecified; no physical fact confirmed'})
    manifest_limit = LARGE_MANIFEST if 'large-package-v1' in manifest['compatibility']['required_features'] else MAX_MANIFEST
    validation = validate_manifest(manifest)
    _require(validation['valid'], 'Application validator rejected candidate manifest')
    max_entries = 5000 if 'large-package-v1' in manifest['compatibility']['required_features'] else 2000
    _require(len(files) + 2 + int(photo_data is not None) <= max_entries, 'Too many archive entries for declared capabilities')
    _require(sum(f['bytes'] for f in files) + len(license_data) <= MAX_ARCHIVE, 'Recordings exceed local ZIP budget')
    destination = Path(destination).absolute()
    _require(destination.suffix.lower() == '.zip' and destination.parent.is_dir() and not destination.exists(), 'New ZIP destination in an existing directory required')
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.zip.tmp', delete=False) as stream:
            staged = Path(stream.name)
        expected = {}; items = {f['path']: ('file', f) for f in files}
        items[LICENSE] = ('bytes', license_data)
        if photo_data is not None: items[PHOTO] = ('bytes', photo_data)
        items[MANIFEST] = ('manifest', manifest)
        with zipfile.ZipFile(staged, 'w', allowZip64=False) as archive:
            for name, (kind, value) in sorted(items.items()):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3; info.external_attr = 0o100600 << 16
                info.compress_type = zipfile.ZIP_STORED if kind == 'file' or name == PHOTO else zipfile.ZIP_DEFLATED
                checksum = hashlib.sha256(); total = 0; since_check = 0
                def write(chunk, target):
                    nonlocal total, since_check
                    total += len(chunk); since_check += len(chunk)
                    _require(total <= (manifest_limit if kind == 'manifest' else MAX_ARCHIVE), 'Archive entry exceeds local limit')
                    checksum.update(chunk); target.write(chunk)
                    if since_check >= CHUNK:
                        _require(staged.stat().st_size <= MAX_ARCHIVE, 'ZIP exceeds local 50 MiB limit')
                        since_check = 0
                with archive.open(info, 'w') as target:
                    if kind == 'manifest':
                        for chunk in json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).iterencode(value):
                            write(chunk.encode('utf-8'), target)
                    elif kind == 'bytes':
                        for start in range(0, len(value), CHUNK): write(value[start:start + CHUNK], target)
                    else:
                        path = Path(value['local_path']); before = _signature(path.stat())
                        with path.open('rb') as incoming:
                            while chunk := incoming.read(CHUNK): write(chunk, target)
                        _require(_signature(path.stat()) == before and total == value['bytes'] and checksum.hexdigest() == value['sha256'], 'Recording changed during archive copy')
                expected[name] = {'path': name, 'bytes': total, 'sha256': checksum.hexdigest()}
        archive_sha, archive_bytes = _hash(staged)
        _require(archive_bytes <= MAX_ARCHIVE, 'ZIP including directory exceeds local 50 MiB limit')
        entries = []
        with zipfile.ZipFile(staged) as archive:
            _require(archive.namelist() == sorted(items), 'ZIP inventory changed')
            for name in archive.namelist():
                checksum = hashlib.sha256(); size = 0
                with archive.open(name) as incoming:
                    while chunk := incoming.read(CHUNK): size += len(chunk); checksum.update(chunk)
                _require(size == expected[name]['bytes'] and checksum.hexdigest() == expected[name]['sha256'], 'ZIP did not preserve exact entry bytes')
                entry = archive.getinfo(name)
                entries.append({**expected[name], 'compressed_bytes': entry.compress_size, 'compression_method': entry.compress_type, 'crc32': format(entry.CRC, '08x')})
        # Current consumer bridge is explicitly bounded to 50 MiB; the writer itself
        # streams large resources and does not build a second uncompressed ZIP copy.
        imported = validate_archive(staged.read_bytes())
        _require(imported['accepted'] and imported.get('media_error') is None, 'Real application importer rejected candidate archive')
        _require(type(imported.get('audio_verified_count')) is int and imported['audio_verified_count'] == len(physical) and imported.get('manifest') == manifest, 'Importer did not verify all expected audio and exact manifest')
        _require(_hash(staged) == (archive_sha, archive_bytes) and imported['archive_sha256'] == archive_sha, 'ZIP changed during consumer verification')
        receipt = {'format': 'sigabem.recorded-candidate-archive/1', 'preparation_key': preparation['key'],
                   'preparation_sha256': preparation['sha256'], 'voiced_draft_key': voiced['key'],
                   'source_manifest_sha256': voiced['manifest_sha256'], 'manifest_sha256': expected[MANIFEST]['sha256'],
                   'archive_sha256': archive_sha, 'archive_bytes': archive_bytes, 'entries': entries,
                   'removed_audit': removed, 'preparation_blockers': copy.deepcopy(body['blockers']),
                   'consumer_import_accepted': True, 'audio_verified_count': imported['audio_verified_count'],
                   'consumer_evidence_sha256': digest(imported), 'archive_built': True,
                   'recording_files_included': True, 'operational_export_available': False,
                   'approval_granted': False, 'publication_performed': False}
        if interface_test:
            receipt['interface_test'] = True
            receipt['navigation_metadata_defaults'] = metadata_defaults
        receipt = {'key': digest(receipt), **receipt}
        with staged.open('r+b') as stream: os.fsync(stream.fileno())
        os.link(staged, destination)  # Atomic publication; never overwrite history.
        return receipt
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, zipfile.LargeZipFile) as error:
        if isinstance(error, ConfigurationError): raise
        raise ConfigurationError('Candidate archive assembly failed: ' + str(error)) from error
    finally:
        if staged is not None: staged.unlink(missing_ok=True)
