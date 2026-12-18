"""Read-only catalogue equivalence, bounded reconstruction and fresh validation."""
import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
import test_assessment

class DossierHistoryMaterialTests(unittest.TestCase):
 setUp=test_assessment.AssessmentTests.setUp
 tearDown=test_assessment.AssessmentTests.tearDown

 def test_empty_history_validates_source_without_assembling_an_archive(self):
  with patch.object(self.w,'_checked_inspection',wraps=self.w._checked_inspection) as check,patch.object(self.w,'_dossier_record_from_inspection',side_effect=AssertionError('Empty catalogue must not assemble ZIP')):
   result=self.w.dossier_history(self.report['key'])
  self.assertEqual(check.call_count,1);self.assertEqual(result['dossiers'],[])
  self.assertFalse(result['sources_modified']);self.assertFalse(result['approval_granted'])

 def test_matching_records_are_checked_against_one_reproduction(self):
  saved=self.w.prepare_dossier(self.report['key'])
  for prefix in ['b','c','d']:
   bad=copy.deepcopy(saved);bad['key']=prefix*64;bad['manifest']['approval_granted']=True
   (self.w.root/'dossiers'/(prefix*64+'.json')).write_text(json.dumps(bad),encoding='utf-8')
  before={str(p):p.read_bytes() for p in self.w.root.rglob('*.json')}
  with patch.object(self.w,'_checked_inspection',wraps=self.w._checked_inspection) as check,patch.object(self.w,'_dossier_record_from_inspection',wraps=self.w._dossier_record_from_inspection) as build:
   result=self.w.dossier_history(self.report['key'])
  self.assertEqual(check.call_count,1);self.assertEqual(build.call_count,1)
  self.assertEqual(result['dossiers'],[{'key':saved['key'],'sha256':saved['sha256'],'file_count':len(saved['manifest']['files'])+1}])
  self.assertEqual(len(result['issues']),3)
  self.assertEqual(before,{str(p):p.read_bytes() for p in self.w.root.rglob('*.json')})

 def test_saved_record_and_source_changes_between_queries_are_detected(self):
  saved=self.w.prepare_dossier(self.report['key']);expected=self.w.dossier_history(self.report['key'])
  path=self.w._path('dossiers',saved['key']);original=path.read_bytes();bad=copy.deepcopy(saved);bad['manifest']['approval_granted']=True
  try:
   path.write_text(json.dumps(bad),encoding='utf-8');changed=self.w.dossier_history(self.report['key'])
   self.assertEqual(changed['dossiers'],[]);self.assertEqual(len(changed['issues']),1)
  finally:path.write_bytes(original)
  self.assertEqual(self.w.dossier_history(self.report['key']),expected)
  path=self.w._path('narratives',self.story['key']);original=path.read_bytes();bad=json.loads(original);bad['sha256']='0'*64
  try:
   path.write_text(json.dumps(bad),encoding='utf-8')
   with self.assertRaises(ConfigurationError):self.w.dossier_history(self.report['key'])
  finally:path.write_bytes(original)
  self.assertEqual(self.w.dossier_history(self.report['key']),expected)

 def test_library_boundary_rejection_is_not_bypassed_by_the_catalogue(self):
  self.w.prepare_dossier(self.report['key']);original=self.w._path
  def checked(kind,key):
   if kind=='dossiers':raise ConfigurationError('Arquivo fora da biblioteca')
   return original(kind,key)
  with patch.object(self.w,'_path',side_effect=checked),patch.object(self.w,'_dossier_record_from_inspection',side_effect=AssertionError('Rejected path must not assemble ZIP')):
   result=self.w.dossier_history(self.report['key'])
  self.assertEqual(result['dossiers'],[]);self.assertEqual(len(result['issues']),1)

if __name__=='__main__':unittest.main()
