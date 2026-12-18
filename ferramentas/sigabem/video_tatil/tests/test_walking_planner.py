import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from mission_exchange import encode,uid
from tatil.missions import MissionStore
from tatil.walking import WalkingStore,validate_bundle,make_mission
from tatil.walking_planner import WalkingPlanner

def geo(revision=7):
    return dict(type='FeatureCollection',features=[dict(type='Feature',id='poi/'+str(i),geometry=dict(type='Point',coordinates=[-43.13+i*.0001,-22.9]),properties=dict(name='Ponto '+str(i),private_note='não exportar')) for i in range(4)],gragoata=dict(coordinate_system='EPSG:4326',project=dict(id='test-project',name='Base sintética',revision=revision)))

class WalkingPlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.walk=WalkingStore(root/'walking');self.tactile=MissionStore(root/'missions');self.bridge=Mock();self.plan=WalkingPlanner(self.walk,self.tactile,self.bridge)
        self.base=self.plan.import_base(encode(geo()));self.points=self.base['points']
    def req(self):
        return dict(id=uid(),base_id=self.base['id'],title='Missão sintética',operator=dict(name='Equipe'),submode='general_circulation',start=self.points[0]['id'],end=self.points[3]['id'],waypoints=[self.points[2]['id'],self.points[1]['id']],return_contact=dict(email='retorno@example.org'),instructions='Conferir entradas e seguir passagens na ordem.',suggested_path=dict(type='LineString',coordinates=[self.points[0]['coordinates'],self.points[3]['coordinates']]))
    def test_preview_no_mission_write_and_no_tactile_network_required(self):
        r=self.plan.preview(self.req())
        self.assertEqual(self.walk.list_missions(),[])
        self.assertEqual(r['mission']['planned']['waypoints'],[self.points[2],self.points[1]])
        self.bridge.assert_not_called()
    def test_create_retry_and_export_contract_and_snapshot(self):
        req=self.req();a=self.plan.create(req)['mission'];self.assertEqual(a,self.plan.create(req)['mission'])
        raw=self.plan.export(dict(mission_ids=[a['id']]))
        b=validate_bundle(raw);self.assertEqual(b['missions'],[a]);self.assertNotIn('private_note',str(b['geojson']))
        self.assertEqual(raw,self.plan.export(dict(mission_ids=[a['id']])))
        self.plan.import_base(encode(geo(8)));self.assertEqual(b['missions'][0]['map_revision'],7)
        self.assertEqual(len(self.walk.list_missions()),1)
    def test_manual_points_closed_walk_and_no_feature_id(self):
        req=self.req();req.update(manual_points=[dict(id='manual-test',label='Portão',coordinates=[-43.12,-22.91])],start='manual-test',end='manual-test')
        for mode in ('accessible_path','general_circulation'):
            req['submode']=mode;r=self.plan.preview(req)['mission'];self.assertEqual(r['planned']['start'],r['planned']['end']);self.assertNotIn('feature_id',r['planned']['start'])
    def test_reject_invalid_plan_without_partial_writes(self):
        for change in (dict(waypoints=[self.points[0]['id']]*2),dict(manual_points=[dict(id='manual-x',label='x',coordinates=[0,float('nan')])]),dict(suggested_path=dict(type='LineString',coordinates=[[0,0]])),dict(operator=dict(name=''))):
            req=self.req();req.update(change)
            with self.assertRaises(ValueError):self.plan.create(req)
        self.assertEqual(self.walk.list_missions(),[])
    def test_same_id_changed_content_is_conflict(self):
        req=self.req();self.plan.create(req);req['instructions']='Outro conteúdo'
        with self.assertRaisesRegex(ValueError,'outro conteúdo'):self.plan.create(req)
        self.assertEqual(len(self.walk.list_missions()),1)
        req=self.req();req.pop('id')
        with self.assertRaisesRegex(ValueError,'prévia'):self.plan.create(req)
    def test_export_legacy_missing_link_and_mixed_bases_blocked(self):
        req=self.req();one=self.plan.create(req)['mission']
        otherbase=self.plan.import_base(encode(geo(8)));req=self.req();req['base_id']=otherbase['id'];two=self.plan.create(req)['mission']
        with self.assertRaisesRegex(ValueError,'mesma base'):self.plan.export(dict(mission_ids=[one['id'],two['id']]))
        legacy=copy.deepcopy(one);legacy['id']=uid();self.walk.save_mission(legacy,legacy['project_id'],legacy['map_revision'])
        with self.assertRaisesRegex(ValueError,'incorporação'):self.plan.export(dict(mission_ids=[legacy['id']]))
        self.assertEqual(len(self.walk.list_missions()),3)
    def test_source_and_manual_identity_cannot_be_spoofed(self):
        req=self.req();req['start']='poi/0'
        with self.assertRaises(ValueError):self.plan.create(req)
        req=self.req();req['manual_points']=[dict(id='manual-x',label='a',coordinates=[0,0]),dict(id='manual-x',label='b',coordinates=[1,1])]
        with self.assertRaises(ValueError):self.plan.create(req)
    def test_bases_without_points_support_manual_coordinates(self):
        obj=geo();obj['features']=[];b=self.plan.import_base(encode(obj));self.assertEqual(b['points'],[])
        req=self.req();req.update(base_id=b['id'],manual_points=[dict(id='manual-only',label='Ponto livre',coordinates=[0,0])],start='manual-only',end='manual-only',waypoints=[])
        self.assertEqual(self.plan.create(req)['mission']['planned']['start']['coordinates'],[0,0])
    def test_display_name_and_existing_tactile_snapshot(self):
        obj=geo();obj['features'][0]['properties']={'display_name':'Portão reconhecível'}
        imported=self.plan.import_base(encode(obj));self.assertEqual(imported['points'][0]['label'],'Portão reconhecível')
        base=dict(id='base-existing',project_id='test-project',project_name='Base já arquivada',map_revision=3,geojson=self.base['geojson'],segments=[])
        with self.tactile.db() as db:self.tactile.put(db,'base',base)
        req=self.req();req['base_id']='tactile:base-existing';m=self.plan.create(req)['mission']
        b=validate_bundle(self.plan.export(dict(mission_ids=[m['id']])))
        self.assertEqual(b['missions'][0]['map_revision'],3)
        self.assertEqual(self.tactile.detail('base','base-existing'),base)

if __name__=='__main__':unittest.main()
