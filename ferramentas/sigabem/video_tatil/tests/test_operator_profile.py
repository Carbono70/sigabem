import copy,tempfile,unittest
from pathlib import Path
from mission_exchange import encode,decode,pack,unpack
from tatil.operator_profile import validate_profile,collector_summary,valid_email
from tatil.missions import MissionStore
from tatil.walking import WalkingStore,make_mission
from tools.modes_examples import synthetic_map,request,evidence,result_zip
from tools.walking_examples import request as walk_request,evidence as walk_evidence,result_zip as walk_zip
from tests.test_missions import evidence as old_evidence,photo,approval

PROFILE={'email':'coletor@example.org','name':'Pessoa de campo'}

class OperatorProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def test_email_and_profile_validation_no_mutation(self):
        for email in ['pessoa@example.org','a+b@sub.example.org','UPPER@EXAMPLE.ORG',"a'b@example.org"]:self.assertTrue(valid_email(email))
        for email in [' a@example.org','a@example.org ','a@@example.org','a@localhost','a@-bad.org','.a@example.org','a..b@example.org','a@bad_.org','a\n@example.org','é@example.org','a'*65+'@example.org',None]:self.assertFalse(valid_email(email),email)
        for p in [PROFILE,{'email':'UPPER@EXAMPLE.ORG'}]:
            e={'operator_profile':copy.deepcopy(p)};self.assertEqual(validate_profile(e),p);self.assertEqual(e,{'operator_profile':p})
        for p in [None,{},[],{'email':'bad'},{'email':'a@b.org','name':''},{'email':'a@b.org','name':None},{'email':'a@b.org','extra':True},{'email':'a@b.org','name':'a\nb'}]:
            with self.assertRaises(ValueError):validate_profile({'operator_profile':p})
        self.assertIsNone(validate_profile({}));self.assertFalse(collector_summary({})['provided'])
    def tactile(self,version,profile=True):
        store=MissionStore(self.root/('tatil-'+str(version)));base=store.import_map(encode(synthetic_map()));req=request(base,mode='sequence' if version==3 else 'single');req['module_version']=version
        m=store.save_mission(req);store.export_mission(m['id']);m=store.detail('mission',m['id'])
        if version==3:e,files=evidence(m)
        else:e=old_evidence(m);files={'media/inicio.png':photo(),'media/fim.png':photo()}
        if profile:e['operator_profile']=copy.deepcopy(PROFILE)
        raw=pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),**files},module_version=version)
        return store,m,e,files,raw
    def test_all_tactile_versions_profile_and_legacy(self):
        for v in (1,2,3):
            with self.subTest(version=v):
                store,m,e,files,raw=self.tactile(v);frozen=copy.deepcopy(m);before=store.summary();store.receive(raw);self.assertEqual(before,store.summary());received=store.receive(raw,False)
                for row in received['executions']:
                    ev=store.detail('execution',row['id'])['evidence'];self.assertEqual(ev['operator_profile'],PROFILE);self.assertEqual(ev['operator_id'],m['operator']['id'])
                self.assertEqual(store.detail('mission',m['id']),frozen)
                self.assertEqual(store.receive(raw,False)['duplicates'],len(received['executions']))
                e['operator_profile']['email']='other@example.org'
                changed=pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),**files},module_version=v)
                with self.assertRaises(ValueError):store.receive(changed,False)
                # Exported review preserves both the collector and technical recipient.
                key=received['executions'][0]['id'];stored=store.detail('execution',key);store.review(key,approval(stored,changes={}))
                _,rf=unpack(store.review_package(key));report=decode(rf['review.json']);self.assertEqual(report['collector']['profile'],PROFILE);self.assertEqual(report['mission']['operator'],m['operator'])
    def test_invalid_tactile_profile_rejected_before_import(self):
        for v in (1,2,3):
            store,m,e,files,_=self.tactile(v);e['operator_profile']={'email':'bad'}
            raw=pack(m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),**files},module_version=v)
            with self.assertRaises(ValueError):store.receive(raw,False)
            self.assertFalse(store.summary()['executions'])
    def test_walking_profile_identity_and_report(self):
        store=WalkingStore(self.root/'walking');m=make_mission(walk_request(),'project',1);e,files=walk_evidence(m);e['operator_profile']={'email':'UPPER@EXAMPLE.ORG'};raw=walk_zip(m,e,files)
        store.receive(raw,False);self.assertEqual(store.detail(e['id'])['collector']['label'],'UPPER@EXAMPLE.ORG');self.assertEqual(store.detail(e['id'])['evidence'],e)
        self.assertEqual(store.summary()['executions'][0]['collector']['profile'],e['operator_profile'])
        e['operator_profile']['email']='different@example.org'
        with self.assertRaises(ValueError):store.receive(walk_zip(m,e,files),False)

if __name__=='__main__':unittest.main()
