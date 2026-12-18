import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server import Store,uid
class ShapeRotation(unittest.TestCase):
    def test_save_reopen_export_undo(self):
        fixture=json.loads(subprocess.check_output(['node','tests/test_shape_rotation.cjs','--fixture'],cwd=ROOT,encoding='utf-8'))
        with tempfile.TemporaryDirectory() as temp:
            s=Store(Path(temp));e={'id':'shape','kind':'feature','layer_id':'edificacoes-contornos','data':fixture['before']}
            before=s.operate({'id':uid(),'changes':[e]})['entities'][0]
            result=s.operate({'id':uid(),'changes':[{**before,'expected_rev':before['rev'],'data':fixture['after']}]})
            saved=next(e for e in Store(s.root).state()['entities'] if e['id']=='shape')
            self.assertEqual(saved['data'],fixture['after'])
            exported=next(f for f in s.geojson()['features'] if f['id']=='shape');self.assertEqual(exported['properties']['shape'],fixture['after']['shape'])
            s.undo({'operation_id':result['operation_id']});self.assertEqual(next(e for e in s.state()['entities'] if e['id']=='shape')['data'],fixture['before'])
