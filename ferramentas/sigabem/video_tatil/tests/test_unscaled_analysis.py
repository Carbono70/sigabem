import hashlib, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from tatil.pipeline import analyze, ALGORITHM
from tatil.reports import effective, render_pdf

class UnscaledAnalysisTests(unittest.TestCase):
    def test_pdf_omits_metric_length_without_scale(self):
        counts={'direcional':8,'alerta':2,'indeterminado':0}
        result={'settings':{'tile_cm':None,'segment':'test'},'counts':counts,'blocks':[],
                'video':{'source_name':'test.webm'},'processing_seconds':1,'algorithm':ALGORITHM,
                'warnings':[],'limitations':[],'run_id':'unscaled'}
        captured=[]
        class FakeDocument:
            def __init__(self,path,**kwargs):self.path=Path(path)
            def build(self,story,**kwargs):
                captured.extend(getattr(item,'text','') for item in story)
                self.path.write_bytes(b'fixture')
        with tempfile.TemporaryDirectory() as temp,patch('tatil.reports.SimpleDocTemplate',FakeDocument):
            render_pdf(result,temp)
        text=' '.join(captured)
        self.assertIn('Comprimento em metros não calculado',text)
        self.assertNotIn('m</b>',text)

    def test_missing_scale_has_no_nominal_length_after_review(self):
        counts={'direcional':8,'alerta':2,'indeterminado':0}
        result={'settings':{'tile_cm':None},'counts':counts,'blocks':[{'id':'T1','counts':counts}]}
        view=effective(result,{'revision':0,'blocks':{}})
        self.assertIsNone(view['directional_nominal_m'])
        result['settings']['tile_cm']=30
        self.assertEqual(effective(result,{'revision':0,'blocks':{}})['directional_nominal_m'],2.4)

    def test_unscaled_cache_is_separate_from_measured_analysis(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);video=root/'input.mp4';video.write_bytes(b'fixture')
            settings={'algorithm':ALGORITHM,'sample_fps':2.0,'tile_cm':None,'segment':'test'}
            digest=hashlib.sha256(b'fixture').hexdigest()
            key=digest[:16]+'-'+hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()[:8]
            run=root/key;run.mkdir();(run/'result.json').write_text(json.dumps({'run_id':key,'directional_nominal_m':None}))
            with patch('tatil.pipeline.probe',return_value={}),patch('tatil.pipeline.decode',side_effect=AssertionError('Cache deve ser reutilizado')):
                result,_=analyze(video,root,'test',tile_cm=None)
            self.assertIsNone(result['directional_nominal_m'])
            self.assertTrue(result['cache_hit'])
