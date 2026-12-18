import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from server import Hub


class PortTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = Path(self.temp.name)/'config.json'
        self.config.write_text(json.dumps({'data_root': self.temp.name}))
        self.hub = Hub(self.config)

    def tearDown(self):
        self.temp.cleanup()

    def test_occupied_port_is_replaced_and_remembered(self):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            port = occupied.getsockname()[1]
            self.hub.specs['editor'] = (port, *self.hub.specs['editor'][1:])
            self.hub.preferred_ports['editor'] = port
            self.hub.select_port('editor')
            selected = self.hub.specs['editor'][0]
            self.assertNotEqual(selected, port)
            self.assertEqual(Hub(self.config).specs['editor'][0], selected)
            self.assertEqual(occupied.getsockname()[1], port)

    def test_parallel_allocations_are_distinct(self):
        keys = ['editor', 'galeria', 'revisor', 'vistoria', 'artista', 'empacotador']
        with ThreadPoolExecutor() as pool:
            list(pool.map(self.hub.select_port, keys))
        ports = [self.hub.specs[key][0] for key in keys]
        self.assertEqual(len(ports), len(set(ports)))
        self.assertNotIn(8790, ports)

    def test_ready_service_is_reused(self):
        with patch.object(self.hub, 'status', return_value={'state': 'ready'}), \
                patch.object(self.hub, 'select_port') as select:
            self.assertEqual(self.hub.start('editor')['state'], 'ready')
            select.assert_not_called()

    def test_start_accepts_conflict_and_passes_selected_port(self):
        with patch.object(self.hub, 'status', side_effect=[{'state': 'occupied'}, {'state': 'ready'}]), \
                patch('server.subprocess.Popen') as spawn, patch('server.time.sleep'):
            spawn.return_value.poll.return_value = None
            result = self.hub.start('editor')
            self.assertEqual(result['state'], 'ready')
            command = spawn.call_args.args[0]
            self.assertEqual(command[-2:], ['--port', str(self.hub.specs['editor'][0])])

    def test_corrupt_cache_is_ignored(self):
        self.hub.port_file.parent.mkdir(parents=True)
        self.hub.port_file.write_text('{invalid')
        self.assertEqual(Hub(self.config).specs['editor'][0], 8765)


if __name__ == '__main__':
    unittest.main()
