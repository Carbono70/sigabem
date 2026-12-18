import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server import Store,uid,dumps
class RampMarkers(unittest.TestCase):
    def test_layer_marker_export_import_and_undo(self):
        fixture=json.loads(subprocess.check_output(['node','-e',"const r=require('./web/ramp-markers.js'); console.log(JSON.stringify({layer:r.layer(),point:r.point([-43.132,-22.899]),icon:r.icon(),black:r.icon(true)}))"],cwd=ROOT,encoding='utf-8'))
        self.assertIn('%23FFD400',fixture['icon']);self.assertIn('%23111111',fixture['black'])
        with tempfile.TemporaryDirectory() as temp:
            s=Store(Path(temp)/'one');s.operate({'id':uid(),'changes':[fixture['layer']]})
            self.assertEqual(s.geojson(fixture['layer']['id'])['features'],[])
            op=s.operate({'id':uid(),'changes':[{'id':'marker','kind':'feature','layer_id':fixture['layer']['id'],'data':fixture['point']}]})
            exported=s.geojson('rotas-rua');f=next(f for f in exported['features'] if f['id']=='marker')
            self.assertEqual(f['properties']['symbol'],'ramp_trapezoid');self.assertTrue(f['properties']['rampa'])
            other=Store(Path(temp)/'two');raw=dumps(exported).encode();plan,_,_=other.import_plan(raw,'ramps.geojson')
            other.import_apply(raw,{'filename':'ramps.geojson','checksum':plan['checksum'],'expected_revision':plan['revision'],'confirm_collisions':True})
            self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='marker')['data'],fixture['point'])
            s.undo({'operation_id':op['operation_id']});self.assertEqual(s.geojson(fixture['layer']['id'])['features'],[])
