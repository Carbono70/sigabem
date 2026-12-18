"""Encoding cache tests with framed MP3 fixtures and an explicit fake decoder."""
import json,subprocess,unittest
from pathlib import Path
from unittest.mock import patch
import test_recording_library as fixtures
from novo_empacotador.config import ConfigurationError
from novo_empacotador.mp3_encoding import Mp3Cache


def frames(bitrate=48):
 index=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320).index(bitrate)
 header=0xffe00000|(3<<19)|(1<<17)|(1<<16)|(index<<12)|(3<<6)
 length=144000*bitrate//44100
 return (header.to_bytes(4,'big')+bytes(length-4))*2

class Mp3EncodingTests(unittest.TestCase):
 make_identity=fixtures.RecordingLibraryTests.make_identity
 def setUp(self):
  fixtures.RecordingLibraryTests.setUp(self)
  self.record=self.library.store(self.identity,self.source)
  self.encoder=self.folder/'encoder.exe';self.encoder.write_bytes(b'synthetic encoder bytes')
  self.encodings=0;self.version_calls=0
  self.cache=Mp3Cache(self.folder/'distribution',self.encoder,runner=self.runner,decoder=self.decode)
 def decode(self,path):return dict(frames=441,sample_rate_hz=44100,channels=1,duration_seconds=.01)
 def runner(self,args,**kwargs):
  if args[-1]=='-version':
   self.version_calls+=1;return subprocess.CompletedProcess(args,0,stdout=b'ffmpeg version fixture\n',stderr=b'')
  self.encodings+=1
  bitrate=int(args[args.index('-b:a')+1][:-1]);Path(args[-1]).write_bytes(frames(bitrate))
  return subprocess.CompletedProcess(args,0,stdout=b'',stderr=b'')
 def encode(self,profile='A3'):return self.cache.encode(self.library,self.identity,self.record['key'],profile)
 def test_a3_identity_profile_and_original_are_preserved(self):
  original=self.source.read_bytes();record=self.encode()
  self.assertEqual(record['specification']['profile']['bitrate_kbps'],48);self.assertEqual(record['mpeg']['sample_rate_hz'],44100)
  self.assertEqual(record['source'],'encoded');self.assertIs(record['reviewed'],False);self.assertFalse(record['approval_granted'])
  self.assertEqual(self.source.read_bytes(),original);self.assertEqual(self.library.get(self.identity),self.record)
 def test_cache_hit_does_not_transcode_again(self):
  first=self.encode();second=self.encode()
  self.assertEqual(second['source'],'reused');self.assertEqual(self.encodings,1);self.assertEqual(first['key'],second['key'])
 def test_profile_changes_reencode_without_changing_original_identity(self):
  first=self.encode('A3');second=self.encode('A2')
  self.assertEqual(self.encodings,2);self.assertNotEqual(first['key'],second['key']);self.assertEqual(first['source_identity_key'],second['source_identity_key'])
  self.assertEqual(self.encode('A3')['source'],'reused');self.assertEqual(self.encodings,2)
 def test_encoder_byte_change_invalidates_distribution_only(self):
  first=self.encode();self.encoder.write_bytes(b'different synthetic encoder bytes');second=self.encode()
  self.assertNotEqual(first['key'],second['key']);self.assertEqual(self.encodings,2);self.assertEqual(self.library.get(self.identity),self.record)
 def test_corrupt_mp3_is_not_silently_replaced(self):
  record=self.encode();path=Path(record['path']);data=bytearray(path.read_bytes());data[-1]^=1;path.write_bytes(data)
  with self.assertRaises(ConfigurationError):self.encode()
  self.assertEqual(self.encodings,1);self.assertEqual(path.read_bytes(),data)
 def test_corrupt_original_prevents_encoder_execution(self):
  path=self.root/'blobs'/(self.record['file_sha256']+'.wav');path.write_bytes(b'corrupt')
  with self.assertRaises(ConfigurationError):self.encode()
  self.assertEqual(self.version_calls,0);self.assertEqual(self.encodings,0)
 def test_wrong_bitrate_or_duration_is_rejected(self):
  original_runner=self.runner
  def wrong(args,**kwargs):
   result=original_runner(args,**kwargs)
   if args[-1]!='-version':Path(args[-1]).write_bytes(frames(32))
   return result
  self.cache.runner=wrong
  with self.assertRaisesRegex(ConfigurationError,'bitrate'):self.encode()
  self.cache.runner=self.runner;self.cache.decoder=lambda p:dict(frames=999,sample_rate_hz=44100,channels=1,duration_seconds=1.0)
  with self.assertRaisesRegex(ConfigurationError,'duration'):self.encode()
  self.assertFalse((self.folder/'distribution/records').exists())
 def test_failed_encoding_and_metadata_commit_allow_explicit_retry(self):
  def fail(args,**kwargs):
   if args[-1]=='-version':return self.runner(args,**kwargs)
   raise subprocess.CalledProcessError(1,args,stderr=b'fixture failure')
  self.cache.runner=fail
  with self.assertRaises(ConfigurationError):self.encode()
  self.cache.runner=self.runner
  with patch('novo_empacotador.mp3_encoding._write_new',side_effect=OSError('fixture commit failure')):
   with self.assertRaises(ConfigurationError):self.encode()
  self.assertFalse((self.folder/'distribution/records').exists())
  self.assertEqual(self.encode()['source'],'encoded')
  self.assertEqual(list((self.folder/'distribution/staging').iterdir()),[])
 def test_metadata_tampering_rejected(self):
  record=self.encode();path=self.folder/'distribution/records'/(record['key']+'.json')
  data=json.loads(path.read_text(encoding='utf-8'));data['reviewed']=True;path.write_text(json.dumps(data),encoding='utf-8')
  with self.assertRaises(ConfigurationError):self.encode()
  self.assertEqual(self.encodings,1)
 def test_verified_copy_never_overwrites_destination(self):
  destination=self.folder/'existing.wav';destination.write_bytes(b'keep')
  with self.assertRaises(FileExistsError):self.library.copy_verified(self.identity,self.record['key'],destination)
  self.assertEqual(destination.read_bytes(),b'keep')
 def test_verified_copy_catches_changes_after_initial_inspection(self):
  original_get=self.library.get
  def change(*args):
   record=original_get(*args);path=self.root/'blobs'/(record['file_sha256']+'.wav');data=bytearray(path.read_bytes());data[-1]^=1;path.write_bytes(data);return record
  destination=self.folder/'copy.wav'
  with patch.object(self.library,'get',side_effect=change):
   with self.assertRaises(ConfigurationError):self.library.copy_verified(self.identity,self.record['key'],destination)
  self.assertFalse(destination.exists())
 def test_cache_cannot_write_into_original_library_and_profile_is_explicit(self):
  for invalid in ('unknown',None,[],True):
   with self.assertRaises(ConfigurationError):self.encode(invalid)
  self.cache=Mp3Cache(self.root/'distribution',self.encoder,runner=self.runner,decoder=self.decode)
  with self.assertRaises(ConfigurationError):self.encode()
  self.assertEqual(self.encodings,0)

if __name__=='__main__':unittest.main()
