import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,uid,Problem
from editor_packager_readiness import report

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name));self.store.operate({'id':uid(),'changes':[
            {'id':'n1','kind':'node','data':{'coordinate':[0,0]}},{'id':'n2','kind':'node','data':{'coordinate':[.001,0]}},
            {'id':'ramp','kind':'feature','layer_id':'rotas','data':{'type':'route','nodeA':'n1','nodeB':'n2','rampa':True,'piso_tatil':True,'geometry':{'type':'LineString','coordinates':[[0,0],[.001,0]]}}}]})
    def tearDown(self):self.temp.cleanup()
    def test_read_only_ramp_missing_direction_and_separate_end_alerts(self):
        state=self.store.state();before=copy.deepcopy(state);result=report(state)
        self.assertEqual(state,before);self.assertEqual(self.store.state(),before);self.assertTrue(result['read_only']);self.assertFalse(result['physical_approval_granted'])
        fields={i['field']:i for i in result['issues']};self.assertEqual(fields['slope_direction']['policy'],'require_resolution');self.assertIn('warning_tactile_paving_a',fields);self.assertIn('warning_tactile_paving_b',fields)
    def test_present_end_does_not_fill_other_end_or_clear_different_floor_condition(self):
        state=self.store.state();route=next(e for e in state['entities'] if e['id']=='ramp');route['data'].update(slope_direction='forward',warning_tactile_paving_a=False,floor_condition='Piso sintético íntegro')
        fields={i['field'] for i in report(state)['issues']};self.assertNotIn('slope_direction',fields);self.assertNotIn('warning_tactile_paving_a',fields);self.assertIn('warning_tactile_paving_b',fields);self.assertIn('tactile_condition',fields);self.assertNotIn('floor_condition',fields)
    def test_mutually_exclusive_kind_and_single_step_count_are_explicit(self):
        state=self.store.state();route=next(e for e in state['entities'] if e['id']=='ramp');route['data']['escada']=True
        fields={i['field'] for i in report(state)['issues']};self.assertIn('segment_kind',fields);self.assertIn('step_count',fields)
    def test_geometry_alone_never_creates_native_link(self):
        state=self.store.state();route=next(e for e in state['entities'] if e['id']=='ramp');route['data'].pop('nodeB')
        self.assertTrue(any(i['field']=='nodeB' for i in report(state)['issues']))
    def test_invalid_new_fields_do_not_commit_or_change_revision(self):
        before=self.store.state();entity=next(e for e in before['entities'] if e['id']=='ramp')
        for field,value in (('step_count',True),('step_count',0),('step_count',1.5),('tactile_defect','true'),('floor_condition',{}),('tactile_condition','x'*2001)):
            changed=copy.deepcopy(entity);changed['expected_rev']=entity['rev'];changed['data'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(Problem):self.store.operate({'id':uid(),'changes':[changed]})
            self.assertEqual(self.store.state(),before)
