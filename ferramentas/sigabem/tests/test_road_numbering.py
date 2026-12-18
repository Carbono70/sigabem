"""Street numbering must not consume, collide with, or rewrite segment IDs."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid,dumps

class RoadNumbering(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/'one')
    def tearDown(self):self.tmp.cleanup()
    def route(self,road=False,**extras):
        return {'id':uid(),'kind':'feature','layer_id':'rotas','expected_rev':0,'data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.132,-22.898],[-43.131,-22.899]]},'rua':road,'piso_tatil':not road,'status':'proposto por IA',**extras}}
    def op(self,*rows):return self.s.operate({'id':uid(),'changes':list(rows)})
    def test_independent_sequences_and_existing_records(self):
        a=self.op(self.route())['entities'][0]
        b=self.op(self.route(True))['entities'][0]
        c=self.op(self.route())['entities'][0]
        d=self.op(self.route(True))['entities'][0]
        self.assertEqual([a['data']['number'],b['data']['number'],c['data']['number'],d['data']['number']],[1,1,2,2])
        self.assertEqual(b['data']['number_namespace'],'road')
        reopened=Store(self.root/'one');self.assertEqual(next(e for e in reopened.state()['entities'] if e['id']==a['id']),a)
        self.assertEqual(self.op(self.route(True))['entities'][0]['data']['number'],3)
    def test_reject_overlap_flags_atomically(self):
        with self.assertRaises(Problem):self.op(self.route(True),self.route(True,piso_tatil=True))
        self.assertEqual(self.s.state()['project']['revision'],0)
        self.assertEqual(self.op(self.route(True))['entities'][0]['data']['number'],1)
    def test_collision_within_series_and_separate_series_allowed(self):
        self.op(self.route(number=1),self.route(True,number_namespace='road',number=1))
        with self.assertRaises(Problem):self.op(self.route(True,number_namespace='road',number=1))
        self.assertEqual(self.op(self.route(True))['entities'][0]['data']['number'],2)
    def test_copy_split_undo_retains_series(self):
        original=self.op(self.route(True))['entities'][0]
        children=[]
        for _ in range(2):
            d=copy.deepcopy(original['data']);d.pop('number');children.append(self.route(True,**{k:v for k,v in d.items() if k!='rua'}))
        result=self.op({**original,'expected_rev':original['rev'],'deleted':True},*children)
        self.assertEqual([e['data']['number'] for e in result['entities']],[1,2,3])
        self.s.undo({'operation_id':result['operation_id']})
        active=[e for e in self.s.state()['entities'] if e['kind']=='feature']
        self.assertEqual([(e['id'],e['data']['number_namespace'],e['data']['number']) for e in active],[(original['id'],'road',1)])
    def test_geojson_and_portable_roundtrip(self):
        self.op(self.route(number=88),self.route(True,style={'color':'#FFD400','width':4,'dashed':True}))
        for suffix,raw in [('json',dumps(self.s.geojson()).encode()),('zip',self.s.portable(False))]:
            other=Store(self.root/suffix);plan,_,_=other.import_plan(raw,'roads.'+suffix)
            other.import_apply(raw,{'filename':'roads.'+suffix,'expected_revision':plan['revision'],'checksum':plan['checksum'],'confirm_collisions':True})
            expected=[e['data'] for e in self.s.state()['entities'] if e['kind']=='feature']
            actual=[e['data'] for e in other.state()['entities'] if e['kind']=='feature'];self.assertEqual(expected,actual)
            result=other.operate({'id':uid(),'changes':[self.route(),self.route(True)]})
            self.assertEqual([e['data']['number'] for e in result['entities']],[89,2])
    def test_existing_road_transferred_to_route_reserves_number(self):
        street=self.op(self.route(True))['entities'][0];before=copy.deepcopy(street)
        edited=copy.deepcopy(street);edited['expected_rev']=street['rev'];edited['data'].update(rua=False,caminho=True,number_namespace='route',number=8)
        moved=self.op(edited)['entities'][0]
        self.assertEqual(moved['id'],street['id']);self.assertEqual(moved['data']['geometry'],before['data']['geometry']);self.assertEqual(moved['data']['number_namespace'],'route')
        self.assertEqual(self.op(self.route())['entities'][0]['data']['number'],9)
        self.assertEqual(self.op(self.route(True))['entities'][0]['data']['number'],2)

if __name__=='__main__':unittest.main(verbosity=2)
