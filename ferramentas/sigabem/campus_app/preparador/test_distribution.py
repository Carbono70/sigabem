import json,tempfile,unittest,zipfile
from pathlib import Path
import core,mp3_distribution,multipart_distribution as multi
class DeliveryTests(unittest.TestCase):
 def test_mp3_real_encoder_cache_and_original(self):
  source=core.BASE/'verification/audio-comparison/original-Ana.wav';before=source.read_bytes()
  entry={'id':'sample','path':'audio/sample.wav','sha256':core.digest(before)}
  with tempfile.TemporaryDirectory() as d:
   cache=Path(d);a,data=mp3_distribution.convert(entry,source,cache)
   b,data2=mp3_distribution.convert(entry,source,cache)
   self.assertEqual(data,data2);self.assertEqual(a,b);self.assertLess(len(data),len(before)/4)
   self.assertEqual(a['mime_type'],'audio/mpeg');self.assertEqual(source.read_bytes(),before)
   self.assertEqual(core.digest(data),a['sha256'])
   m={'audio':[entry],'compatibility':{'min_app_version':'0.11.0','required_features':[]}}
   # Use proper path to the existing fixture for the conversion integration.
   m['audio'][0]['path']='audio/original-Ana.wav'
   mp3_distribution.encode_manifest(m,source.parent,cache)
   self.assertEqual(m['compatibility']['min_app_version'],'0.11.0')
   self.assertIn('mp3-audio-v1',m['compatibility']['required_features'])
 def test_parts_roundtrip_and_rejections(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);bundle=root/'map.zip'
   with zipfile.ZipFile(bundle,'w') as z:z.writestr('manifest.json',b'0123456789'*100)
   folder=root/'parts';m=multi.split(bundle,folder,'map','0.1.0',100)
   self.assertEqual(multi.verify(folder,expected_part_size=100),m)
   rebuilt=b''.join((folder/p['path']).read_bytes() for p in m['parts'])
   self.assertEqual(rebuilt,bundle.read_bytes())
   path=folder/m['parts'][0]['path'];original=path.read_bytes();path.write_bytes(b'x'+original[1:])
   with self.assertRaisesRegex(ValueError,'Hash'):multi.verify(folder,expected_part_size=100)
   path.write_bytes(original);m['parts'][0]['path']='../map.zip';(folder/'distribution.json').write_bytes(core.encoded(m))
   with self.assertRaises(ValueError):multi.verify(folder,expected_part_size=100)
