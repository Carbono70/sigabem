import copy
import unittest
from tatil.segment_record import draft,plan
from tatil.network_adjustment import fingerprint


class Store:
    def __init__(self):
        self.e=dict(id='e',project_id='p',evidence_hash='hash',evidence=dict(mission_id='m',segment_id='s',segment_rev=1,direction='B-A',answers=dict(start_alert='present',end_alert='absent')),media=[],analyses=[],reviews=[dict(id='r',coordinator='Pessoa',counts=dict(direcional=5,alerta=2,indeterminado=0))],segment_number='1')
        self.m=dict(map_revision=4,segments=[dict(id='s',rev=1,attributes=dict(nodeA='a',nodeB='b'),geometry=dict(coordinates=[[-43.13,-22.90],[-43.1301,-22.90]]))])
    def detail(self,kind,key):return copy.deepcopy(self.e if kind=='execution' else self.m)
    def approved_payload(self,key):return copy.deepcopy(self.e),copy.deepcopy(self.m),copy.deepcopy(self.e['reviews'][-1])


class Bridge:
    def __init__(self):self.state=dict(project=dict(id='p',revision=4),entities=[dict(id='s',kind='feature',rev=1,deleted=False,data=dict(type='route'))])
    def request(self,path):return copy.deepcopy(self.state)


class RecordTests(unittest.TestCase):
    def test_draft_preserves_direction_and_unknowns(self):
        store=Store();before=fingerprint(store.e);r=draft(store,'e')
        self.assertEqual(r['endpoints']['B']['alert_arrangement']['value'],'present')
        self.assertIsNone(r['lengths']['automatic']['value']);self.assertEqual(r['observed']['occurrences'],[])
        self.assertEqual(fingerprint(store.e),before)
    def test_additive_operation_only(self):
        s=Store();p=plan(Bridge(),s,'e',draft(s,'e'))
        self.assertEqual(len(p['operation']['changes']),1)
        self.assertEqual(p['operation']['changes'][0]['kind'],'source')
        self.assertFalse(p['route_changed']);self.assertEqual(p['operation']['expected_project_revision'],4)
    def test_stale_revision_refused(self):
        s=Store();b=Bridge();b.state['project']['revision']=5
        with self.assertRaises(ValueError):plan(b,s,'e',draft(s,'e'))
    def test_adoption_requires_review(self):
        s=Store();r=draft(s,'e');r['adopted']={'colour':dict(value='red',source='reported',reference='photo',uncertainty=None)}
        with self.assertRaises(ValueError):plan(Bridge(),s,'e',r)

    def test_real_editor_operation_is_additive(self):
        import tempfile
        from pathlib import Path
        from tests.test_missions import seed_map,prepare,evidence,result_zip,approval
        from tatil.missions import MissionStore
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);editor=seed_map(root/'map');store=MissionStore(root/'tactile')
            base,m,_=prepare(store,editor.geojson())
            ev=evidence(m);store.receive(result_zip(m,ev),False)
            e=store.detail('execution',ev['id']);store.review(e['id'],approval(e))
            class LocalBridge:
                def request(self,path):return editor.state(all=True)
            bridge=LocalBridge();before=bridge.request('')['entities'];record=draft(store,e['id']);p=plan(bridge,store,e['id'],record)
            editor.operate(p['operation']);after=bridge.request('')['entities']
            old=next(x for x in before if x['id']=='segment-demo');new=next(x for x in after if x['id']=='segment-demo')
            self.assertEqual(old,new);self.assertTrue(any(x['data'].get('schema')=='gragoata.tactile-segment/1' for x in after))

if __name__=='__main__':unittest.main()
