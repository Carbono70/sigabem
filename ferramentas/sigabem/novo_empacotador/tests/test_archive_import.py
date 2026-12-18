"""Actual consumer importer over committed fictitious transport fixture."""
import base64,copy,json,sys,subprocess,unittest,io,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.archive_import import validate_archive
from novo_empacotador.manifest_validation import APP
from novo_empacotador.config import ConfigurationError
from novo_empacotador.consumer_targets import target

class ArchiveImportTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture=json.loads((APP.parents[1]/'test/fixtures/non-recording-assembly-v1.json').read_text(encoding='utf-8'))
  cls.data=base64.b64decode(fixture['zip_base64'])
 def test_exact_committed_archive_is_accepted_with_source_fingerprints(self):
  result=validate_archive(self.data)
  self.assertTrue(result['accepted']);self.assertIsNone(result['media_error']);self.assertEqual(result['errors'],[])
  self.assertIn('package/importer.ts',[r['path'] for r in result['validator_files']]);self.assertTrue(result['dependencies'])
 def test_invalid_archive_is_rejected_by_actual_importer(self):
  result=validate_archive(b'not a zip')
  self.assertFalse(result['accepted']);self.assertTrue(result['errors'])
 def test_schema_acceptance_does_not_imply_operational_navigation(self):
  result=validate_archive(self.data,navigation=True)
  self.assertTrue(result['accepted']);trace=result['navigation']
  self.assertTrue(trace['complete']);self.assertFalse(trace['passed']);self.assertFalse(trace['recordings_played'])
  self.assertTrue(any(row['errors'] for row in trace['routes']))
 def test_simulated_ready_navigation_covers_checkpoints_and_resume_without_recordings(self):
  source=zipfile.ZipFile(io.BytesIO(self.data));manifest=json.loads(source.read('manifest.json'))
  manifest['publication_status']='guidance'
  for route in manifest['routes']:route.update(status='approved',eligible=True)
  target=io.BytesIO()
  with zipfile.ZipFile(target,'w') as archive:
   for name in source.namelist():archive.writestr(name,json.dumps(manifest).encode() if name=='manifest.json' else source.read(name))
  first=validate_archive(target.getvalue(),navigation=True);second=validate_archive(target.getvalue(),navigation=True)
  self.assertEqual(first,second);self.assertTrue(first['accepted']);self.assertTrue(first['navigation']['passed'])
  codes=[c['code'] for r in first['navigation']['routes'] for c in r['checks']]
  self.assertIn('checkpoint_and_resume',codes);self.assertIn('explicit_completion_and_version_pin',codes)
  self.assertFalse(first['navigation']['physical_safety_certified'])
 def test_forged_hash_or_source_is_never_certified(self):
  good=validate_archive(self.data)
  for mutate in (lambda r:r.update(archive_sha256='0'*64),lambda r:r.update(bridge_sha256='0'*64),lambda r:r.update(validator_files=[]),lambda r:r['dependencies'][0].update(sha256='0'*64)):
   bad=copy.deepcopy(good);mutate(bad)
   with patch('novo_empacotador.archive_import.subprocess.run',return_value=subprocess.CompletedProcess([],0,json.dumps(bad).encode(),b'')):
    with self.assertRaises(ConfigurationError):validate_archive(self.data)
 def test_choice_of_production_reference_reports_real_minimum_version_incompatibility(self):
  source=zipfile.ZipFile(io.BytesIO(self.data));manifest=json.loads(source.read('manifest.json'))
  manifest['compatibility']={'app_id':'sigabem','min_app_version':'0.21.0','required_features':[]}
  target_zip=io.BytesIO()
  with zipfile.ZipFile(target_zip,'w') as archive:
   for name in source.namelist():archive.writestr(name,json.dumps(manifest).encode() if name=='manifest.json' else source.read(name))
  current=validate_archive(target_zip.getvalue());production=validate_archive(target_zip.getvalue(),app=target('production_reference')['app'])
  self.assertTrue(current['accepted']);self.assertFalse(production['accepted']);self.assertEqual(production['app_version'],'0.17.0')
  self.assertTrue(any('versão mais recente' in e for e in production['errors']))

if __name__=='__main__':unittest.main()
