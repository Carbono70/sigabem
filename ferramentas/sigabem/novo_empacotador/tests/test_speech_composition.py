"""Exact phrase composition, real producer seams and consumer interoperability."""
import copy,json,subprocess,unittest
from pathlib import Path
import test_speech_jobs as job_fixtures
import test_mp3_encoding as mp3_fixtures
import test_manifest_validation as consumer_fixture
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.mp3_encoding import Mp3Cache
from novo_empacotador.speech_composition import plan,split_sentences,assemble,produce
from novo_empacotador.manifest_validation import validate_manifest

class CompositionTests(unittest.TestCase):
 setUp=job_fixtures.SpeechJobsTests.setUp
 runtime=job_fixtures.SpeechJobsTests.runtime
 jobs=job_fixtures.SpeechJobsTests.jobs
 def catalog(self):return [{'id':'first','text':'Vire à esquerda. Siga 20 metros.'},{'id':'second','text':'Siga 20 metros. Vire à esquerda. Vire à esquerda.'}]
 def encoder(self):
  executable=self.root/'encoder.exe'
  if not executable.exists():executable.write_bytes(b'fake encoder')
  def runner(args,**kwargs):
   if args[-1]=='-version':return subprocess.CompletedProcess(args,0,stdout=b'ffmpeg version fixture',stderr=b'')
   self.encoding_calls+=1;Path(args[-1]).write_bytes(mp3_fixtures.frames(int(args[args.index('-b:a')+1][:-1])))
   return subprocess.CompletedProcess(args,0,stdout=b'',stderr=b'')
  return Mp3Cache(self.root/'distribution',executable,runner=runner,decoder=lambda p:dict(frames=441,sample_rate_hz=44100,channels=1,duration_seconds=.01))
 def output(self):
  self.encoding_calls=0
  return produce(self.catalog(),self.audio,self.jobs(),self.encoder())
 def material(self,result):
  receipts=[];encodings={};encoder=self.encoder();jobs=self.jobs()
  for job in result['job_ids']:
   data=json.loads((self.root/'jobs'/job/'result.json').read_text(encoding='utf-8'));receipts.extend(data['receipts'])
  for receipt in receipts:
   path=jobs.library._record_path(receipt['identity_key'],receipt['record_key']);record=json.loads(path.read_text(encoding='utf-8'))
   encodings[receipt['request_id']]=encoder.encode(jobs.library,record['identity'],receipt['record_key'],'A3')
  return receipts,encodings
 def test_split_preserves_decimals_whitespace_and_exact_text(self):
  text='  Siga 1.5 metros.\r\n\tVire à direita!  Pare?'
  parts=split_sentences(text)
  self.assertEqual(len(parts),3);self.assertEqual(parts[0]['separator_after'],'\r\n\t')
  self.assertEqual(''.join(p['text']+p['separator_after'] for p in parts),text)
 def test_abbreviations_initials_and_ordinals_are_not_cut(self):
  for text in ('Dr. Paulo chegou. Vire à esquerda.','Suba ao 2. andar. Aguarde.','A. Silva chegou. Aguarde.'):
   self.assertEqual(len(split_sentences(text)),2)
  self.assertEqual(len(split_sentences('Bloco A. Vire à esquerda.')),2)
 def test_plan_deduplicates_clips_but_preserves_order_and_repetitions(self):
  planned=plan(self.catalog(),True);self.assertEqual(len(planned['clips']),2)
  second=planned['entries'][1]['parts'];self.assertEqual(len(second),3);self.assertEqual(second[1]['request_id'],second[2]['request_id'])
  self.assertNotEqual(second[0]['request_id'],second[1]['request_id'])
 def test_integral_mode_does_not_split_or_optimize_section_lengths(self):
  planned=plan(self.catalog(),False)
  self.assertEqual(len(planned['clips']),2);self.assertTrue(all(len(e['parts'])==1 for e in planned['entries']))
  self.assertEqual(planned['clips'][0]['text'],self.catalog()[0]['text'])
 def test_full_flow_builds_two_physical_clips_and_five_playback_parts(self):
  result=self.output();composition=result['composition']
  self.assertEqual(len(composition['audio']),2);self.assertEqual(len(composition['files']),2)
  self.assertEqual(sum(len(e['parts']) for e in composition['audio_playlists']['entries']),5)
  self.assertEqual(len([c for c in self.calls if c[0]=='synthesize']),2)
  for e in composition['audio_playlists']['entries']:
   physical={a['id']:a for a in composition['audio']}
   self.assertEqual(''.join(physical[p['audio_id']]['text']+p['separator_after'] for p in e['parts']),e['text'])
  self.assertFalse(composition['approval_granted']);self.assertFalse(composition['package_generated'])
 def test_repeated_build_uses_existing_recordings_and_encodings(self):
  self.output();calls=len(self.calls);encoding_calls=self.encoding_calls
  result=produce(self.catalog(),self.audio,self.jobs(),self.encoder())
  self.assertEqual(len(self.calls),calls);self.assertEqual(self.encoding_calls,encoding_calls)
  self.assertEqual(len(result['composition']['audio']),2)
 def test_changed_or_rehashed_plan_and_missing_receipts_are_rejected(self):
  result=self.output();receipts,encodings=self.material(result);planned=copy.deepcopy(result['plan'])
  planned['entries'][0]['parts'][0]['separator_after']='  ';planned['key']=digest({k:v for k,v in planned.items() if k!='key'})
  with self.assertRaises(ConfigurationError):assemble(planned,receipts,encodings)
  with self.assertRaises(ConfigurationError):assemble(result['plan'],receipts[:-1],encodings)
 def test_foreign_encoding_or_changed_clip_text_is_rejected(self):
  result=self.output();receipts,encodings=self.material(result);key=next(iter(encodings))
  bad=copy.deepcopy(encodings);bad[key]['source_record_key']='f'*64
  with self.assertRaises(ConfigurationError):assemble(result['plan'],receipts,bad)
  bad=copy.deepcopy(receipts);bad[0]['prepared_text']['display_text']='Texto trocado.'
  with self.assertRaises(ConfigurationError):assemble(result['plan'],bad,encodings)
 def test_plan_rejects_invalid_catalog_and_implicit_modes(self):
  for catalog in ([],[{'id':'x','text':''}],[{'id':'x','text':'a'},{'id':'x','text':'b'}]):
   with self.assertRaises(ConfigurationError):plan(catalog,True)
  with self.assertRaises(ConfigurationError):plan(self.catalog(),1)
 def test_actual_sigabem_validator_accepts_exact_playlist_extension(self):
  composition=self.output()['composition'];manifest=consumer_fixture.manifest()
  manifest['audio']=composition['audio'];manifest['audio_playlists']=composition['audio_playlists']
  manifest['compatibility']={'app_id':'sigabem','min_app_version':'0.21.0','required_features':composition['required_features']}
  manifest['voice_info']=dict(id='synthetic',name='Synthetic fixture',locale='pt-BR',engine='synthetic',model_revision='fixture',model_sha256='a'*64,config_sha256='b'*64,license='synthetic',attribution='synthetic fixture',source_url='https://example.invalid/fixture',use_restriction='synthetic test only')
  manifest['instructions'][0]['text']=self.catalog()[0]['text'];manifest['instructions'][0]['audio_id']='first'
  validation=validate_manifest(manifest)
  self.assertTrue(validation['valid'],validation['errors'])

if __name__=='__main__':unittest.main()
