"""Full fictitious preparation and source-bound gates, never an audio producer."""
import copy,tempfile,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
from ready_sources import ready_workspace
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.non_audio_finalization import prepare
from novo_empacotador.package_review import handled
from novo_empacotador.release_candidate import freeze,read_bytes,check_content,expected_content


class NonAudioFinalizationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.w,cls.prep,cls.review=ready_workspace(Path(cls.temp.name))
 @classmethod
 def tearDownClass(cls):cls.temp.cleanup()
 def test_complete_fictitious_sources_are_ready_only_for_audio(self):
  result=self.w.non_audio_finalization(self.prep['key'],self.review['key']);body=result['finalization']
  self.assertTrue(body['ready_for_audio']);self.assertEqual(body['pending_non_audio_gates'],[])
  self.assertFalse(body['approval_granted']);self.assertFalse(body['operational_export_available']);self.assertFalse(body['recordings_created'])
  self.assertTrue(body['consumer_validation']['stages']['compatibility_without_voice_ok'])
  self.assertEqual(body['consumer_validation']['stages']['structural_errors'],[])
  self.assertFalse(body['consumer_validation']['valid'])
  self.assertEqual(self.prep,self.w.package_preparation(self.prep['key']))
 def test_no_annotations_can_satisfy_resolution_and_field_exception(self):
  for status in ('reviewed','accepted_exception','open','needs_change'):
   self.assertFalse(handled({'level':'require_resolution','kind':'map_information'},{'status':status}))
  self.assertFalse(handled({'level':'require_review','kind':'route_field_review'},{'status':'accepted_exception'}))
  self.assertFalse(handled({'level':'report_only','kind':'inspection'},{'status':'needs_change'}))
 def test_missing_field_reviews_remain_pending(self):
  out=self.w.non_audio_finalization(self.prep['key'])['finalization']
  self.assertIn('route_field_review',out['pending_non_audio_gates'])
 def test_unknown_preparation_blocker_fails_closed(self):
  prep,adapt,inspection=self.w._package_review_sources(self.prep['key']);prep=copy.deepcopy(prep)
  prep['preparation']['blockers'].append({'code':'future_unknown_requirement'})
  prep['sha256']=digest(prep['preparation'])
  out=prepare(prep,adapt,inspection)['finalization']
  self.assertIn('known_requirements',out['pending_non_audio_gates'])
 def test_content_gate_rejects_changed_text_geometry_or_source(self):
  body=self.w.non_audio_finalization(self.prep['key'],self.review['key'])['finalization'];identity=self.prep['preparation']['identity']
  expected=expected_content(body,identity);check_content(body,identity,expected)
  for change in (lambda x:x['instructions'][0].update(text='Alterado'),lambda x:x['segments'][0].update(length_m=9999),lambda x:x.update(source_revision=9999)):
   bad=copy.deepcopy(expected);change(bad)
   with self.assertRaises(ConfigurationError):check_content(body,identity,bad)
 def test_byte_store_is_exact_idempotent_and_detects_tampering(self):
  with tempfile.TemporaryDirectory() as folder:
   data=b'opaque transport test only';sha=freeze(folder,data)
   self.assertEqual(sha,freeze(folder,data));self.assertEqual(data,read_bytes(folder,sha,len(data)))
   (Path(folder)/'release_blobs'/(sha+'.zip')).write_bytes(b'changed')
   with self.assertRaises(ConfigurationError):read_bytes(folder,sha,len(data))
 def test_unready_preparation_cannot_receive_final_archive(self):
  with patch('novo_empacotador.archive_import.validate_archive') as importer:
   with self.assertRaises(ConfigurationError):self.w.register_release_candidate(self.prep['key'],None,b'not a ZIP')
   importer.assert_not_called()

class ReleaseRaceTests(unittest.TestCase):
 def test_review_changed_during_import_cannot_register_stale_bytes(self):
  with tempfile.TemporaryDirectory() as folder:
   w,prep,review=ready_workspace(Path(folder));plan=w.non_audio_finalization(prep['key'],review['key'])['finalization']
   data=b'opaque test; importer result deliberately mocked'
   manifest=expected_content(plan,prep['preparation']['identity'])
   def checked(_):
    item=next(i for i in w.package_review_context(prep['key'])['items'] if i['level']=='require_review')
    w.revise_package_review(prep['key'],1,[{'finding_id':item['id'],'status':'open','note':'Reabrir durante o teste','evidence':['Concorrência fictícia']}],'Revisor fictício','Reabrir no teste')
    return {'accepted':True,'media_error':None,'errors':[],'archive_sha256':hashlib.sha256(data).hexdigest(),'manifest':manifest}
   with patch('novo_empacotador.archive_import.validate_archive',side_effect=checked):
    with self.assertRaises(ConfigurationError):w.register_release_candidate(prep['key'],review['key'],data)
   self.assertEqual(list((w.root/'release_candidates').glob('*.json')),[])
   self.assertFalse((w.root/'release_blobs').exists())
   w.consumer_tests.close()

if __name__=='__main__':unittest.main()
