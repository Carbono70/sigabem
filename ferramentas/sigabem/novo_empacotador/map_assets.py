"""Frozen original cover bytes and structural checks; no image transformation."""
import copy
import hashlib
import os
from pathlib import Path
import re
import struct
import tempfile
import zlib
from .config import ConfigurationError, digest
from .package_preparation import asset_requirements

FORMAT = 'sigabem.map-assets/1'
MAX_BYTES = 32*1024*1024


def sha(data): return hashlib.sha256(data).hexdigest()


def blob_path(root, checksum):
    if not isinstance(checksum, str) or not re.fullmatch(r'[a-f0-9]{64}', checksum):
        raise ConfigurationError('Hash de ativo inválido')
    folder = (Path(root)/'asset_blobs').resolve()
    if not folder.is_relative_to(Path(root).resolve()): raise ConfigurationError('Biblioteca de ativos fora do espaço local')
    path = (folder/checksum).resolve()
    if not path.is_relative_to(folder): raise ConfigurationError('Ativo fora da biblioteca local')
    return path


def read_blob(root, checksum, expected_size):
    path = blob_path(root, checksum)
    with path.open('rb') as stream: data = stream.read(MAX_BYTES+1)
    if len(data) != expected_size or len(data) > MAX_BYTES or sha(data) != checksum:
        raise ConfigurationError('Ativo local difere do hash/tamanho congelado')
    return data


def freeze_blob(root, data):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES: raise ConfigurationError('Ativo fora do limite local de 32 MiB')
    checksum = sha(data); path = blob_path(root, checksum); path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if read_blob(root, checksum, len(data)) != data: raise ConfigurationError('Conflito no ativo local')
        return checksum
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.'+checksum+'.', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name); stream.write(data); stream.flush(); os.fsync(stream.fileno())
        try: os.link(temporary, path)
        except FileExistsError:
            if read_blob(root, checksum, len(data)) != data: raise ConfigurationError('Conflito no ativo local')
    finally:
        if temporary is not None:
            try: temporary.unlink()
            except FileNotFoundError: pass
    return checksum


def dimensions(data, mime):
    if mime == 'image/png':
        if data[:8] != b'\x89PNG\r\n\x1a\n': raise ConfigurationError('Assinatura PNG inválida')
        offset = 8; size = None; image = False; end = False
        while offset+12 <= len(data):
            length = struct.unpack_from('>I', data, offset)[0]
            if length > len(data)-offset-12: raise ConfigurationError('Bloco PNG truncado')
            kind = data[offset+4:offset+8]; payload = data[offset+8:offset+8+length]
            if zlib.crc32(kind+payload) & 0xffffffff != struct.unpack_from('>I', data, offset+8+length)[0]: raise ConfigurationError('CRC PNG inválido')
            if offset == 8:
                if kind != b'IHDR' or length != 13: raise ConfigurationError('Cabeçalho PNG inválido')
                size = struct.unpack_from('>II', payload)
            if kind == b'IDAT': image = True
            offset += length+12
            if kind == b'IEND':
                if length or offset != len(data): raise ConfigurationError('Final PNG inválido')
                end = True; break
        if not size or not all(size) or not image or not end: raise ConfigurationError('Imagem PNG incompleta')
        return size
    if mime == 'image/jpeg':
        if len(data) < 12 or data[:2] != b'\xff\xd8' or data[-2:] != b'\xff\xd9': raise ConfigurationError('Assinatura JPEG inválida')
        offset = 2; size = None
        while offset < len(data)-2:
            if data[offset] != 255: raise ConfigurationError('Marcador JPEG inválido')
            while offset < len(data) and data[offset] == 255: offset += 1
            if offset >= len(data): break
            marker = data[offset]; offset += 1
            if marker == 0: raise ConfigurationError('Marcador JPEG inválido')
            if marker == 217: break
            if marker == 1 or 208 <= marker <= 215: continue
            if offset+2 > len(data): raise ConfigurationError('JPEG truncado')
            length = struct.unpack_from('>H', data, offset)[0]
            if length < 2 or offset+length > len(data): raise ConfigurationError('Bloco JPEG truncado')
            if marker in (192, 193, 194):
                if length < 8: raise ConfigurationError('Cabeçalho JPEG inválido')
                height, width = struct.unpack_from('>HH', data, offset+3); size = (width, height)
            if marker == 218:
                if size and all(size): return size
                break
            offset += length
        raise ConfigurationError('JPEG sem dimensões verificáveis')
    raise ConfigurationError('MIME de imagem não suportado')


def compose(snapshot, adaptation_record, entries, root):
    requirements = asset_requirements(snapshot)
    if len(entries) != len(requirements['required']): raise ConfigurationError('Conjunto de ativos não cobre as referências do mapa')
    issues = [copy.deepcopy(row) for row in requirements['issues'] if row['code'] != 'cover_bytes_not_frozen']
    records = {row['id']: row for row in snapshot.get('editor_records', []) if not row.get('deleted')}
    normalized = []; photo_descriptor = None
    for source, entry in zip(requirements['required'], entries):
        base = {key: source[key] for key in ('role','photo_id','media_hash','mime','declared_bytes','source_sha256')}
        if any(entry.get(key) != value for key, value in base.items()): raise ConfigurationError('Ativo não pertence à referência congelada')
        value = copy.deepcopy(base)
        if entry.get('status') == 'unavailable':
            if entry.get('error') not in ('editor_source_unavailable','source_media_unavailable'): raise ConfigurationError('Erro de captura de ativo inválido')
            value.update(status='unavailable', error=entry['error'], bytes_verified=False, descriptor=None)
            detail = entry.get('error_detail')
            if detail is not None and (not isinstance(detail,str) or len(detail)>500): raise ConfigurationError('Detalhe de captura inválido')
            value['error_detail'] = detail
            issues.append({'code':entry['error'],'photo_id':source['photo_id']})
        elif entry.get('status') == 'copied_verified':
            data = read_blob(root, source['media_hash'], source['declared_bytes'])
            value.update(status='copied_verified', bytes_verified=True, descriptor=None, blob_sha256=sha(data), bytes=len(data))
            try:
                width, height = dimensions(data, source['mime']); value['dimensions'] = {'width':width,'height':height}
                photo = records[source['photo_id']]['data']
                caption = next((photo[key] for key in ('alt_text','alt','caption') if isinstance(photo.get(key),str) and photo[key].strip()), None)
                if not caption or len(caption) > 2000: issues.append({'code':'cover_alt_text_missing_or_invalid','photo_id':source['photo_id']})
                if source['mime'] != 'image/jpeg' or (width,height) != (1600,900) or len(data) > 2*1024*1024:
                    issues.append({'code':'cover_app_format_not_ready','photo_id':source['photo_id']})
                elif caption and len(caption) <= 2000:
                    descriptor={'path':'assets/map-photo.jpg','mime_type':'image/jpeg','bytes':len(data),'sha256':sha(data),'width':width,'height':height,'alt':caption}
                    value['descriptor'] = descriptor
                    if len(entries) == 1: photo_descriptor = descriptor
            except ConfigurationError:
                issues.append({'code':'cover_image_structure_invalid','photo_id':source['photo_id']})
            normalized.append(value)
            continue
        else: raise ConfigurationError('Estado do ativo inválido')
        normalized.append(value)
    return {'format':FORMAT,'method_version':'map-assets/1','adaptation_key':adaptation_record['key'],
        'adaptation_sha256':adaptation_record['sha256'],'snapshot_sha256':digest(snapshot),
        'requirements_sha256':digest(requirements),'entries':normalized,'issues':issues,
        'status':'ready' if not issues else 'blocked',
        'all_referenced_bytes_verified':all(row['bytes_verified'] for row in normalized) and not any(i['code'] in ('cover_photo_missing','cover_media_inventory_missing','conflicting_cover_photo_sources') for i in issues),
        'map_media':{'schema_version':1,'photo':photo_descriptor} if photo_descriptor and not issues else None,
        'operational':False,'approval_granted':False,'publication_performed':False,
        'meaning':'Bytes originais congelados e conferidos; leitura estrutural não é aprovação visual ou física.'}
