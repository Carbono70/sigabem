import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from access_profile import validate
import test_locality_contract as fixture
from locality_records import export_state
from server import Problem

RECORD={'visual':{'status':'suitable','note':'Verificação fictícia da porta.','reviewed_at':'2026-11-22T01:00:00Z'}}

class AccessProfileTests(unittest.TestCase):
    setUp=fixture.LocalityContract.setUp
    tearDown=fixture.LocalityContract.tearDown
    op=fixture.LocalityContract.op
    entity=fixture.LocalityContract.entity
    place=fixture.LocalityContract.place
    edit=fixture.LocalityContract.edit

    def setup_door(self):
        self.op([self.place(),{'id':'door','kind':'feature','layer_id':'poi-simbolos','expected_rev':0,'data':{'type':'point','geometry':{'type':'Point','coordinates':[0,0]},'access_availability':'available'}},
            {'id':'service','kind':'relation','layer_id':None,'expected_rev':0,'data':{'type':'access_service','from':'door','to':'place','mode':'direct','review_status':'confirmed'}}])

    def test_editor_export_and_undo_preserve_the_profile_record(self):
        self.setup_door();result=self.op([self.edit('door',access_suitability=RECORD)])
        exported=export_state(self.store.state());self.assertEqual(exported['accesses'][0]['data']['access_suitability'],RECORD)
        self.store.undo({'operation_id':result['operation_id']});self.assertNotIn('access_suitability',self.entity('door')['data'])

    def test_invalid_known_evidence_is_rejected_atomically(self):
        self.setup_door();before=self.store.state()['project']['revision'];invalid=copy.deepcopy(RECORD);invalid['visual']['note']=''
        with self.assertRaises(Problem):self.op([self.edit('door',access_suitability=invalid)])
        self.assertEqual(self.store.state()['project']['revision'],before)

    def test_profile_observation_cannot_be_attached_to_a_locality(self):
        self.setup_door()
        with self.assertRaises(Problem):self.op([self.edit('place',access_suitability=RECORD)])

    def test_unknown_is_valid_but_does_not_become_suitable(self):
        record=copy.deepcopy(RECORD);record['visual'].update(status='unknown',note='')
        self.assertEqual(validate(record)['visual']['status'],'unknown')

    def test_invalid_date_profile_and_status_are_rejected(self):
        for key,value in (('reviewed_at','2026-11-22'),('reviewed_at',None),('status','accessible')):
            record=copy.deepcopy(RECORD);record['visual'][key]=value
            with self.assertRaises(ValueError):validate(record)
        with self.assertRaises(ValueError):validate({'mobility':RECORD['visual']})

if __name__=='__main__':unittest.main()
