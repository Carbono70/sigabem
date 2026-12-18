"""Local identities, idempotence and draft-only manifest preparation."""
import copy
import json
import threading
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import test_cuts as fixture
from novo_empacotador.workspace import Conflict, Workspace
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.package_preparation import identity, asset_requirements, map_information
from novo_empacotador.server import make_server


class PackagePreparationTests(unittest.TestCase):
    setUp=fixture.CutTests.setUp
    tearDown=fixture.CutTests.tearDown
    def adaptation(self):
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key'])
        return self.w.prepare_adaptation(story['key'])
    def prepare(self, version='1.0.0-rc.1', purpose='guidance'):
        return self.w.prepare_package(self.adaptation()['key'],'synthetic-package',version,purpose)

    def test_identity_and_source_are_frozen_without_approval(self):
        record=self.prepare();body=record['preparation'];draft=body['manifest_draft']
        self.assertEqual(draft['package_id'],'synthetic-package');self.assertEqual(draft['package_version'],'1.0.0-rc.1')
        self.assertEqual(draft['publication_status'],'draft');self.assertEqual(draft['schema_version'],2)
        self.assertEqual(body['state'],'draft_blocked');self.assertTrue(body['export_blocked'])
        self.assertFalse(body['approval_granted']);self.assertFalse(body['publication_performed'])
        self.assertTrue(all(r['status']=='draft' and not r['eligible'] for r in draft['routes']))
        self.assertNotIn('voice_info',draft);self.assertEqual(draft['audio'],[])

    def test_retry_is_idempotent_and_keeps_original_timestamp(self):
        first=self.prepare();second=self.prepare();self.assertEqual(first,second)
        self.assertEqual(first,self.w.package_preparation(first['key']))

    def test_same_identity_version_cannot_change_purpose(self):
        first=self.prepare()
        with self.assertRaises(Conflict):self.prepare(purpose='interface_test')
        self.assertEqual(first,self.w.package_preparation(first['key']))

    def test_new_version_preserves_old_and_keeps_draft_for_interface_purpose(self):
        one=self.prepare();two=self.prepare('1.0.0-rc.2','interface_test')
        self.assertNotEqual(one['key'],two['key']);self.assertEqual(two['preparation']['manifest_draft']['publication_status'],'draft')
        history=self.w.package_history('synthetic-package');self.assertEqual(len(history['revisions']),2)
        self.assertEqual(self.w.package_preparation(one['key']),one)

    def test_validation_rejects_unsafe_or_unsupported_identity_before_writes(self):
        for package,version,purpose in [('Upper','1','guidance'),('../bad','1','guidance'),('good','../1','guidance'),('good','1','approved'),('','1','guidance'),('a'*129,'1','guidance')]:
            with self.assertRaises(ConfigurationError):self.w.prepare_package('missing',package,version,purpose)
        self.assertFalse(list((self.w.root/'package_series').glob('*.json')))

    def test_changed_adaptation_cannot_reuse_claimed_version(self):
        first=self.prepare();old=self.w.read('adaptations',first['preparation']['adaptation_key'])
        legacy=self.w._adaptation_record(old['narrative_key'],'adaptation/1');self.w._write('adaptations',legacy['key'],legacy)
        with self.assertRaises(Conflict):self.w.prepare_package(legacy['key'],'synthetic-package','1.0.0-rc.1','guidance')

    def test_series_owner_cannot_move_to_another_configuration_identity(self):
        one=self.prepare();owner={'key':digest('synthetic-package'),'package_id':'synthetic-package','owner':{**one['preparation']['owner'],'configuration_id':'another'}}
        with self.assertRaises(Conflict):self.w._write('package_series',owner['key'],owner)

    def test_rehashed_modified_draft_is_rejected(self):
        record=self.prepare();record['preparation']['manifest_draft']['publication_status']='guidance';record['sha256']=digest(record['preparation'])
        self.w._path('package_preparations',record['key']).write_text(json.dumps(record),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.package_preparation(record['key'])

    def test_same_workspace_other_instance_preserves_registered_version(self):
        one=self.prepare();other=Workspace(self.w.root)
        two=other.prepare_package(one['preparation']['adaptation_key'],'synthetic-package','1.0.0-rc.1','guidance')
        self.assertEqual(one,two)

    def test_cover_reference_is_not_a_claim_of_verified_bytes(self):
        snapshot={'editor_records':[{'id':'info','kind':'source','data':{'type':'map_metadata','cover_photo_id':'cover'}},{'id':'cover','kind':'photo','data':{'media_hash':'a'*64}}], 'media_inventory':[{'hash':'a'*64,'mime':'image/jpeg','size':123}]}
        before=copy.deepcopy(snapshot);assets=asset_requirements(snapshot)
        self.assertEqual(snapshot,before);self.assertFalse(assets['bytes_verified'])
        self.assertEqual(assets['required'][0]['declared_bytes'],123)
        self.assertIn('cover_bytes_not_frozen',[i['code'] for i in assets['issues']])

    def test_missing_conflicting_and_deleted_covers_stay_pending(self):
        for records in ([{'id':'info','kind':'source','data':{'type':'map_metadata','cover_photo_id':'missing'}}],[{'id':str(i),'kind':'source','data':{'type':'map_metadata','cover_photo_id':str(i)}} for i in range(2)]):
            result=asset_requirements({'editor_records':records});self.assertTrue(result['issues'])
        self.assertFalse(asset_requirements({'editor_records':[]})['cover_reference_present'])

    def test_http_preparation_history_and_record_are_consistent(self):
        adaptation=self.adaptation();server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base=f'http://127.0.0.1:{server.server_port}'
            request=urllib.request.Request(base+'/api/prepare-package',data=json.dumps({'adaptation_key':adaptation['key'],'package_id':'synthetic-http','package_version':'1.0.0','purpose':'guidance'}).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:record=json.load(response)
            with urllib.request.urlopen(base+'/api/package-preparations/'+record['key']) as response:self.assertEqual(json.load(response),record)
            with urllib.request.urlopen(base+'/api/package-history/synthetic-http') as response:self.assertEqual(len(json.load(response)['revisions']),1)
        finally:server.shutdown();server.server_close();thread.join()

    def test_two_instances_claiming_same_identity_return_one_exact_preparation(self):
        adaptation=self.adaptation();other=Workspace(self.w.root);barrier=threading.Barrier(2)
        for workspace in (self.w,other):
            original=workspace._package_body
            def delayed(*args,_original=original,_workspace=workspace):
                body=_original(*args);_workspace._package_body=_original;barrier.wait(timeout=10);return body
            workspace._package_body=delayed
        def prepare(workspace):return workspace.prepare_package(adaptation['key'],'concurrent','1.0.0','guidance')
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(prepare,w) for w in (self.w,other)]
            results=[future.result(timeout=20) for future in futures]
        self.assertEqual(results[0],results[1])

    def test_map_information_keeps_native_description_and_conflicts_pending(self):
        source={'editor_records':[{'id':'meta','kind':'source','data':{'type':'map_metadata','description':'Descrição original.'}}]}
        info,issues=map_information(source);self.assertEqual(info,{'description':'Descrição original.'});self.assertEqual(issues,[])
        source['editor_records'].append({'id':'other','kind':'source','data':{'type':'map_metadata','description':'Outra descrição.'}})
        info,issues=map_information(source);self.assertNotIn('description',info);self.assertTrue(issues)
