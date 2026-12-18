"""Read-only documentation catalogue, version freshness and private-file isolation."""
import hashlib,json,sys,tempfile,threading,unittest,urllib.error,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador import __version__,documentation as docs
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.workspace import Workspace
from novo_empacotador.server import make_server


class DocumentationTests(unittest.TestCase):
 def test_current_guide_matches_runtime_and_every_curated_document_is_available(self):
  c=docs.catalogue();self.assertFalse(c['issues']);self.assertEqual(c['packager_version'],__version__)
  self.assertEqual(c['key'],digest({k:v for k,v in c.items() if k!='key'}))
  self.assertEqual(len(c['documents']),len({row['id'] for row in c['documents']}));self.assertEqual(len(c['documents']),len(docs.DOCUMENTS))
  self.assertIn(__version__,docs.document('system-guide')['text'])
  for row in c['documents']:
   value=docs.document(row['id']);data=(docs.ROOT/row['filename']).read_bytes()
   self.assertEqual(data,value['text'].encode('utf-8'));self.assertEqual(value['sha256'],hashlib.sha256(data).hexdigest());self.assertTrue(value['read_only'])

 def test_unknown_identifiers_cannot_read_private_or_arbitrary_files(self):
  ids={row['id'] for row in docs.catalogue()['documents']}
  self.assertFalse(any('support' in id or 'suporte' in id for id in ids))
  for identifier in ('../SUPORTE-ACOMPANHAMENTO-20261120.txt','SUPORTE-ACOMPANHAMENTO-20261120.txt','/etc/passwd','C:\\private.txt','system-guide/../../secret','%2e%2e%2fsecret',''):
   with self.assertRaises(ConfigurationError):docs.document(identifier)

 def test_missing_documents_are_explicit_instead_of_silently_hidden(self):
  with tempfile.TemporaryDirectory() as tmp:
   c=docs.catalogue(tmp);self.assertEqual(len(c['documents']),len(docs.DOCUMENTS));self.assertEqual(len(c['issues']),len(docs.DOCUMENTS))
   self.assertFalse(any(row['available'] for row in c['documents']))
   with self.assertRaises(ConfigurationError):docs.document('system-guide',tmp)

 def test_invalid_encoding_and_oversized_documents_are_not_served(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'GUIA-ATUAL-DO-SISTEMA.txt'
   for content in (b'\xffinvalid',b'x'*(docs.MAX_DOCUMENT+1)):
    p.write_bytes(content)
    with self.assertRaises(ConfigurationError):docs.document('system-guide',tmp)

 def test_exact_utf8_bom_and_content_changes_are_reflected_in_the_hash(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'GUIA-ATUAL-DO-SISTEMA.txt';p.write_bytes(b'\xef\xbb\xbf'+ 'Revisão técnica.\r\n'.encode())
   one=docs.document('system-guide',tmp);self.assertEqual(one['text'].encode(),p.read_bytes())
   p.write_text('Nova revisão.',encoding='utf-8');two=docs.document('system-guide',tmp);self.assertNotEqual(one['sha256'],two['sha256'])

 def test_history_is_labelled_and_does_not_replace_current_guidance(self):
  c=docs.catalogue();items={r['id']:r for r in c['documents']}
  self.assertEqual(c['default_document'],'system-guide');self.assertEqual(items['system-guide']['group'],'current')
  self.assertEqual(items['delivery-history']['group'],'history');self.assertIn('HISTÓRICO PRESERVADO',docs.document('delivery-history')['text'])
  self.assertIn('Novo Empacotador 0.30.0',docs.document('delivery-history')['text'])

 def test_http_consultation_is_read_only_with_strict_routes_and_local_assets(self):
  with tempfile.TemporaryDirectory() as tmp:
   w=Workspace(tmp);before={str(p):p.read_bytes() for p in w.root.rglob('*.json')}
   doc_before={r[3]:(docs.ROOT/r[3]).read_bytes() for r in docs.DOCUMENTS}
   server=make_server(w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
   try:
    with urllib.request.urlopen(base+'/api/documentation') as response:
     self.assertEqual(json.load(response),docs.catalogue());self.assertEqual(response.headers['X-Content-Type-Options'],'nosniff')
    with urllib.request.urlopen(base+'/api/documentation/system-guide') as response:self.assertEqual(json.load(response),docs.document('system-guide'))
    with urllib.request.urlopen(base+'/documentacao') as response:
     html=response.read().decode();self.assertIn('Documentação do sistema',html);self.assertIn('/documentation.js',html);self.assertIn("script-src 'self'",response.headers['Content-Security-Policy'])
    for path in ('/api/documentation/../private','/api/documentation/SUPORTE-ACOMPANHAMENTO-20261120.txt','/api/documentation/%2e%2e%2fprivate'):
     with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(base+path)
     self.assertEqual(error.exception.code,400)
    request=urllib.request.Request(base+'/api/documentation/system-guide',data=b'{}',headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(request)
    self.assertEqual(error.exception.code,404)
   finally:server.shutdown();server.server_close();thread.join()
   self.assertEqual(before,{str(p):p.read_bytes() for p in w.root.rglob('*.json')})
   self.assertEqual(doc_before,{r[3]:(docs.ROOT/r[3]).read_bytes() for r in docs.DOCUMENTS})

if __name__=='__main__':unittest.main()
