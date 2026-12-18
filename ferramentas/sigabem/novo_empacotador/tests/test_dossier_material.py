"""Dossier equivalence and fresh source checks without a cross-request cache."""
import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.dossier import encoded
import test_assessment,test_comparison

class DossierMaterialTests(unittest.TestCase):
 setUp=test_assessment.AssessmentTests.setUp
 tearDown=test_assessment.AssessmentTests.tearDown
 revised_report=test_comparison.ComparisonTests.revised_report

 def test_plain_preview_matches_public_export_with_one_story_validation(self):
  expected=encoded(self.w.export_homologation(self.story['key']))
  with patch.object(self.w,'export_homologation',side_effect=AssertionError('Duplicate source traversal')),patch.object(self.w,'narrative',wraps=self.w.narrative) as stories:
   files,_=self.w._dossier_material(self.report['key'])
  self.assertEqual(files['current/preview.json'],expected)
  self.assertEqual(stories.call_count,1)
  self.assertEqual(json.loads(files['current/inspection.json']),self.report)

 def test_comparison_preserves_both_exact_previews(self):
  destination=self.revised_report()
  compared=self.w.prepare_inspection_comparison(self.report['key'],destination['key'])
  old=encoded(self.w.export_homologation(self.story['key']))
  current=encoded(self.w.export_homologation(destination['narrative_key']))
  with patch.object(self.w,'export_homologation',side_effect=AssertionError('Duplicate source traversal')):
   files,_=self.w._dossier_material(destination['key'],comparison_key=compared['key'])
  self.assertEqual(files['current/preview.json'],current)
  self.assertEqual(files['comparison/source-preview.json'],old)
  self.assertEqual(json.loads(files['comparison/source-inspection.json']),self.report)

 def test_changes_after_a_successful_download_are_not_cached(self):
  dossier=self.w.prepare_dossier(self.report['key']);expected=self.w.dossier_archive(dossier['key'])
  for kind,key in [('narratives',self.story['key']),('inspections',self.report['key']),('maps',self.map['key'])]:
   with self.subTest(kind=kind):
    path=self.w._path(kind,key);original=path.read_bytes();record=json.loads(original);record['sha256']='0'*64
    try:
     path.write_text(json.dumps(record),encoding='utf-8')
     with self.assertRaises(ConfigurationError):self.w.dossier_archive(dossier['key'])
    finally:path.write_bytes(original)
    self.assertEqual(self.w.dossier_archive(dossier['key']),expected)

if __name__=='__main__':unittest.main()
