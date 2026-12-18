import json,re,sys,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.reference_server import make_server
from novo_empacotador.consumer_targets import target
from novo_empacotador.config import ConfigurationError

class ConsumerReferenceTests(unittest.TestCase):
 def test_static_reference_is_locally_identified_and_cloud_is_blocked(self):
  server=make_server(0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}'
   with urllib.request.urlopen(base+'/api/reference-health') as response:health=json.load(response)
   self.assertEqual(health['version'],'0.17.0');self.assertFalse(health['cloud_connections_allowed']);self.assertTrue(health['local_only'])
   with urllib.request.urlopen(base+'/mapas/carregar') as response:
    html=response.read().decode();policy=response.headers['Content-Security-Policy'];self.assertIn("connect-src 'self';",policy)
    nonce=re.search(r"script-src 'nonce-([^']+)' 'strict-dynamic'",policy)[1]
    self.assertTrue(re.findall(r'<script\b',html));self.assertEqual(len(re.findall(r'<script\b',html)),len(re.findall('<script nonce="'+nonce+'"',html)))
   with urllib.request.urlopen(base+'/sw.js') as response:self.assertIn("script-src 'self';",response.headers['Content-Security-Policy'])
  finally:server.shutdown();server.server_close();thread.join()
 def test_arbitrary_or_online_targets_are_not_accepted(self):
  for key in ('https://example.com','production','../reference',None):
   with self.assertRaises(ConfigurationError):target(key)

if __name__=='__main__':unittest.main()
