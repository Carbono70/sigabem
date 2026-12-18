import tempfile,unittest,subprocess,re
from pathlib import Path
import numpy as np
import soundfile as sf
import core,mp3_distribution as mp

class CompactDeliveryTests(unittest.TestCase):
    def test_a2_a3_real_encoding_matches_declared_bitrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.wav'
            sf.write(source,np.sin(np.arange(22050)*2*np.pi*440/44100)*.1,44100,subtype='PCM_16')
            raw=source.read_bytes();entry={'id':'synthetic','path':'audio/source.wav','sha256':core.digest(raw),'text':'Synthetic fixture'}
            encoder=core.BASE.parents[3]/'runtime/packages/vistoria/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
            for profile in (mp.A2_PROFILE,mp.A3_PROFILE):
                out,data=mp.convert(entry,source,root/'cache',profile)
                target=root/'cache'/Path(out['path']).name
                probe=subprocess.run([str(encoder),'-hide_banner','-i',str(target),'-f','null','-'],capture_output=True,text=True,check=True)
                match=re.search(r'Audio: mp3[^\n]*?, (\d+) Hz, mono[^\n]*?, (\d+) kb/s',probe.stderr)
                self.assertIsNotNone(match)
                self.assertEqual(tuple(map(int,match.groups())),(44100,profile['bitrate_kbps']))
                self.assertEqual(source.read_bytes(),raw)
                self.assertAlmostEqual(out['duration_seconds'],.5,places=5)
    def test_compact_copy_preserves_source_duration_channels_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.wav'
            sf.write(source,np.sin(np.arange(8819)*2*np.pi*440/44100)*.1,44100,subtype='PCM_16')
            original=source.read_bytes();entry={'id':'synthetic','path':'audio/source.wav','sha256':core.digest(original),'text':'Synthetic audio fixture'}
            out,data=mp.convert(entry,source,root/'cache',mp.COMPACT_PROFILE)
            decoded,rate=sf.read(root/'cache'/Path(out['path']).name,always_2d=True)
            self.assertEqual(rate,22050);self.assertEqual(decoded.shape[1],1)
            self.assertAlmostEqual(len(decoded)/rate,8819/44100,delta=1/22050)
            self.assertEqual(source.read_bytes(),original)
            again,raw=mp.convert(entry,source,root/'cache',mp.COMPACT_PROFILE)
            self.assertEqual(raw,data);self.assertEqual(again['sha256'],out['sha256'])
