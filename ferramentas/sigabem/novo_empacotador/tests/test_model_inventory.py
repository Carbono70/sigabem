"""Byte verification of model fixtures; never imports a synthesis engine."""
import copy
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.model_inventory import inventory_files, verify_inventory, CHUNK_BYTES
from novo_empacotador.recording_identity import recording_identity, compatible


class ModelInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'models').mkdir()
        self.folder = self.root / 'models'
        (self.folder / 'config.json').write_bytes(b'{"synthetic":1}')
        (self.folder / 'weights.bin').write_bytes(b'synthetic weights')
        self.names = ['weights.bin', 'config.json']

    def test_exact_hashes_and_no_changes_to_inputs_or_files(self):
        before = {name: (self.folder / name).read_bytes() for name in self.names}
        names = list(self.names)
        actual = inventory_files(self.folder, self.names)
        self.assertEqual(actual, {name: hashlib.sha256(data).hexdigest() for name, data in before.items()})
        expected = copy.deepcopy(actual)
        self.assertEqual(verify_inventory(self.folder, actual), expected)
        self.assertEqual(actual, expected)
        self.assertEqual(self.names, names)
        self.assertEqual(before, {name: (self.folder / name).read_bytes() for name in self.names})

    def test_same_name_size_and_restored_timestamp_still_detect_changed_bytes(self):
        expected = inventory_files(self.folder, self.names)
        path = self.folder / 'weights.bin'
        old = path.stat()
        path.write_bytes(b'Synthetic weights')
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
        with self.assertRaisesRegex(ConfigurationError, 'Modelo divergente.*weights.bin'):
            verify_inventory(self.folder, expected)
        self.assertNotEqual(inventory_files(self.folder, self.names), expected)

    def test_missing_file_directory_or_unreadable_file_cannot_pass(self):
        expected = inventory_files(self.folder, self.names)
        (self.folder / 'weights.bin').unlink()
        with self.assertRaises(ConfigurationError):
            verify_inventory(self.folder, expected)
        with self.assertRaises(ConfigurationError):
            inventory_files(self.folder, ['.'])
        with self.assertRaises(ConfigurationError):
            inventory_files(self.root / 'missing-model', ['model.bin'])
        with patch('pathlib.Path.open', side_effect=PermissionError('synthetic denial')):
            with self.assertRaises(ConfigurationError):
                inventory_files(self.folder, ['config.json'])

    def test_large_file_is_read_in_bounded_chunks(self):
        path = self.folder / 'large.bin'
        path.write_bytes(b'x' * (CHUNK_BYTES * 2 + 31))
        original_open = Path.open
        sizes = []
        class Reader:
            def __init__(self, stream): self.stream = stream
            def __enter__(self): return self
            def __exit__(self, *args): self.stream.close()
            def fileno(self): return self.stream.fileno()
            def read(self, size=-1):
                sizes.append(size)
                return self.stream.read(size)
        def tracked_open(p, *args, **kwargs):
            return Reader(original_open(p, *args, **kwargs))
        with patch.object(Path, 'open', tracked_open):
            actual = inventory_files(self.folder, ['large.bin'])
        self.assertEqual(actual['large.bin'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertGreater(len(sizes), 2)
        self.assertEqual(set(sizes), {CHUNK_BYTES})

    def test_modification_during_read_is_rejected(self):
        original_open = Path.open
        path = self.folder / 'weights.bin'
        class ChangingReader:
            def __init__(self, stream): self.stream = stream; self.changed = False
            def __enter__(self): return self
            def __exit__(self, *args): self.stream.close()
            def fileno(self): return self.stream.fileno()
            def read(self, size=-1):
                chunk = self.stream.read(size)
                if chunk and not self.changed:
                    self.changed = True
                    with original_open(path, 'ab') as writer: writer.write(b' changed')
                return chunk
        with patch.object(Path, 'open', lambda p, *args, **kw: ChangingReader(original_open(p, *args, **kw))):
            with self.assertRaisesRegex(ConfigurationError, 'durante a leitura'):
                inventory_files(self.folder, ['weights.bin'])

    def test_paths_and_pinned_hashes_are_explicit(self):
        for names in ([], ['../secret'], ['/absolute'], ['C:/model'], ['a\\b'],
                      ['weights.bin', 'WEIGHTS.bin'], ['weights.bin', 'weights.bin']):
            with self.subTest(names=names), self.assertRaises(ConfigurationError):
                inventory_files(self.folder, names)
        for expected in ({}, {'weights.bin': 'bad'}, {'weights.bin': 'A' * 64}):
            with self.assertRaises(ConfigurationError):
                verify_inventory(self.folder, expected)

    def test_resolved_path_outside_model_root_is_rejected(self):
        target = self.root / 'outside.bin'; target.write_bytes(b'outside')
        original_resolve = Path.resolve
        def redirected(p, *args, **kwargs):
            if p == self.folder / 'linked.bin': return target
            return original_resolve(p, *args, **kwargs)
        # Exercise Windows junction/symlink containment without needing symlink privilege.
        with patch.object(Path, 'resolve', redirected):
            with self.assertRaisesRegex(ConfigurationError, 'fora da pasta'):
                inventory_files(self.folder, ['linked.bin'])

    def test_verified_bytes_feed_recording_identity_without_loading_engine(self):
        expected = inventory_files(self.folder, self.names)
        audio = dict(engine='synthetic', voice='synthetic', provider_voice_id='fixture',
            model_revision='fixture-v1', speed=1, steps=10, seed=42, dictionary=[], numbers_to_words=False)
        args = dict(normalizer_revision='fixture/1', renderer_fingerprint='c' * 64,
            pcm_format=dict(container='wav', sample_rate_hz=24000, channels=1, sample_format='pcm_s16le'))
        first = recording_identity('Texto.', 'Texto.', audio,
            model_inventory=verify_inventory(self.folder, expected), **args)
        again = recording_identity('Texto.', 'Texto.', audio,
            model_inventory=verify_inventory(self.folder, expected), **args)
        self.assertTrue(compatible(first, again))
        (self.folder / 'weights.bin').write_bytes(b'other synthetic weights')
        second = recording_identity('Texto.', 'Texto.', audio,
            model_inventory=inventory_files(self.folder, self.names), **args)
        self.assertFalse(compatible(first, second))
        with self.assertRaises(ConfigurationError):
            verify_inventory(self.folder, expected)


if __name__ == '__main__': unittest.main()
