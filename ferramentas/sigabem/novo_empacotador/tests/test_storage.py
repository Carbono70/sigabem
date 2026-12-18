"""Failure injection and concurrent immutable publication in temporary libraries."""
import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import digest
from novo_empacotador.workspace import Workspace, Conflict


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.w = Workspace(self.temp.name)
        self.key = 'a' * 32
        self.record = {'key': self.key, 'id': 'synthetic', 'revision': 1,
                       'name': 'Revisão sintética', 'sha256': digest('synthetic')}
        self.path = self.w._path('maps', self.key)

    def tearDown(self):
        self.temp.cleanup()

    def test_serialization_failure_does_not_create_a_final_file(self):
        with self.assertRaises(ValueError):
            self.w._write('maps', self.key, {**self.record, 'invalid': float('nan')})
        self.assertFalse(self.path.exists())
        self.assertEqual(self.w.catalogue()['issues'], [])

    def test_sync_failure_does_not_publish_and_allows_retry(self):
        with patch('os.fsync', side_effect=OSError('Synthetic sync failure')):
            with self.assertRaises(OSError):
                self.w._write('maps', self.key, self.record)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])
        self.assertEqual(self.w._write('maps', self.key, self.record), self.record)

    def test_partial_temporary_write_does_not_publish_and_allows_retry(self):
        original_temporary_file = tempfile.NamedTemporaryFile
        def temporary_file(*args, **kwargs):
            stream = original_temporary_file(*args, **kwargs)
            write = stream.write
            def partial_write(text):
                write(text[:len(text)//2])
                stream.flush()
                raise OSError('Synthetic disk-full failure after partial write')
            stream.write = partial_write
            return stream
        with patch('tempfile.NamedTemporaryFile', side_effect=temporary_file):
            with self.assertRaises(OSError):
                self.w._write('maps', self.key, self.record)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])
        self.assertEqual(self.w._write('maps', self.key, self.record), self.record)

    def test_publish_failure_does_not_create_a_final_file(self):
        with patch('os.link', side_effect=OSError('Synthetic publication failure')):
            with self.assertRaises(OSError):
                self.w._write('maps', self.key, self.record)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_only_complete_synced_json_is_visible_at_publication(self):
        original_link = os.link
        def publish(source, destination):
            self.assertFalse(self.path.exists())
            self.assertEqual(json.loads(Path(source).read_text(encoding='utf-8')), self.record)
            self.assertEqual(Path(source).parent, self.path.parent)
            self.assertTrue(sync.called)
            return original_link(source, destination)
        with patch('os.fsync', wraps=os.fsync) as sync, patch('os.link', side_effect=publish) as link:
            self.w._write('maps', self.key, self.record)
        self.assertEqual(link.call_count, 1)
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')), self.record)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_existing_revision_is_never_overwritten(self):
        self.w._write('maps', self.key, self.record)
        original = self.path.read_bytes()
        with self.assertRaises(Conflict):
            self.w._write('maps', self.key, {**self.record, 'name': 'Different'})
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.w._write('maps', self.key, self.record), self.record)

    def race(self, names):
        original_link = os.link
        barrier = threading.Barrier(2)
        def publish(source, destination):
            barrier.wait(timeout=5)
            return original_link(source, destination)
        def write(name):
            workspace = Workspace(self.temp.name)
            try:
                workspace._write('maps', self.key, {**self.record, 'name': name})
                return 'saved'
            except Conflict:
                return 'conflict'
        with patch('os.link', side_effect=publish), ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(write, names))

    def test_two_workspaces_racing_publish_exactly_one_immutable_revision(self):
        outcomes = self.race(('First', 'Second'))
        self.assertCountEqual(outcomes, ['saved', 'conflict'])
        self.assertIn(self.w.read('maps', self.key)['name'], ('First', 'Second'))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_two_workspaces_racing_with_same_content_are_idempotent(self):
        self.assertEqual(self.race(('Same', 'Same')), ['saved', 'saved'])
        self.assertEqual(self.w.read('maps', self.key)['name'], 'Same')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_orphan_temporary_file_is_not_a_library_revision(self):
        (self.path.parent / '.interrupted.tmp').write_text('{', encoding='utf-8')
        self.w._write('maps', self.key, self.record)
        self.assertEqual(len(self.w.catalogue()['maps']), 1)
        self.assertEqual(self.w.catalogue()['issues'], [])


if __name__ == '__main__':
    unittest.main()
