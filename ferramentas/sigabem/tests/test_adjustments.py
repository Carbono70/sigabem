import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid
class AdjustmentsHistory(unittest.TestCase):
    def test_ai_history_is_read_only_and_ignores_system_revisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(Path(tmp));route={'id':'ai','kind':'feature','layer_id':'rotas','data':{'type':'route','status':'proposto por IA','geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.131,-22.89]]}}}
            s.operate({'id':uid(),'actor':'IA — proposta para revisão de Ricardo','session':'ia-test','changes':[route]})
            original=s.state();self.assertEqual(original['adjustments']['ai_untouched'],['ai'])
            current=next(e for e in original['entities'] if e['id']=='ai');current['data']['style']={'dashed':True}
            s.operate({'id':uid(),'actor':'Ricardo','session':'codex-street-classification','changes':[{**current,'expected_rev':current['rev']}]})
            before=s.state();self.assertEqual(before['adjustments']['ai_untouched'],['ai'])
            for _ in range(3):self.assertEqual(s.state()['entities'],before['entities'])
            current=next(e for e in before['entities'] if e['id']=='ai');current['data']['piso']='Concreto'
            s.operate({'id':uid(),'actor':'Ricardo','session':'human-browser','changes':[{**current,'expected_rev':current['rev']}]})
            self.assertEqual(s.state()['adjustments']['ai_untouched'],[])
            self.assertEqual(Store(s.root).state()['adjustments']['ai_untouched'],[])
            current=next(e for e in s.state()['entities'] if e['id']=='ai');self.assertEqual(current['data']['status'],'proposto por IA')
