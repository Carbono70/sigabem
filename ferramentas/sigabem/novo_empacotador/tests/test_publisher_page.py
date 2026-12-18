"""Local delivery, provenance and isolation; never authenticates or uploads."""
import sys,tempfile,threading,unittest,urllib.request
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.publisher_page import assets
from novo_empacotador.config import ConfigurationError
from novo_empacotador.workspace import Workspace
from novo_empacotador.server import make_server

class PublisherPageTests(unittest.TestCase):
 def test_separate_bundle_is_pinned_to_its_real_sources(self):
  bundle=assets();self.assertTrue(bundle['origin'].startswith('https://'));self.assertGreater(len(bundle['script']),10000)
  self.assertIn(b'Publicar este ZIP',bundle['html']);self.assertNotIn(b'type="file"',bundle['html'])
 def test_changed_source_cannot_serve_a_stale_publisher(self):
  original=Path.read_bytes
  def altered(path):
   result=original(path)
   return result+b'changed' if path.name=='entry.ts' else result
  with patch.object(Path,'read_bytes',altered):
   with self.assertRaises(ConfigurationError):assets()
 def test_only_publisher_page_allows_repository_connection_and_credentials_are_not_prepopulated(self):
  with tempfile.TemporaryDirectory() as folder:
   w=Workspace(Path(folder));server=make_server(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    base=f'http://127.0.0.1:{server.server_port}'
    with urllib.request.urlopen(base+'/publicar') as response:
     html=response.read();policy=response.headers['Content-Security-Policy'];self.assertIn(assets()['origin'],policy)
     self.assertNotIn(b'access_token',html);self.assertIn(b'id="publisherLogin" hidden',html)
    with urllib.request.urlopen(base+'/') as response:self.assertNotIn(assets()['origin'],response.headers['Content-Security-Policy'])
    with urllib.request.urlopen(base+'/publisher.js') as response:self.assertEqual(response.read(),assets()['script'])
   finally:server.shutdown();server.server_close();thread.join();w.consumer_tests.close()

if __name__=='__main__':unittest.main()
