"""Local library with tiny synthetic PCM fixtures; no speech engine involved."""
import copy
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.recording_identity import recording_identity
from novo_empacotador.recording_library import RecordingLibrary


def pcm(sample=10):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(24000)
        writer.writeframes(struct.pack('<h', sample) * 240)
    return stream.getvalue()


class RecordingLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.root = self.folder / 'library'
        self.library = RecordingLibrary(self.root)
        self.source = self.folder / 'source.wav'
        self.source.write_bytes(pcm())
        self.audio = dict(engine='synthetic', voice='fixture', provider_voice_id='fixture',
            model_revision='fixture/1', speed=1, steps=10, seed=42, dictionary=[], numbers_to_words=False)
        self.identity = self.make_identity()

    def make_identity(self, **format_changes):
        pcm_format = dict(container='wav', sample_rate_hz=24000, channels=1, sample_format='pcm_s16le')
        pcm_format.update(format_changes)
        return recording_identity('Texto fictício.', 'Texto fictício.', self.audio,
            model_inventory={'fixture.bin': 'a' * 64}, normalizer_revision='fixture/1',
            renderer_fingerprint='b' * 64,
            pcm_format=pcm_format)

    def blob(self, record):
        return self.root / 'blobs' / (record['file_sha256'] + '.wav')

    def metadata(self, record):
        return self.root / 'records' / self.identity['key'] / (record['key'] + '.json')

    def test_store_reopen_and_idempotent_reuse_preserve_source_and_review(self):
        identity = copy.deepcopy(self.identity)
        source = self.source.read_bytes()
        record = self.library.store(self.identity, self.source)
        self.assertEqual(self.source.read_bytes(), source)
        self.assertEqual(self.identity, identity)
        self.assertEqual(self.blob(record).read_bytes(), source)
        self.assertEqual(RecordingLibrary(self.root).get(identity), record)
        self.assertEqual(self.library.store(identity, self.source), record)
        self.assertEqual(len(list((self.root / 'blobs').glob('*.wav'))), 1)
        self.assertEqual(len(list((self.root / 'records').rglob('*.json'))), 1)
        self.assertEqual(record['wave']['frames'], 240)
        self.assertEqual(record['wave']['duration_seconds'], .01)
        self.assertIs(record['reviewed'], False)

    def test_missing_identity_is_a_read_only_miss_and_changed_voice_does_not_reuse(self):
        self.assertIsNone(self.library.get(self.identity))
        self.assertFalse(self.root.exists())
        original = self.library.store(self.identity, self.source)
        self.audio['voice'] = 'other-fixture'
        self.assertIsNone(self.library.get(self.make_identity()))
        self.assertEqual(self.library.get(self.identity), original)

    def test_changed_sample_bytes_are_rejected_even_if_wav_structure_remains_valid(self):
        record = self.library.store(self.identity, self.source)
        path = self.blob(record)
        original = path.read_bytes()
        damaged = bytearray(original); damaged[-1] ^= 1; path.write_bytes(damaged)
        with self.assertRaisesRegex(ConfigurationError, 'Integridade'):
            self.library.get(self.identity)
        with self.assertRaisesRegex(ConfigurationError, 'corrompida'):
            self.library.store(self.identity, self.source)
        self.assertEqual(path.read_bytes(), damaged)
        self.assertEqual(self.source.read_bytes(), original)

    def test_metadata_tampering_or_missing_blob_is_an_error_not_a_cache_miss(self):
        record = self.library.store(self.identity, self.source)
        meta = self.metadata(record)
        data = json.loads(meta.read_text(encoding='utf-8')); data['reviewed'] = True
        meta.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ConfigurationError): self.library.get(self.identity)
        meta.write_text(json.dumps(record), encoding='utf-8')
        self.blob(record).unlink()
        with self.assertRaises(ConfigurationError): self.library.get(self.identity)

    def test_file_change_between_hash_and_format_check_is_rejected(self):
        from novo_empacotador import recording_library as module
        record = self.library.store(self.identity, self.source)
        inspect = module._wave_info
        def change_after_inspection(path):
            info = inspect(path)
            timestamp = path.stat().st_mtime_ns
            data = bytearray(path.read_bytes()); data[-1] ^= 1; path.write_bytes(data)
            os.utime(path, ns=(timestamp, timestamp + 1000000000))
            return info
        with patch.object(module, '_wave_info', side_effect=change_after_inspection):
            with self.assertRaisesRegex(ConfigurationError, 'mudou durante'):
                self.library.get(self.identity, record['key'])
    def test_regenerated_variants_preserve_history_and_require_exact_selection(self):
        first = self.library.store(self.identity, self.source)
        self.source.write_bytes(pcm(20))
        second = self.library.store(self.identity, self.source)
        self.assertNotEqual(first['key'], second['key'])
        with self.assertRaisesRegex(ConfigurationError, 'várias gravações'):
            self.library.get(self.identity)
        self.assertEqual(self.library.get(self.identity, first['key']), first)
        self.assertEqual(self.library.get(self.identity, second['key']), second)
        self.assertIs(second['reviewed'], False)

    def test_non_wav_empty_truncated_or_wrong_format_cannot_create_records(self):
        for payload in (b'not a recording', pcm()[:-1], pcm()[:40], b'RIFF\x04\x00\x00\x00WAVE'):
            self.source.write_bytes(payload)
            with self.assertRaises(ConfigurationError): self.library.store(self.identity, self.source)
        wrong = bytearray(pcm()); struct.pack_into('<I', wrong, 24, 48000); struct.pack_into('<I', wrong, 28, 96000)
        self.source.write_bytes(wrong)
        with self.assertRaisesRegex(ConfigurationError, 'Formato real'):
            self.library.store(self.identity, self.source)
        self.assertFalse((self.root / 'records').exists())
        self.assertEqual(list((self.root / 'staging').iterdir()), [])

    def test_invalid_keys_or_identity_never_access_arbitrary_records(self):
        for key in ('../outside', 'A' * 64, ''):
            with self.assertRaises(ConfigurationError): self.library.get(self.identity, key)
        altered = copy.deepcopy(self.identity); altered['specification']['text'] = 'Alterado'
        with self.assertRaises(ConfigurationError): self.library.store(altered, self.source)
        self.assertFalse(self.root.exists())

    def test_pcm24_padding_and_float32_are_measured_without_conversion(self):
        for sample_format, code, bits, payload in (
                ('pcm_s24le', 1, 24, b'\x01\x00\x00' * 3),
                ('pcm_f32le', 3, 32, struct.pack('<f', .1) * 3)):
            align = bits // 8
            fmt = struct.pack('<HHIIHH', code, 1, 24000, 24000 * align, align, bits)
            chunks = b'fmt ' + struct.pack('<I', 16) + fmt + b'data' + struct.pack('<I', len(payload)) + payload
            if len(payload) % 2: chunks += b'\x00'
            data = b'RIFF' + struct.pack('<I', len(chunks) + 4) + b'WAVE' + chunks
            self.source.write_bytes(data)
            identity = self.make_identity(sample_format=sample_format)
            record = self.library.store(identity, self.source)
            self.assertEqual(record['wave']['frames'], 3)
            self.assertEqual(record['wave']['pcm_format']['sample_format'], sample_format)
            self.assertEqual(self.blob(record).read_bytes(), data)

    def test_interrupted_metadata_install_never_publishes_incomplete_record(self):
        install = self.library._install
        def fail_metadata(temporary, destination):
            if destination.suffix == '.json': raise OSError('synthetic interruption')
            return install(temporary, destination)
        with patch.object(self.library, '_install', side_effect=fail_metadata):
            with self.assertRaises(ConfigurationError): self.library.store(self.identity, self.source)
        self.assertIsNone(self.library.get(self.identity))
        self.assertEqual(list((self.root / 'staging').iterdir()), [])
        # A complete orphan blob is safe to validate/reuse on an explicit retry.
        self.assertIsNotNone(self.library.store(self.identity, self.source))

    def test_concurrent_identical_stores_publish_one_complete_record(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: self.library.store(self.identity, self.source), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.library.get(self.identity), results[0])
        self.assertEqual(list((self.root / 'staging').iterdir()), [])


    def test_resolved_windows_aliases_compare_equally(self):
        from pathlib import PureWindowsPath
        from novo_empacotador.recording_library import _containment_path
        slash = chr(92); prefix = slash * 2 + '?' + slash
        normal = PureWindowsPath('C:/test/library')
        extended = PureWindowsPath(prefix + str(normal))
        self.assertEqual(_containment_path(normal), _containment_path(extended))
        unc = PureWindowsPath(slash * 2 + 'server/share/library')
        extended_unc = PureWindowsPath(prefix + 'UNC' + slash + str(unc)[2:])
        self.assertEqual(_containment_path(unc), _containment_path(extended_unc))
        outside = PureWindowsPath(prefix + 'C:/test/library-other/file')
        self.assertFalse(_containment_path(outside).is_relative_to(_containment_path(normal)))

    def test_path_outside_library_remains_rejected(self):
        with self.assertRaises(ConfigurationError):
            self.library._under('..', 'outside')

    def test_unknown_device_namespace_is_not_normalized_into_library(self):
        from pathlib import PureWindowsPath
        from novo_empacotador.recording_library import _containment_path
        slash = chr(92); prefix = slash * 2 + '?' + slash
        unknown = PureWindowsPath(prefix + 'GLOBALROOT/Device/Volume/test/library')
        self.assertEqual(_containment_path(unknown), unknown)
        self.assertFalse(_containment_path(unknown).is_relative_to(PureWindowsPath('C:/test/library')))

    @unittest.skipUnless(__import__('os').name == 'nt', 'Windows resolved path alias')
    def test_containment_accepts_extended_alias_without_changing_operational_path(self):
        slash = chr(92); prefix = slash * 2 + '?' + slash
        resolved = Path(prefix + str(self.root / 'staging'))
        with patch.object(Path, 'resolve', return_value=resolved):
            self.assertEqual(self.library._under('staging'), resolved)


    @unittest.skipUnless(__import__('os').name == 'nt', 'Windows resolved path alias')
    def test_verified_copy_rejects_extended_alias_inside_original_library(self):
        slash = chr(92); prefix = slash * 2 + '?' + slash
        destination = Path(prefix + str(self.root / 'forbidden-copy.wav'))
        with patch.object(self.library, 'get', return_value={}):
            with patch.object(Path, 'resolve', return_value=destination):
                with self.assertRaises(ConfigurationError):
                    self.library.copy_verified(self.identity, 'synthetic', destination)


if __name__ == '__main__': unittest.main()
