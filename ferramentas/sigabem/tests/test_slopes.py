import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,dumps

class SlopesPersistence(unittest.TestCase):
    def test_edit_export_restore_undo_and_unrelated_records(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Store(Path(temp)/'one')
            route={'id':'route','kind':'feature','layer_id':'rotas','data':{'type':'route','caminho':True,'observacoes':'Preservar','geometry':{'type':'LineString','coordinates':[[-43.13,-22.89],[-43.1301,-22.8901],[-43.1302,-22.89]]}}}
            store.operate({'id':uid(),'changes':[route]})
            before={e['id']:e for e in store.state()['entities']}
            edited=copy.deepcopy(before['route']);edited['data'].update(slope_grade='moderado',slope_direction='reverse')
            result=store.operate({'id':uid(),'changes':[{**edited,'expected_rev':edited['rev']}]})
            after={e['id']:e for e in Store(store.root).state()['entities']}
            self.assertEqual(after['route']['data']['geometry'],before['route']['data']['geometry'])
            for key in before:
                if key!='route':self.assertEqual(before[key],after[key])
            exported=store.geojson();feature=next(f for f in exported['features'] if f['id']=='route')
            self.assertEqual(feature['properties']['slope_grade'],'moderado');self.assertEqual(feature['properties']['slope_direction'],'reverse')
            other=Store(Path(temp)/'two');raw=dumps(exported).encode();plan,_,_=other.import_plan(raw,'slopes.geojson')
            other.import_apply(raw,{'filename':'slopes.geojson','expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
            self.assertEqual(next(e for e in other.state()['entities'] if e['id']=='route')['data'],after['route']['data'])
            backup=store.backup();self.assertEqual(store.restore_test(backup)['revision'],store.state()['project']['revision'])
            undo=store.undo({'operation_id':result['operation_id']})
            self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='route')['data'],before['route']['data'])
            store.undo({'operation_id':undo['operation_id']})
            self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='route')['data'],after['route']['data'])

if __name__=='__main__':unittest.main()
