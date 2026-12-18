import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from tatil.pipeline import analyze,ALGORITHM

class CacheTests(unittest.TestCase):
    def test_integer_and_float_sampling_reuse_same_result(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);video=root/'input.mp4';video.write_bytes(b'fixture')
            settings={'algorithm':ALGORITHM,'sample_fps':2.0,'tile_cm':25.0,'segment':'test'}
            digest=hashlib.sha256(b'fixture').hexdigest()
            key=digest[:16]+'-'+hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()[:8]
            run=root/key;run.mkdir();(run/'result.json').write_text(json.dumps({'counts':{'direcional':7},'run_id':key}),encoding='utf-8')
            with patch('tatil.pipeline.probe',return_value={}),patch('tatil.pipeline.decode',side_effect=AssertionError('Cache não deve decodificar')):
                for fps in [2,2.0]:
                    result,directory=analyze(video,root,'test',25,fps)
                    self.assertTrue(result['cache_hit']);self.assertEqual(directory,run.resolve())

if __name__=='__main__':unittest.main()
