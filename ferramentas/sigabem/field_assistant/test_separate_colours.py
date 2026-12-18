"""Verify separate colour answers survive the real receiver; synthetic temp data only."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'video_tatil'))
from mission_exchange import pack, unpack, encode, decode
from tatil.missions import MissionStore


class SeparateColours(unittest.TestCase):
    def test_receiver_preserves_independent_and_legacy_colours(self):
        folder = ROOT / 'field_assistant'
        manifest, files = unpack((folder / 'results-20261106/result-01.zip').read_bytes())
        original = decode(files['results.json'])
        for alert, directional in [('vermelho', 'misturados'), ('misturados', 'azul claro personalizado')]:
            with self.subTest(alert=alert, directional=directional), tempfile.TemporaryDirectory() as temp:
                data = copy.deepcopy(original)
                execution = data['executions'][0]
                execution['answers'].update(colour='bege antigo', alert_colour=alert, directional_colour=directional)
                archive = pack(manifest['project_id'], 'results', 'tactile',
                               {**files, 'results.json': encode(data)}, module_version=2)
                store = MissionStore(Path(temp))
                store.import_bundle((folder / 'fixtures-20261106/missions-20-v2.zip').read_bytes(), False)
                self.assertEqual(store.receive(archive, False)['new'], 1)
                saved = store.detail('execution', execution['id'])['evidence']['answers']
                self.assertEqual(saved['alert_colour'], alert)
                self.assertEqual(saved['directional_colour'], directional)
                self.assertEqual(saved['colour'], 'bege antigo')
                self.assertEqual(store.receive(archive, False)['duplicates'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
