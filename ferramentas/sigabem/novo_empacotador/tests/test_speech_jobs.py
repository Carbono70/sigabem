"""Audited sequential jobs: exact reuse, policy and failures using fake speech."""
import copy,json,unittest
from unittest.mock import patch
import test_speech_renderer as fixtures
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.recording_library import RecordingLibrary
from novo_empacotador.speech_jobs import SpeechJobs

class SpeechJobsTests(unittest.TestCase):
 # Reuse the adapter's model/engine fixture, not its test methods.
 setUp=fixtures.RendererTests.setUp
 runtime=fixtures.RendererTests.runtime
 def jobs(self,runtime=None):
  return SpeechJobs(self.root/'library',self.root/'jobs',self.model,self.expected,runtime_factory=runtime or self.runtime)
 def requests(self):return [{'id':'first','text':'Y: siga 20 metros.'},{'id':'second','text':'Y: siga 20 metros.'}]
 def synthesis_calls(self):return [c for c in self.calls if c[0]=='synthesize']
 def test_duplicate_requests_generate_once_with_frozen_inputs_and_receipts(self):
  audio=copy.deepcopy(self.audio);requests=self.requests();before=copy.deepcopy(requests)
  result=self.jobs().run(requests,audio)
  self.assertEqual(result['status'],'completed');self.assertEqual(result['generated_count'],1);self.assertEqual(result['reused_count'],1)
  self.assertEqual(len(self.synthesis_calls()),1);self.assertEqual(audio,self.audio);self.assertEqual(requests,before)
  self.assertEqual([r['source'] for r in result['receipts']],['generated','same_job'])
  self.assertEqual(result['receipts'][0]['record_key'],result['receipts'][1]['record_key'])
  for path in (self.root/'jobs'/result['id']).glob('*.json'):
   saved=json.loads(path.read_text(encoding='utf-8'));self.assertEqual(saved['key'],digest({k:v for k,v in saved.items() if k!='key'}))
  self.assertFalse(result['approval_granted']);self.assertEqual(result['pending_request_ids'],[])
 def test_new_job_reuses_verified_record_without_loading_engine(self):
  first=self.jobs().run(self.requests(),self.audio);calls=len(self.calls)
  second=self.jobs().run(self.requests(),self.audio)
  self.assertEqual(second['generated_count'],0);self.assertEqual(second['reused_count'],2)
  self.assertEqual(len(self.calls),calls);self.assertEqual(second['receipts'][0]['source'],'reused')
  self.assertNotEqual(first['id'],second['id'])
 def test_always_regenerates_once_per_unique_request_in_each_job(self):
  audio=copy.deepcopy(self.audio);audio['regeneration']='always'
  first=self.jobs().run(self.requests(),audio);second=self.jobs().run(self.requests(),audio)
  self.assertEqual(first['generated_count'],1);self.assertEqual(second['generated_count'],1)
  self.assertEqual(len(self.synthesis_calls()),2)
 def test_corruption_stops_without_silent_regeneration_and_keeps_later_pending(self):
  first=self.jobs().run(self.requests(),self.audio);receipt=first['receipts'][0]
  path=self.root/'library/blobs'/(receipt['file_sha256']+'.wav');data=bytearray(path.read_bytes());data[-1]^=1;path.write_bytes(data)
  calls=len(self.calls);result=self.jobs().run(self.requests(),self.audio)
  self.assertEqual(result['status'],'failed');self.assertEqual(result['generated_count'],0);self.assertEqual(result['pending_request_ids'],['second']);self.assertEqual(len(self.calls),calls)
  self.assertEqual(result['receipts'][0]['request_id'],'first');self.assertIsNotNone(result['failure'])
 def test_variants_require_selection_and_exact_records_are_respected(self):
  first=self.jobs().run([self.requests()[0]],self.audio)
  receipt=first['receipts'][0];folder=self.root/'jobs'/first['id']/receipt['render_directory']
  generation=json.loads((folder/'render.json').read_text(encoding='utf-8'))
  other=self.root/'other.wav';data=bytearray((folder/'original.wav').read_bytes());data[-1]^=1;other.write_bytes(data)
  library=RecordingLibrary(self.root/'library');variant=library.store(generation['identity'],other)
  ambiguous=self.jobs().run([self.requests()[0]],self.audio);self.assertEqual(ambiguous['status'],'failed')
  requests=self.requests();requests[0]['record_key']=receipt['record_key'];requests[1]['record_key']=variant['key']
  calls=len(self.calls);selected=self.jobs().run(requests,self.audio)
  self.assertEqual(selected['status'],'completed');self.assertEqual(len(self.calls),calls)
  self.assertEqual([r['record_key'] for r in selected['receipts']],[receipt['record_key'],variant['key']])
 def test_synthesis_failure_is_recorded_and_other_requests_stay_pending(self):
  class Failing(self.engine):
   def synthesize(self,*a,**kw):raise RuntimeError('synthetic failure')
  result=self.jobs(lambda:(self.np,Failing,{'runtime':'synthetic','adapter':'fixture'})).run(self.requests(),self.audio)
  self.assertEqual(result['status'],'failed');self.assertEqual(result['pending_request_ids'],['second'])
  self.assertIn('synthetic failure',result['failure']['message']);self.assertFalse((self.root/'library/records').exists())
 def test_model_change_fails_before_loading_engine(self):
  (self.model/'onnx/vocoder.onnx').write_bytes(b'changed')
  result=self.jobs().run(self.requests(),self.audio)
  self.assertEqual(result['status'],'failed');self.assertEqual(self.calls,[])
 def test_invalid_plan_or_policy_has_no_side_effects(self):
  for requests in ([],[{'id':'a','text':'x'}]*1001,[{'id':'a','text':'x'},{'id':'a','text':'y'}],[{'id':'a','text':'x'*12001}],[{'id':'a','text':'x','unknown':True}]):
   with self.assertRaises(ConfigurationError):self.jobs().run(requests,self.audio)
  audio=copy.deepcopy(self.audio);audio['regeneration']='unknown'
  with self.assertRaises(ConfigurationError):self.jobs().run(self.requests(),audio)
  audio['regeneration']='always';requests=self.requests();requests[0]['record_key']='a'*64
  with self.assertRaises(ConfigurationError):self.jobs().run(requests,audio)
  self.assertFalse((self.root/'jobs').exists());self.assertFalse((self.root/'library').exists())
 def test_changed_speed_generates_new_identity_and_preserves_previous_record(self):
  first=self.jobs().run([self.requests()[0]],self.audio)
  audio=copy.deepcopy(self.audio);audio['speed']=1.2
  second=self.jobs().run([self.requests()[0]],audio)
  self.assertEqual(second['generated_count'],1);self.assertNotEqual(first['receipts'][0]['identity_key'],second['receipts'][0]['identity_key'])
  again=self.jobs().run([self.requests()[0]],self.audio);self.assertEqual(again['generated_count'],0)
 def test_model_directory_cannot_be_used_for_job_or_library_output(self):
  with self.assertRaises(ConfigurationError):SpeechJobs(self.model/'library',self.root/'jobs',self.model,self.expected)
  with self.assertRaises(ConfigurationError):SpeechJobs(self.root/'library',self.model/'jobs',self.model,self.expected)

if __name__=='__main__':unittest.main()
