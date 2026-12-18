import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem,uid
import orientation_transitions as ot

class Transitions(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name))
        self.routes=[]
        for i,tactile in [(0,True),(1,False)]:
            id='r'+str(i);self.op([{'id':id,'kind':'feature','layer_id':'rotas','expected_rev':0,'data':{'type':'route','geometry':{'type':'LineString','coordinates':[[-43.134,-22.9+i*.0001],[-43.133,-22.9+i*.0001]]},'caminho':True,'piso_tatil':tactile,'acessivel':tactile,'status':'proposto pela coordenação'}}]);self.routes.append(id)
    def tearDown(self):self.tmp.cleanup()
    def op(self,changes):return self.store.operate({'id':uid(),'changes':changes,'expected_project_revision':self.store.state()['project']['revision']})
    def es(self):return {e['id']:e for e in self.store.state(True)['entities']}
    def data(self):
        es=self.es();return {'type':'orientation_transition','schema_version':1,'contract_version':ot.CONTRACT,'name':'Transição','transition_kind':'mode_change','from_mode':'tactile_follow','to_mode':'metric_guidance','anchors':{'from':ot.make_anchor(es['r0'],.5,'forward'),'to':ot.make_anchor(es['r1'],0,'forward')},'reference_kind':'operational','reference_description':'Referência a conferir','surface':'Pedra','risks':[],'evidence':[],'pending_notes':['Medida pendente'],'vehicle_risk':'unknown','review_status':'draft','connection_review_status':'pending','physical_passage_confirmed':False,'distance':{'value_m':None,'source':'unknown','uncertainty_m':None,'review_status':'draft'}}
    def save(self,d):return self.op([{'id':'transition','kind':'source','layer_id':None,'expected_rev':self.es().get('transition',{}).get('rev',0),'data':d}])
    def approved(self):
        d=self.data();d.update(review_status='approved',connection_review_status='confirmed',physical_passage_confirmed=True,reviewed_by='Revisor',reviewed_at='2026-11-14T12:00:00Z',evidence=['Conferência humana'],pending_notes=[]);d['distance']={'value_m':5,'source':'field','uncertainty_m':1,'review_status':'reviewed'};return d
    def test_draft_never_operational_or_changes_graph(self):
        before={k:copy.deepcopy(v) for k,v in self.es().items() if v['kind'] in ['feature','node']};self.save(self.data());after=self.es();self.assertEqual(before,{k:v for k,v in after.items() if v['kind'] in ['feature','node']});self.assertFalse(ot.evaluate(after['transition']['data'],after)['operational'])
    def test_no_auto_approval_from_distance(self):
        d=self.data();d['review_status']='approved'
        with self.assertRaises(Problem):self.save(d)
    def test_approval_and_source_edit_becomes_stale_without_rewriting_history(self):
        self.save(self.approved());before=self.es()['transition'];r=self.es()['r0'];d=copy.deepcopy(r['data']);d['geometry']['coordinates'][-1][0]+=.0001;self.op([{'id':r['id'],'expected_rev':r['rev'],'data':d}]);es=self.es();self.assertEqual(es['transition'],before);self.assertEqual(ot.evaluate(before['data'],es)['effective_status'],'stale');self.assertFalse(ot.evaluate(before['data'],es)['operational'])
    def test_false_accessibility_never_promoted(self):
        self.save(self.data());self.assertFalse(self.es()['r1']['data']['acessivel']);self.assertFalse(self.es()['r1']['data']['piso_tatil'])
    def test_invalid_fraction_rejected(self):
        d=self.data();d['anchors']['from']['fraction']=1.1
        with self.assertRaises(Problem):self.save(d)
    def test_approved_edit_requires_draft(self):
        self.save(self.approved());d=copy.deepcopy(self.es()['transition']['data']);d['name']='Outro'
        with self.assertRaises(Problem):self.save(d)
        d['review_status']='draft';self.save(d);self.assertEqual(self.es()['transition']['data']['review_status'],'draft')
    def test_missing_uncertainty_cannot_be_approved(self):
        d=self.approved();d['distance']['uncertainty_m']=None
        with self.assertRaises(Problem):self.save(d)
    def test_reverse_does_not_invert_fraction(self):
        r=self.es()['r0'];a=ot.make_anchor(r,.25,'reverse');self.assertEqual(a['fraction'],.25);self.assertEqual(ot.point(r,.25),ot.point(r,a['fraction']))
    def test_tactile_attribute_conflict_blocks_operational(self):
        d=self.approved();d['to_mode']='tactile_follow'
        with self.assertRaises(Problem):self.save(d)
    def test_hash_changes_with_surface_even_when_geometry_same(self):
        r=self.es()['r0'];modified=copy.deepcopy(r);modified['data']['piso']='Pedra';self.assertNotEqual(ot.segment_hash(r),ot.segment_hash(modified));self.assertEqual(ot.digest(r['data']['geometry']),ot.digest(modified['data']['geometry']))
    def test_export_roundtrip_preserves_transition(self):
        self.save(self.data());export=json.loads(json.dumps(self.store.geojson()));self.assertTrue(any(e.get('data',{}).get('type')=='orientation_transition' for e in export['gragoata']['records']))

    def test_editorial_approval_does_not_certify_physical_guidance(self):
        d=self.data();d.update(review_status='approved',approval_scope='topology_and_route_logic',connection_review_status='confirmed',reviewed_by='Ricardo',reviewed_at='2026-11-14T12:00:00Z',evidence=['Aprovação editorial explícita'])
        self.save(d);assessment=ot.evaluate(self.es()['transition']['data'],self.es());self.assertEqual(assessment['effective_status'],'approved');self.assertFalse(assessment['operational']);self.assertIsNone(self.es()['transition']['data']['distance']['uncertainty_m']);self.assertFalse(self.es()['transition']['data']['physical_passage_confirmed'])
    def test_editorial_approval_requires_confirmed_connection(self):
        d=self.data();d.update(review_status='approved',approval_scope='topology_and_route_logic',reviewed_by='Ricardo',reviewed_at='2026-11-14T12:00:00Z',evidence=['Pedido'])
        with self.assertRaises(Problem):self.save(d)

if __name__=='__main__':unittest.main()
