import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import test_speech_binding as fixture
from novo_empacotador import speech_binding as binding
from novo_empacotador.speech_composition import produce
from novo_empacotador.config import digest,ConfigurationError

class SpeechReuseTests(unittest.TestCase):
 setUp=fixture.SpeechBindingTests.setUp
 runtime=fixture.SpeechBindingTests.runtime
 jobs=fixture.SpeechBindingTests.jobs
 encoder=fixture.SpeechBindingTests.encoder
 def test_exact_narration_reuses_playlist_but_preserves_all_six_targets(self):
  prep,candidate=fixture.sources(self.audio);before=copy.deepcopy(prep)
  legacy=binding.plan(prep,candidate)
  planned=binding.plan(prep,candidate,method_version='speech-binding/2')
  self.assertEqual(len(legacy['catalog']),6);self.assertNotIn('method_version',legacy)
  self.assertEqual(len(planned['catalog']),2);self.assertEqual(len(planned['targets']),6)
  self.encoding_calls=0;audio=produce(planned['catalog'],self.audio,self.jobs(),self.encoder())
  result=binding.bind(prep,candidate,planned,audio)
  self.assertEqual(len(result['manifest_draft']['audio_playlists']['entries']),2)
  self.assertEqual(result['manifest_draft']['navigation_texts']['bindings'],[])
  self.assertEqual(result['manifest_draft']['instructions'][0]['audio_id'],result['manifest_draft']['sections'][0]['audio_id'])
  self.assertEqual(prep,before);self.assertFalse(result['approval_granted'])
  altered=copy.deepcopy(planned);altered['targets'].pop();altered['key']=digest({k:v for k,v in altered.items() if k!='key'})
  with self.assertRaises(ConfigurationError):binding.bind(prep,candidate,altered,audio)
 def test_voice_configuration_changes_reuse_identity(self):
  prep,candidate=fixture.sources(self.audio)
  first=binding.plan(prep,candidate,method_version='speech-binding/2')
  candidate['package']['configuration']['effective']['configuration']['audio']['speed']=1.2
  candidate['package']['configuration']['sha256']=digest(candidate['package']['configuration']['effective'])
  m=prep['preparation']['manifest_draft'];m['source_info'].update(candidate_sha256=digest(candidate),configuration_sha256=candidate['package']['configuration']['sha256'])
  prep['sha256']=digest(prep['preparation'])
  second=binding.plan(prep,candidate,method_version='speech-binding/2')
  self.assertTrue(set(r['id'] for r in first['catalog']).isdisjoint(r['id'] for r in second['catalog']))

if __name__=='__main__':unittest.main()
