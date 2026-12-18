import json,sys,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import test_recorded_archive as fixture
from novo_empacotador import recorded_archive
from novo_empacotador.config import digest,ConfigurationError

class RecordedRehearsalTests(unittest.TestCase):
 setUp=fixture.RecordedArchiveTests.setUp
 runtime=fixture.RecordedArchiveTests.runtime
 jobs=fixture.RecordedArchiveTests.jobs
 encoder=fixture.RecordedArchiveTests.encoder
 sources=fixture.RecordedArchiveTests.sources
 material=fixture.RecordedArchiveTests.material
 def test_explicit_recorded_rehearsal_preserves_draft_and_large_manifest_contract(self):
  prep,candidate=self.sources()
  prep['preparation']['manifest_draft']['compatibility']['required_features'].append('large-package-v1')
  row=prep['preparation']['manifest_draft']['navigation_texts']['entries'][0]
  for field in ('orientation_basis','conditions','evidence_refs','review_notes'):row.pop(field)
  prep['sha256']=digest(prep['preparation']);prep,_,voiced=self.material(prep,candidate)
  path=self.root/'rehearsal.zip'
  with patch('novo_empacotador.recorded_archive.MAX_MANIFEST',1):
   receipt=recorded_archive.assemble(prep,voiced,path,interface_test=True)
  with zipfile.ZipFile(path) as z:m=json.loads(z.read('manifest.json'))
  self.assertEqual(m['publication_status'],'interface_test')
  self.assertIn('recorded-interface-test-v1',m['compatibility']['required_features'])
  self.assertEqual(m['compatibility']['min_app_version'],'0.25.0')
  self.assertTrue(all(r['interface_test'] and r['status']=='draft' and r['eligible'] is False for r in m['routes']))
  self.assertEqual(m['navigation_texts']['bindings'],[])
  self.assertEqual(m['navigation_texts']['entries'][0]['review_status'],'draft')
  self.assertEqual(m['navigation_texts']['entries'][0]['fact_check_status'],'unverified')
  self.assertEqual(m['navigation_texts']['entries'][0]['evidence_refs'],[])
  self.assertEqual(len(receipt['navigation_metadata_defaults']),1)
  self.assertEqual(m['audio'],voiced['manifest_draft']['audio'])
  self.assertTrue(receipt['consumer_import_accepted']);self.assertFalse(receipt['approval_granted'])
 def test_rehearsal_requires_preparation_purpose_and_does_not_waive_small_manifest_limit(self):
  prep,candidate=self.sources();prep['preparation']['identity']['purpose']='guidance';prep['sha256']=digest(prep['preparation'])
  prep,_,voiced=self.material(prep,candidate)
  with self.assertRaises(ConfigurationError):recorded_archive.assemble(prep,voiced,self.root/'bad.zip',interface_test=True)
  self.assertFalse((self.root/'bad.zip').exists())
  with patch('novo_empacotador.recorded_archive.MAX_MANIFEST',1),self.assertRaises(ConfigurationError):
   recorded_archive.assemble(prep,voiced,self.root/'large.zip')
  self.assertFalse((self.root/'large.zip').exists())

if __name__=='__main__':unittest.main()
