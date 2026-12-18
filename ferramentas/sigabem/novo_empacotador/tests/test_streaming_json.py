"""Canonical compatibility and bounded transient memory for real-map storage."""
import hashlib
import json
import sys
import tracemalloc
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import canonical, digest


class StreamingDigestTests(unittest.TestCase):
    def test_hash_preserves_existing_canonical_bytes(self):
        examples = [None, True, 0, -0.0, 1.234e-20,
                    {'ç': ['ação', '😀', '\\"\n', False, None], 'a': {'z': 1}},
                    [{'index': n, 'reference': 'Siga até a bifurcação.' * 12}
                     for n in range(1000)]]
        for value in examples:
            with self.subTest(value_type=type(value).__name__):
                expected = hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()
                self.assertEqual(digest(value), expected)

    def test_invalid_nonfinite_values_still_fail(self):
        for number in (float('nan'), float('inf'), -float('inf')):
            with self.assertRaises(ValueError):
                digest({'nested': [number]})

    def test_large_collection_does_not_materialize_a_full_json_string(self):
        # Allocate input before measuring: this checks transient serialization,
        # not the unavoidable memory of the candidate object itself.
        value = [{'reference': 'orientação tátil ' * 100, 'index': i} for i in range(5000)]
        expected = hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()
        tracemalloc.start()
        try:
            actual = digest(value)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(actual, expected)
        self.assertLess(peak, 2 * 1024 * 1024)


if __name__ == '__main__':
    unittest.main()
