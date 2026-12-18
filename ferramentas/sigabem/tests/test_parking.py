import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server import Store,uid,dumps

class ParkingPersistence(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Store(Path(self.temp.name)/'one')
        parent=next(e for e in self.s.state()['entities'] if e['id']=='rotas-rua')
        parent['data']['name']='Ruas e Estacionamentos'
        self.layer={'id':'rotas-rua-estacionamento','kind':'layer','data':{'name':'estacionamento','parent':'rotas-rua','type':'mixed','purpose':'parking','visible':True,'locked':False,'opacity':1,'order':17.3}}
        self.op([{**parent,'expected_rev':parent['rev']},self.layer])
        script="globalThis.proj4=require('./web/vendor/proj4.js');require('./web/geometry.js');const p=require('./web/parking.js');console.log(JSON.stringify({point:p.point([-43.132,-22.899]),square:Geo.square([-43.132,-22.899],[-43.1319,-22.89895])}))"
        self.fixture=json.loads(subprocess.check_output(['node','-e',script],cwd=ROOT,encoding='utf-8'))
    def tearDown(self):self.temp.cleanup()
    def op(self,changes):return self.s.operate({'id':uid(),'changes':changes})
    def features(self):
        return [{'id':'pcd','kind':'feature','layer_id':self.layer['id'],'data':self.fixture['point']},{'id':'area','kind':'feature','layer_id':self.layer['id'],'data':{'type':'shape','geometry':self.fixture['square'],'shape':{'type':'square'},'name':'Área de estacionamento'}}]
    def test_empty_layer_and_export_metadata(self):
        self.assertEqual(self.s.geojson(self.layer['id'])['features'],[])
        exported=self.s.geojson('rotas-rua');layers={l['id']:l for l in exported['gragoata']['layers']}
        self.assertIn(self.layer['id'],layers);self.assertEqual(layers['rotas-rua']['data']['name'],'Ruas e Estacionamentos')
    def test_legacy_area_defaults_and_preserves_fill(self):
        created=self.op(self.features())
        area=next(e for e in created['entities'] if e['id']=='area')
        self.assertEqual(area['data']['style']['fill'],'#d9d9d9')
        self.assertNotIn('fill',next(e for e in created['entities'] if e['id']=='pcd')['data']['style'])
        for fill in ['#ae734c','#ffffff00']:
            area['data']['style']['fill']=fill
            area=self.op([{**area,'expected_rev':area['rev']}])['entities'][0]
            before=copy.deepcopy(area)
            del area['data']['style']['fill']
            area['data']['name']='Edição por aba antiga'
            result=self.op([{**area,'expected_rev':area['rev']}])
            area=result['entities'][0]
            self.assertEqual(area['data']['style']['fill'],fill)
            self.assertEqual(area['data']['geometry'],before['data']['geometry'])
            self.s.undo({'operation_id':result['operation_id']})
            area=next(e for e in self.s.state()['entities'] if e['id']=='area')
            self.assertEqual(area['data'],before['data'])
    def test_restore_and_other_layers_keep_original_style(self):
        area=self.features()[1]
        result=self.s.operate({'id':uid(),'changes':[area]},restore=True)
        self.assertNotIn('style',result['entities'][0]['data'])
        area=copy.deepcopy(area);area['id']='other';area['layer_id']='edificacoes-contornos'
        self.assertNotIn('style',self.op([area])['entities'][0]['data'])
    def test_parent_export_roundtrip_and_undo(self):
        road={'id':'road','kind':'feature','layer_id':'rotas','data':{'type':'route','rua':True,'geometry':{'type':'LineString','coordinates':[[-43.132,-22.899],[-43.1319,-22.899]]}}}
        walk=copy.deepcopy(road);walk['id']='walk';walk['data']['rua']=False;walk['data']['caminho']=True
        op=self.op(self.features()+[road,walk])
        self.assertEqual({f['id'] for f in self.s.geojson('rotas-rua')['features']},{'pcd','area','road'})
        exported=self.s.geojson(self.layer['id']);self.assertEqual({f['id'] for f in exported['features']},{'pcd','area'})
        p=next(f for f in exported['features'] if f['id']=='pcd');self.assertTrue(p['properties']['accessible_parking']);self.assertEqual(p['properties']['symbol'],'parking_pcd')
        other=Store(Path(self.temp.name)/'two');raw=dumps(exported).encode();plan,_,_=other.import_plan(raw,'parking.geojson');other.import_apply(raw,{'filename':'parking.geojson','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
        imported={e['id']:e for e in other.state()['entities']}
        saved={e['id']:e for e in self.s.state()['entities']}
        for e in self.features():self.assertEqual(imported[e['id']]['data'],saved[e['id']]['data'])
        self.s.undo({'operation_id':op['operation_id']});self.assertEqual(self.s.geojson(self.layer['id'])['features'],[])

if __name__=='__main__':unittest.main()

