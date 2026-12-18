"""Profile observations are native facts; unknown is never motor accessibility."""
import copy,json,sys,threading,time,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.access_review import audit
from novo_empacotador.config import ConfigurationError,configure,digest
from novo_empacotador.package_readiness import report as readiness
from novo_empacotador.server import make_server
from test_actions import source_shape
from test_scripting import make_candidate,editorial_config
import test_cuts
import test_editor_library as editor_fixture

STAMP='2026-11-22T01:00:00+00:00'
def observation(status='suitable',note='Observação fictícia da porta para apoio visual.'):
    return {'status':status,'note':note,'reviewed_at':STAMP}

def fixture(policy='require_review',records=None):
    source=source_shape();doc=editorial_config()
    if policy is not None:doc['accesses']={'choice_policy':'offer_relevant_alternatives','unknown_suitability_policy':policy}
    for point in source['pois']:
        point['active']=True;point['access_availability']='available';point['acessivel']=True
        if records is not None:point['source_metadata']={'access_suitability':copy.deepcopy(records)}
    candidate=make_candidate(source,doc)
    return source,candidate

class AccessReviewTests(unittest.TestCase):
    def test_unknown_uses_each_explicit_policy_without_filtering_routes(self):
        for policy in ('report_only','require_review','require_resolution'):
            source,candidate=fixture(policy);before=copy.deepcopy((source,candidate));result=audit(source,candidate)
            self.assertEqual(len(result['entries']),2);self.assertEqual(len(result['findings']),2)
            self.assertEqual({f['policy'] for f in result['findings']},{policy})
            self.assertEqual({f['status'] for f in result['findings']},{'unknown'})
            self.assertEqual((source,candidate),before);self.assertFalse(result['routes_removed'])

    def test_missing_policy_remains_unconfigured_with_review_notice(self):
        source,candidate=fixture(None);result=audit(source,candidate)
        self.assertFalse(result['configured']);self.assertEqual(result['policy'],None)
        self.assertTrue(all(f['policy']=='require_review' and not f['policy_configured'] for f in result['findings']))

    def test_available_motor_accessible_door_is_not_assumed_suitable_for_visual(self):
        source,candidate=fixture();result=audit(source,candidate)
        self.assertTrue(all(e['status']=='unknown' for e in result['entries']))

    def test_native_suitable_evidence_is_preserved_without_approval(self):
        source,candidate=fixture(records={'visual':observation()});result=audit(source,candidate)
        self.assertFalse(result['findings']);self.assertTrue(all(e['status']=='suitable' for e in result['entries']))
        self.assertEqual(result['entries'][0]['observation'],observation());self.assertFalse(result['approval_granted'])

    def test_explicitly_unsuitable_remains_available_but_requires_own_review(self):
        source,candidate=fixture('report_only',{'visual':observation('unsuitable')});result=audit(source,candidate)
        self.assertEqual({f['code'] for f in result['findings']},{'access_explicitly_unsuitable'})
        self.assertEqual({f['policy'] for f in result['findings']},{'require_review'})
        self.assertTrue(candidate['package']['pairs'][0]['routes'])

    def test_invalid_native_records_require_resolution_even_under_report_only(self):
        for records in (None,[],{'visual':{}},{'visual':observation(note='')},{'visual':{**observation(),'reviewed_at':'yesterday'}},{'mobility':observation()}):
            source,candidate=fixture('report_only')
            for point in source['pois']:point['source_metadata']={'access_suitability':records}
            candidate=make_candidate(source,candidate['package']['configuration']['effective']['configuration'])
            result=audit(source,candidate)
            with self.subTest(records=records):self.assertEqual({f['policy'] for f in result['findings']},{'require_resolution'})

    def test_unused_door_and_duplicate_usage_do_not_duplicate_observations(self):
        source,candidate=fixture();source['pois'].append({'id':'unused','source_node_id':'n0','source_metadata':{'access_suitability':{'visual':observation('unsuitable')}}})
        candidate=make_candidate(source,candidate['package']['configuration']['effective']['configuration'])
        candidate['package']['pairs'][0]['routes'].append(copy.deepcopy(candidate['package']['pairs'][0]['routes'][0]))
        result=audit(source,candidate)
        self.assertEqual({e['poi_id'] for e in result['entries']},{'o','d'});self.assertEqual(len(result['findings']),2)
        self.assertTrue(all(len(e['usage'])==2 for e in result['entries']))

    def test_snapshot_substitution_is_rejected(self):
        source,candidate=fixture();source['pois'][0]['name']='Outra versão'
        with self.assertRaises(ConfigurationError):audit(source,candidate)

    def test_configuration_rejects_invalid_policy_or_table(self):
        for value in (False,[],{'unknown_suitability_policy':True},{'unknown_suitability_policy':'ignore'}):
            doc=editorial_config();doc['accesses']=value
            with self.subTest(value=value),self.assertRaises(ConfigurationError):configure(doc)

class AccessWorkspaceTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown

    def prepare(self,policy='require_review'):
        cfg=self.w.revise_configuration(self.cfg['key'],{'accesses.unknown_suitability_policy':policy},'Definir política dos acessos')
        job=self.w.start(self.map['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        return cfg,done['candidate_key']

    def test_configuration_edit_documents_options_and_preserves_old_revision(self):
        cfg,key=self.prepare();self.assertIn('report_only registra',cfg['toml']);self.assertIn('require_resolution exige',cfg['toml'])
        self.assertNotIn('accesses',self.w.configuration(self.cfg['key'])[0]['document'])
        with self.assertRaises(ConfigurationError):self.w.revise_configuration(cfg['key'],{'accesses.unknown_suitability_policy':'ignore'},'Inválida')
        self.assertEqual(len(self.w.catalogue()['configurations']),2)

    def test_http_report_uses_candidate_configuration_not_current_editor(self):
        cfg,key=self.prepare();server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/access-suitability/{key}') as response:record=json.load(response)
            self.assertEqual(record,self.w.access_suitability(key));self.assertEqual(record['sha256'],digest(record['report']))
            self.assertEqual(record['report']['policy'],'require_review')
            self.assertFalse(record['report']['map_modified'])
        finally:server.shutdown();server.server_close();thread.join()

    def package(self,key,method='package-preparation/5'):
        plan=self.w.prepare_actions(key);story=self.w.prepare_narrative(plan['key']);adapt=self.w.prepare_adaptation(story['key'])
        return self.w._package_body(adapt['key'],{'package_id':'synthetic-access-package','package_version':'1','purpose':'guidance'},STAMP,method_version=method)

    def test_new_preparation_freezes_findings_and_readiness_keeps_review_pending(self):
        cfg,key=self.prepare();body=self.package(key)
        self.assertEqual(body['method_version'],'package-preparation/5');self.assertEqual(len(body['access_suitability_report']['findings']),2)
        self.assertTrue(any(b['code']=='access_suitability_requires_action' for b in body['blockers']))
        stage=next(s for s in readiness({'key':'synthetic','sha256':digest(body),'preparation':body})['stages'] if s['id']=='access_suitability')
        self.assertEqual(stage['status'],'pending')

    def test_report_only_retains_unknown_findings_without_new_action_blocker(self):
        cfg,key=self.prepare('report_only');body=self.package(key)
        self.assertEqual(len(body['access_suitability_report']['findings']),2)
        self.assertFalse(any(b['code']=='access_suitability_requires_action' for b in body['blockers']))
        self.assertFalse(body['approval_granted'])

    def test_historical_preparation_four_keeps_exact_old_fields(self):
        cfg,key=self.prepare();old=self.package(key,'package-preparation/4')
        self.assertNotIn('access_suitability_report',old);self.assertEqual(old,self.package(key,'package-preparation/4'))
        self.assertFalse(any(b['code'].startswith('access_suitability') for b in old['blockers']))

class AccessExtractionTests(editor_fixture.EditorFixture,unittest.TestCase):
    def test_editor_observation_is_copied_exactly_without_modifying_source(self):
        with editor_fixture.connection(self.db) as connection:
            data=json.loads(connection.execute('SELECT data FROM entities WHERE id="access"').fetchone()[0])
            data['access_suitability']={'visual':observation()}
            connection.execute('UPDATE entities SET data=? WHERE id="access"',(json.dumps(data),))
        before=editor_fixture.file_sha256(self.db)
        snapshot=self.lib.import_snapshot('current',2)
        point=next(p for p in snapshot['pois'] if p['id']=='access')
        self.assertEqual(point['source_metadata']['access_suitability'],{'visual':observation()})
        self.assertEqual(editor_fixture.file_sha256(self.db),before)

if __name__=='__main__':unittest.main()
