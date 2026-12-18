import os, subprocess, sys, tempfile, unittest
from pathlib import Path
import run

class IsolationTests(unittest.TestCase):
    def test_python_network_fence(self):
        with self.assertRaises(PermissionError):
            import socket
            with socket.socket() as connection:
                connection.connect(('203.0.113.1', 443))

    def test_node_network_fence(self):
        code = "try{require('node:net').connect(443,'203.0.113.1');process.exit(2)}catch(e){if(!e.message.includes('HOMOLOGADOR'))throw e}"
        result = subprocess.run(['node', '-e', code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_credentials_not_inherited(self):
        with tempfile.TemporaryDirectory() as d:
            original = os.environ.get('HOMOLOGADOR_SECRET_TEST')
            os.environ['HOMOLOGADOR_SECRET_TEST'] = 'sensitive-fixture'
            try:
                env = run.environment(Path(d))
                self.assertNotIn('HOMOLOGADOR_SECRET_TEST', env)
                self.assertEqual(env['SUPABASE_URL'], 'https://homologador.invalid')
            finally:
                if original is None: os.environ.pop('HOMOLOGADOR_SECRET_TEST', None)
                else: os.environ['HOMOLOGADOR_SECRET_TEST'] = original

    def test_snapshots_do_not_copy_env_or_original_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.mkdir()
            (source/'.env').write_text('SECRET=fixture')
            (source/'app.txt').write_text('original')
            target=root/'sandbox';run.copy_source(source,target)
            self.assertFalse((target/'.env').exists())
            (target/'app.txt').write_text('test change')
            self.assertEqual((source/'app.txt').read_text(),'original')

if __name__ == '__main__': unittest.main()
