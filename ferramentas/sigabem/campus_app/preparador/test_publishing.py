import base64,json,tempfile,unittest,hashlib
from pathlib import Path
import publishing,core
class PublishingTests(unittest.TestCase):
 def test_distribution_audio_preserves_duration_and_original(self):
  import io,wave,numpy as np,distribution_audio
  samples=(np.sin(2*np.pi*1000*np.arange(44100)/44100)*12000).astype('<i2');b=io.BytesIO()
  with wave.open(b,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(44100);w.writeframes(samples.tobytes())
  original=b.getvalue();files={'audio/test.wav':original};manifest={'audio':[{'path':'audio/test.wav','sha256':core.digest(original),'duration_seconds':1}]}
  result=distribution_audio.compact(manifest,files)
  self.assertEqual(result['converted_recordings'],1);self.assertEqual(b.getvalue(),original)
  with wave.open(io.BytesIO(files['audio/test.wav']),'rb') as w:
   self.assertEqual(w.getframerate(),22050);self.assertEqual(w.getnframes(),22050)
  self.assertEqual(manifest['audio'][0]['sha256'],core.digest(files['audio/test.wav']))
 def test_invalid_zip_and_limit_before_network(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'exports').mkdir();f=root/'exports/bad.zip';f.write_bytes(b'not a zip')
   with self.assertRaises(ValueError):publishing.inspect_zip(root,'bad.zip')
   with self.assertRaises(ValueError):publishing.exported(root,'../bad.zip')
   with f.open('wb') as stream:stream.truncate(publishing.MAX_MULTIPART+1)
   with self.assertRaises(ValueError):publishing.inspect_zip(root,'bad.zip')
 def test_real_published_zip_validated_and_preserved(self):
  root=core.BASE/'workspace';name='gragoata-1e0fb879273e4c63-1.0.0.zip';f=root/'exports'/name
  before=f.read_bytes();result=publishing.inspect_zip(root,name,include_data=True)
  self.assertEqual(result['release']['sha256'],'67e41593513ff1f86ecb49ff1d37ece22e7b4ea38fd28e68a85b7f50f99f0e58')
  self.assertEqual(result['release']['bytes'],12851996);self.assertEqual(result['counts']['routes'],18)
  self.assertEqual(result['validation']['verified_audio'],18);self.assertEqual(f.read_bytes(),before);self.assertEqual(base64.b64decode(result['zip_base64']),before)
 def test_receipt_whitelist_and_uncertain_rejection(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);r={'status':'already_published','package_id':'test','package_version':'1.0.0','sha256':'a'*64,'release_sequence':1,'token':'MUST-NOT-PERSIST','signed_url':'MUST-NOT-PERSIST'};release={**r,'bytes':5}
   result=publishing.receipt(root,{'receipt':r,'release':release});saved=(root/'receipts'/result['filename']).read_text()
   self.assertNotIn('MUST-NOT-PERSIST',saved)
   r['status']='uncertain'
   with self.assertRaises(ValueError):publishing.receipt(root,{'receipt':r,'release':release})
if __name__=='__main__':unittest.main()
