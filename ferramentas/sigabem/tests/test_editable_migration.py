import copy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from migrate_editable import convert_feature, derived_id, plan, MARKER, SNAPSHOT, SOURCE, SOURCE_SHA
from server import file_sha

class EditableMigration(unittest.TestCase):
    def feature(self, **props):
        return {'type':'Feature','id':'source/poi-1','geometry':{'type':'Point','coordinates':[-43.13,-22.89]},'properties':{'building_id':'poi-1','validation_layer_path':'points','name':'Nome','notes':'Original','nested':{'unknown':[1,2]},**props}}
    def test_source_ids_geometry_and_all_metadata(self):
        f=self.feature();before=copy.deepcopy(f);r=convert_feature(f)
        self.assertEqual(f,before);self.assertEqual(r[0]['id'],f['id']);self.assertEqual(r[0]['data']['source_properties'],f['properties']);self.assertEqual(r[0]['data']['geometry'],f['geometry'])
        self.assertEqual(r[1]['data']['feature_id'],f['id']);self.assertEqual(r[1]['id'],derived_id('label',f['id']))
    def test_label_manual_position_and_text(self):
        r=convert_feature(self.feature(map_label='  Minha legenda  ',map_label_position=[-43.14,-22.88]))
        self.assertEqual(r[1]['data']['text'],'Minha legenda');self.assertEqual(r[1]['data']['geometry']['coordinates'],[-43.14,-22.88]);self.assertEqual(r[1]['data']['offsetX'],0)
    def test_hidden_and_automatic_labels(self):
        self.assertEqual(len(convert_feature(self.feature(map_label=''))),1)
        r=convert_feature(self.feature(short_name='Curto'))[1]['data'];self.assertEqual(r['text'],'Curto');self.assertEqual(r['offsetX'],14);self.assertEqual(r['offsetY'],-10)
    def test_excluded_route_and_supervision(self):
        for path in ['paths','paths/photos','paths/executions','supervision']:
            self.assertEqual(convert_feature(self.feature(validation_layer_path=path)),[])
    def test_completed_migration_never_replays(self):
        state={'entities':[{'id':MARKER,'deleted':True}]}
        changes,report=plan(state,{},{});self.assertEqual(changes,[]);self.assertTrue(report['already_migrated'])
    def test_collisions_refuse_overwrite(self):
        state={'entities':[{'id':'source/poi-1','deleted':False,'kind':'feature'}]}
        with self.assertRaisesRegex(ValueError,'sobrescrita'):plan(state,{'features':[self.feature()],'saved_at':''},{'features':[]})
    def test_verified_snapshot_current_counts(self):
        self.assertEqual(file_sha(SNAPSHOT),SOURCE_SHA)
        data=json.loads(SNAPSHOT.read_text(encoding='utf-8'))
        records=[r for f in data['features'] for r in convert_feature(f)]
        from collections import Counter
        self.assertEqual(dict(Counter(r['layer_id'] for r in records)),{'poi-simbolos':43,'poi-legendas':40,'edificacoes-contornos':30,'edificacoes-legendas':28})
        self.assertEqual(len(data['features']),1525);self.assertEqual(len(data['trash']),21)

if __name__=='__main__':unittest.main()
