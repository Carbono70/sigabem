"""Explicit application projection; full source and removed audit stay local.

This plans manifest bytes only. It does not process recordings, waive content
gates, create an operational ZIP or grant approval.
"""
import copy,json
from .config import ConfigurationError, digest

METHOD = 'sigabem.distribution-projection/1'
# Only these known internal payloads are removed. In particular source_info,
# segment_provenance/canonical_json, oriented paths, conditions and review
# decisions remain unchanged; an unknown extension is always preserved.
AUDIT_FIELDS = {'pois': {'source_metadata'}, 'segments': {'source_metadata'},
                'routes': {'source_features'}}


def encoded_size(value):
    return sum(len(chunk.encode('utf-8')) for chunk in json.JSONEncoder(
        ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).iterencode(value))


def project(manifest):
    if not isinstance(manifest, dict):
        raise ConfigurationError('Manifesto deve ser objeto')
    result = {}; removed = []
    for field, value in manifest.items():
        if field not in AUDIT_FIELDS:
            result[field] = copy.deepcopy(value)
            continue
        if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
            raise ConfigurationError(field+': lista de objetos exigida para projeção')
        result[field] = []
        for index, row in enumerate(value):
            kept = {}
            for key, item in row.items():
                if key in AUDIT_FIELDS[field]:
                    removed.append({'collection': field, 'index': index, 'id': row.get('id'),
                                    'field': key, 'sha256': digest(item),
                                    'canonical_bytes': encoded_size(item)})
                else:
                    kept[key] = copy.deepcopy(item)
            result[field].append(kept)
    return result, removed


def plan(preparation):
    if not isinstance(preparation, dict) or not isinstance(preparation.get('preparation'), dict):
        raise ConfigurationError('Informe uma preparação congelada')
    body = preparation['preparation']
    if digest(body) != preparation.get('sha256'):
        raise ConfigurationError('Preparação difere do hash salvo')
    original = body['manifest_draft']
    identity = body['identity']
    if any(original.get(key) != identity.get(key) for key in ('package_id', 'package_version')):
        raise ConfigurationError('Identidade do manifesto difere da preparação')
    manifest, removed = project(original)
    original_size = encoded_size(original)
    projected_size = encoded_size(manifest)
    gaps = []
    for field in ('instructions', 'sections'):
        for row in manifest.get(field, []):
            if not isinstance(row.get('text'), str) or not row['text'].strip():
                gaps.append({'collection': field, 'id': row.get('id'), 'code': 'text_unresolved'})
    for row in manifest.get('navigation_texts', {}).get('entries', []):
        if not isinstance(row.get('text'), str) or not row['text'].strip():
            gaps.append({'collection': 'navigation_texts', 'id': row.get('id'), 'code': 'text_unresolved'})
    value = {'format': METHOD, 'preparation_key': preparation['key'],
        'preparation_sha256': preparation['sha256'], 'source_manifest_sha256': digest(original),
        'manifest_sha256': digest(manifest), 'manifest': manifest,
        'sizes': {'original_canonical_bytes': original_size, 'projected_canonical_bytes': projected_size,
                  'saved_bytes': original_size-projected_size, 'within_manifest_32_mib': projected_size<=32*1024*1024},
        'removed_audit': removed, 'content_gaps': gaps,
        'preparation_blockers': copy.deepcopy(body.get('blockers', [])),
        'archive_built': False, 'recordings_processed': False,
        'operational_export_available': False, 'approval_granted': False,
        'meaning': 'Manifesto compacto derivado para futura montagem. Não completa textos, gravações ou homologação. A preparação integral e os hashes dos campos retirados preservam a auditoria na biblioteca.'}
    return {'key': digest(value), 'sha256': digest(value), 'distribution': value}


def verify_projection(preparation, projected):
    expected, _ = project(preparation['preparation']['manifest_draft'])
    if digest(preparation['preparation']) != preparation.get('sha256') or expected != projected:
        raise ConfigurationError('Projeção altera dados operacionais ou não pertence à preparação')
    return True
