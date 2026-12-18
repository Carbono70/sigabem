"""Immutable local WAV originals with identity and fresh byte verification."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import struct
import tempfile

from .config import ConfigurationError, canonical, digest
from .model_inventory import CHUNK_BYTES, _signature
from .recording_identity import _require, _sha256, _verified

CONTRACT = 'sigabem.recording-library/1'
MAX_METADATA_BYTES = 1024 * 1024


def _wave_info(path):
    """Inspect RIFF structure/PCM facts without loading sample data in RAM."""
    length = path.stat().st_size
    with path.open('rb') as stream:
        head = stream.read(12)
        _require(len(head) == 12 and head[:4] == b'RIFF' and head[8:] == b'WAVE',
                 'Gravação exige WAV RIFF, não MP3 ou arquivo arbitrário')
        _require(struct.unpack_from('<I', head, 4)[0] + 8 == length, 'Tamanho RIFF divergente')
        fmt = None
        data_bytes = None
        while stream.tell() < length:
            header = stream.read(8)
            _require(len(header) == 8, 'Bloco WAV truncado')
            kind, size = struct.unpack('<4sI', header)
            end = stream.tell() + size
            _require(end + (size % 2) <= length, 'Conteúdo WAV truncado')
            if kind == b'fmt ':
                _require(fmt is None and 16 <= size <= 65536, 'Formato WAV inválido ou duplicado')
                code, channels, rate, byte_rate, align, bits = struct.unpack('<HHIIHH', stream.read(16))
                sample = {(1, 16): 'pcm_s16le', (1, 24): 'pcm_s24le', (3, 32): 'pcm_f32le'}.get((code, bits))
                _require(sample is not None and channels > 0 and rate > 0
                         and align == channels * (bits // 8) and byte_rate == rate * align,
                         'Parâmetros PCM inconsistentes ou não suportados')
                fmt = {'container': 'wav', 'sample_rate_hz': rate, 'channels': channels, 'sample_format': sample}
            elif kind == b'data':
                _require(data_bytes is None and size > 0, 'Amostras WAV vazias ou duplicadas')
                data_bytes = size
            stream.seek(end + (size % 2))
        _require(fmt is not None and data_bytes is not None and data_bytes % align == 0,
                 'WAV sem formato/amostras completos')
    frames = data_bytes // align
    return {'pcm_format': fmt, 'frames': frames, 'duration_seconds': frames / fmt['sample_rate_hz']}


def _file_hash(path):
    checksum = hashlib.sha256()
    count = 0
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        while chunk := stream.read(CHUNK_BYTES):
            checksum.update(chunk)
            count += len(chunk)
        _require(_signature(before) == _signature(os.fstat(stream.fileno())) == _signature(path.stat())
                 and count == before.st_size, 'Gravação mudou durante a conferência')
    return checksum.hexdigest(), count


def _containment_path(path):
    """Compare resolved Windows aliases without changing the operational path."""
    if isinstance(path, PureWindowsPath):
        value = str(path)
        slash = chr(92)
        prefix = slash * 2 + '?' + slash
        if value.startswith(prefix + 'UNC' + slash):
            value = slash * 2 + value[8:]
        elif (value.startswith(prefix) and len(value) >= 7
              and value[4].isalpha() and value[5:7] == ':' + slash):
            value = value[4:]
        return PureWindowsPath(value)
    return path


class RecordingLibrary:
    def __init__(self, root):
        # Construction/read misses do not create a directory or alter the library.
        self.root = Path(root).resolve()

    def _under(self, *parts):
        path = self.root.joinpath(*parts).resolve()
        _require(_containment_path(path).is_relative_to(_containment_path(self.root)),
                 'Arquivo fora da biblioteca de gravações')
        return path

    def _record_path(self, identity_key, record_key):
        _sha256(identity_key, 'identity_key')
        _sha256(record_key, 'record_key')
        return self._under('records', identity_key, record_key + '.json')

    @staticmethod
    def _install(temporary, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(temporary, destination)  # Atomic creation, never overwrite history.
        except FileExistsError:
            pass

    def store(self, identity, source):
        """Copy an original WAV; identical input is idempotent, variants coexist."""
        identity = _verified(identity)
        staged = None
        try:
            staging = self._under('staging')
            staging.mkdir(parents=True, exist_ok=True)
            source = Path(source)
            checksum = hashlib.sha256()
            count = 0
            with source.open('rb') as incoming, tempfile.NamedTemporaryFile(dir=staging, suffix='.wav', delete=False) as outgoing:
                staged = Path(outgoing.name)
                before = os.fstat(incoming.fileno())
                while chunk := incoming.read(CHUNK_BYTES):
                    outgoing.write(chunk)
                    checksum.update(chunk)
                    count += len(chunk)
                _require(_signature(before) == _signature(os.fstat(incoming.fileno())) == _signature(source.stat())
                         and count == before.st_size, 'Gravação de origem mudou durante a cópia')
                outgoing.flush()
                os.fsync(outgoing.fileno())
            wave = _wave_info(staged)
            _require(wave['pcm_format'] == identity['specification']['pcm_format'],
                     'Formato real da gravação difere da identidade solicitada')
            file_sha = checksum.hexdigest()
            blob = self._under('blobs', file_sha + '.wav')
            self._install(staged, blob)
            _require(_file_hash(blob) == (file_sha, count), 'Gravação existente corrompida; não será substituída')
            body = {'contract': CONTRACT, 'identity': identity, 'file_sha256': file_sha,
                    'bytes': count, 'wave': wave, 'reviewed': False}
            record = {'key': digest(body), **body}
            encoded = canonical(record).encode('utf-8')
            _require(len(encoded) <= MAX_METADATA_BYTES, 'Metadados da gravação excedem 1 MiB')
            record_path = self._record_path(identity['key'], record['key'])
            staged.unlink()
            staged = None
            with tempfile.NamedTemporaryFile(dir=staging, suffix='.json', delete=False) as stream:
                staged = Path(stream.name)
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            self._install(staged, record_path)
            actual = self.get(identity, record['key'])
            _require(actual == record, 'Conflito no registro imutável da gravação')
            return actual
        except (OSError, ValueError, RuntimeError, struct.error) as error:
            if isinstance(error, ConfigurationError):
                raise
            raise ConfigurationError('Não foi possível armazenar a gravação: ' + str(error)) from error
        finally:
            if staged is not None:
                try:
                    staged.unlink()
                except FileNotFoundError:
                    pass

    def get(self, identity, record_key=None):
        """Fresh integrity check. Multiple originals require an explicit choice.

        Returns metadata only: the future consumer must keep byte verification
        coupled to playback/export. A path lookup is not an acoustic review.
        """
        identity = _verified(identity)
        try:
            if record_key is None:
                folder = self._under('records', identity['key'])
                candidates = sorted(folder.glob('*.json')) if folder.exists() else []
                if not candidates:
                    return None
                _require(len(candidates) == 1, 'Há várias gravações para esta identidade; selecione um registro exato')
                record_key = candidates[0].stem
            path = self._record_path(identity['key'], record_key)
            with path.open('rb') as stream:
                raw = stream.read(MAX_METADATA_BYTES + 1)
            _require(len(raw) <= MAX_METADATA_BYTES, 'Metadados da gravação excedem 1 MiB')
            record = json.loads(raw)
            fields = {'key', 'contract', 'identity', 'file_sha256', 'bytes', 'wave', 'reviewed'}
            _require(isinstance(record, dict) and set(record) == fields and record['contract'] == CONTRACT,
                     'Contrato de biblioteca de gravações inválido')
            _require(record['key'] == record_key and digest({k: v for k, v in record.items() if k != 'key'}) == record_key,
                     'Metadados da gravação divergentes do registro')
            _require(_verified(record['identity']) == identity, 'Gravação não corresponde à identidade solicitada')
            _sha256(record['file_sha256'], 'file_sha256')
            _require(type(record['bytes']) is int and record['bytes'] > 0 and record['reviewed'] is False,
                     'Registro de gravação inválido; aprovação de escuta é separada')
            blob = self._under('blobs', record['file_sha256'] + '.wav')
            before = blob.stat()
            _require(_file_hash(blob) == (record['file_sha256'], record['bytes']), 'Integridade da gravação divergente')
            wave = _wave_info(blob)
            _require(_signature(before) == _signature(blob.stat()),
                     'Gravação mudou durante a conferência de formato/duração')
            _require(wave == record['wave'] and wave['pcm_format'] == identity['specification']['pcm_format'],
                     'Formato/duração da gravação divergentes')
            return record
        except (OSError, ValueError, RuntimeError, struct.error) as error:
            if isinstance(error, ConfigurationError):
                raise
            raise ConfigurationError('Não foi possível conferir a gravação: ' + str(error)) from error


    def copy_verified(self, identity, record_key, destination):
        """Freeze verified bytes into a new caller-owned file outside this library."""
        record=self.get(identity,record_key)
        destination=Path(destination).resolve()
        _require(not _containment_path(destination).is_relative_to(_containment_path(self.root)),
                 'Copy destination must be outside the original library')
        blob=self._under('blobs',record['file_sha256']+'.wav')
        created=False
        try:
            with blob.open('rb') as source, destination.open('xb') as target:
                created=True
                while chunk:=source.read(CHUNK_BYTES):target.write(chunk)
                target.flush();os.fsync(target.fileno())
            _require(_file_hash(destination)==(record['file_sha256'],record['bytes']),
                     'Original recording changed during verified copy')
            _require(_wave_info(destination)==record['wave'],'Copied WAV facts differ from record')
            return record
        except Exception:
            if created:destination.unlink(missing_ok=True)
            raise
