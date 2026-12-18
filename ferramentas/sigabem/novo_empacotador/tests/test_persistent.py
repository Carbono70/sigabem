import copy,json,sys,tempfile,time,tomllib,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,configure,digest
from novo_empacotador.persistent import validate_source,sources
from novo_empacotador.workspace import Workspace,Conflict,set_toml
from novo_empacotador.server import make_server
from novo_empacotador.pipeline import build_candidate
from novo_empacotador.model import graph_from_snapshot,Request
from test_reviewing import fixture,action_change
from test_reapplication import source_review,unrelated_change
from test_scripting import editorial_config
from test_actions import fixture_toml

RULES='''# Existing explanatory comment must survive.
schema_version = 1
id = "synthetic-existing-adjustments"
revision = 1
[[entries]]
kind = "specific_rule"
id = "existing-cost"
enabled = true
action = "adjust_segment_cost"
segment_id = "e2"
equivalent_adjustment_m = 0
reason = "Existing synthetic rule"
'''

class PersistentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name);self.s,_,_=fixture();self.map=self.w.import_map(self.s)
        text=set_toml(fixture_toml(editorial_config()),'adjustments','file','ajustes/original-r1.toml');text=set_toml(text,'adjustments','revision',1)
        self.cfg=self.w.import_configuration(text,RULES)
        self.source=self.generate(self.map,self.cfg)
        base=self.w.prepare_actions(self.source['candidate_key']);self.base=base
        prepared=source_review(base['action_plan'],self.w.candidate(self.source['candidate_key']))
        self.review=self.w.revise_actions(base['key'],0,[e['change'] for e in prepared['review']['edits']],'Autor sintético','Fonte inicial de ajustes')
    def tearDown(self):self.temp.cleanup()
    def generate(self,map_record,config):
        job=self.w.start(map_record['key'],config['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done);return done
    def bind(self,base=None,review=None):return self.w.configure_manual_source((base or self.cfg)['key'],'Fixar fonte versionada',source_review_key=(review or self.review)['key'])
    def test_binding_versions_include_without_replacing_existing_rule(self):
        bound=self.bind();record,config=self.w.configuration(bound['key'])
        self.assertEqual(bound['revision'],2);self.assertEqual(config.adjustments['revision'],2)
        self.assertEqual(len(config.rules),1);self.assertEqual(len(sources(config.adjustments)),1)
        self.assertIn('# Existing explanatory comment must survive.',record['adjustments_toml'])
        self.assertEqual(self.w.configuration(self.cfg['key'])[0]['adjustments_toml'],RULES)
        self.assertEqual(sources(config.adjustments)[0]['source_review_sha256'],self.review['sha256'])
    def test_generation_reapplies_and_records_manifest_without_approval(self):
        bound=self.bind();done=self.generate(self.w.import_map(unrelated_change(self.s)),bound)
        manifest=self.w.generation(done['candidate_key'])['generation'];self.assertEqual(manifest['counts']['applied'],3)
        reviewed=self.w.action_review(manifest['review_key']);self.assertEqual(len(reviewed['review']['edits']),3)
        self.assertEqual(reviewed['review']['actor'],'novo_empacotador:auto');self.assertFalse(reviewed['effective_plan']['operational'])
        self.assertEqual(manifest['configuration_sha256'],bound['sha256'])
    def test_new_source_revision_is_not_followed_until_rebound(self):
        bound=self.bind();changed=action_change(self.base['action_plan']);changed['text']='Nova correção da origem, não vinculada ainda.'
        new=self.w.revise_actions(self.base['key'],1,[changed],'Autor sintético','Atualizar origem')
        done=self.generate(self.map,bound);manifest=self.w.generation(done['candidate_key'])['generation']
        original=next(e for e in self.w.action_review(manifest['review_key'])['review']['edits'] if e['change']['kind']=='action_text')
        self.assertNotEqual(original['change']['text'],changed['text'])
        newer=self.bind(bound,new);config=self.w.configuration(newer['key'])[1]
        self.assertEqual(len(sources(config.adjustments)),1);self.assertEqual(sources(config.adjustments)[0]['source_review_key'],new['key'])
    def test_disable_is_versioned_and_does_not_drop_source(self):
        bound=self.bind();config=self.w.configuration(bound['key'])[1];identifier=sources(config.adjustments)[0]['id']
        disabled=self.w.configure_manual_source(bound['key'],'Desativar explicitamente',entry_id=identifier,enabled=False)
        d=self.w.configuration(disabled['key'])[1];self.assertEqual(sources(d.adjustments),[]);self.assertEqual(len(sources(d.adjustments,False)),1)
        done=self.generate(self.map,disabled);self.assertEqual(self.w.generation(done['candidate_key'])['generation']['counts']['applied'],0)
        with self.assertRaises(Conflict):self.bind(bound)
    def test_repeated_identical_generation_does_not_duplicate_adjustments(self):
        bound=self.bind();one=self.generate(self.map,bound);two=self.generate(self.map,bound)
        a=self.w.generation(one['candidate_key'])['generation'];b=self.w.generation(two['candidate_key'])['generation']
        self.assertEqual(a['counts']['applied'],3);self.assertEqual(b['counts']['applied'],0);self.assertEqual(b['counts']['already_present'],3)
        self.assertEqual(a['review_key'],b['review_key'])
    def test_later_local_review_is_preserved_when_same_inputs_regenerated(self):
        bound=self.bind();one=self.generate(self.map,bound);manifest=self.w.generation(one['candidate_key'])['generation']
        plan=self.w.action_plan(manifest['action_plan_key']);change=action_change(plan['action_plan']);change['text']='Ajuste local posterior no destino.'
        local=self.w.revise_actions(plan['key'],1,[change],'Revisor local','Preservar ajuste local')
        two=self.generate(self.map,bound);m=self.w.generation(two['candidate_key'])['generation']
        self.assertEqual(m['status'],'completed_with_conflicts');self.assertEqual(m['counts']['conflict'],1);self.assertEqual(m['review_key'],local['key'])
    def test_two_configured_sources_do_not_get_implicit_precedence(self):
        bound=self.bind();doc=editorial_config();doc['id']='second-synthetic-source'
        other_cfg=self.w.import_configuration(set_toml(fixture_toml(doc),'','id',doc['id']));job=self.generate(self.map,other_cfg);plan=self.w.prepare_actions(job['candidate_key'])
        original=source_review(plan['action_plan'],self.w.candidate(job['candidate_key']))
        another=self.w.revise_actions(plan['key'],0,[e['change'] for e in original['review']['edits']],'Outro autor','Outra fonte')
        both=self.bind(bound,another);done=self.generate(self.map,both);m=self.w.generation(done['candidate_key'])['generation']
        self.assertEqual(m['counts']['applied'],0);self.assertEqual(m['counts']['conflict'],6)
        self.assertEqual({i['row']['reason_code'] for i in m['rows']},{'overlapping_configured_sources'})
    def test_invalid_source_hash_fails_preflight_before_creating_candidate(self):
        bound=self.bind();record=self.w.configuration(bound['key'])[0];text=set_toml(record['toml'],'','id','bad-source-config')
        adjustments=record['adjustments_toml'].replace(self.review['sha256'],'0'*64)
        adjustments=set_toml(adjustments,'','revision',3);text=set_toml(text,'adjustments','revision',3)
        invalid=self.w.import_configuration(text,adjustments);count=len(self.w.catalogue()['candidates'])
        with self.assertRaises(ConfigurationError):self.w.start(self.map['key'],invalid['key'],[{'origin_id':'o','destination_id':'d'}])
        self.assertEqual(len(self.w.catalogue()['candidates']),count)
    def test_syntax_requires_exact_revision_hash_and_known_fields(self):
        entry={'kind':'manual_review_source','id':'manual-source','enabled':True,'source_review_key':self.review['key'],'source_review_sha256':self.review['sha256'],'reason':'Fonte exata'}
        for delta in ({'source_review_key':'latest'},{'source_review_sha256':'bad'},{'enabled':'yes'},{'fallback':True}):
            with self.subTest(delta=delta),self.assertRaises(ConfigurationError):validate_source({**entry,**delta})
    def test_manual_include_requires_valid_collection_identity(self):
        bound=self.bind();record,cfg=self.w.configuration(bound['key'])
        for field,value in (('schema_version',2),('id',''),('revision','2')):
            adjusted=copy.deepcopy(cfg.adjustments);adjusted[field]=value;doc=copy.deepcopy(cfg.document)
            if field=='revision':doc['adjustments']['revision']=value
            with self.subTest(field=field),self.assertRaises(ConfigurationError):configure(doc,adjusted)
    def test_cancel_during_consolidation_is_rejected_without_abandoning_artifacts(self):
        bound=self.bind();entered=threading.Event();release=threading.Event();original=self.w._generate_persistent
        def pause(*args):entered.set();release.wait(5);return original(*args)
        self.w._generate_persistent=pause
        job=self.w.start(self.map['key'],bound['key'],[{'origin_id':'o','destination_id':'d'}]);self.assertTrue(entered.wait(5))
        try:
            with self.assertRaises(Conflict):self.w.cancel(job['key'])
        finally:release.set()
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
    def test_http_binding_generation_manifest_and_include_export(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}';body={'base_key':self.cfg['key'],'source_review_key':self.review['key'],'reason':'Vínculo HTTP versionado'}
            req=urllib.request.Request(url+'/api/configurations/manual-source',data=json.dumps(body).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})
            bound=json.load(urllib.request.urlopen(req));done=self.generate(self.map,bound)
            view=json.load(urllib.request.urlopen(url+'/api/configurations/'+bound['key']))
            self.assertEqual(len(view['manual_sources']),1)
            manifest=json.load(urllib.request.urlopen(url+'/api/generations/'+done['candidate_key']))
            self.assertEqual(manifest['generation']['counts']['applied'],3)
            text=urllib.request.urlopen(url+'/api/configuration-adjustments/'+bound['key']).read().decode()
            self.assertEqual(tomllib.loads(text)['revision'],2);self.assertIn(self.review['key'],text)
        finally:server.shutdown();server.server_close();thread.join()
    def test_adjustment_identity_cannot_be_reused_with_different_content(self):
        bound=self.bind();record,_=self.w.configuration(bound['key']);text=set_toml(record['toml'],'','id','another-config')
        with self.assertRaises(Conflict):self.w.import_configuration(text,record['adjustments_toml']+'# Different explanation\n')
    def test_shared_adjustment_set_advances_globally_across_configurations(self):
        bound=self.bind();text=set_toml(self.cfg['toml'],'','id','forked-config')
        other=self.w.import_configuration(text,RULES);new=self.bind(other)
        self.assertEqual(self.w.configuration(new['key'])[1].adjustments['revision'],3)
    def test_failure_during_persistent_stage_is_visible_in_generation_manifest(self):
        bound=self.bind();original=self.w._generate_persistent
        write=self.w._write;observed=[]
        def observe(kind,key,record):
            if kind=='generations' and record['generation'].get('status')=='failed':
                observed.append(self.w.job(key)['status'])
            return write(kind,key,record)
        self.w._write=observe
        def fail(*args):raise ConfigurationError('Synthetic consolidation failure')
        self.w._generate_persistent=fail
        job=self.w.start(self.map['key'],bound['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(300):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'failed');self.assertIsNotNone(done['candidate_key'])
        self.assertEqual(self.w.generation(done['candidate_key'])['generation']['status'],'failed')
        self.assertEqual(observed,['running'])

    def test_failure_evidence_write_error_still_finishes_job_with_diagnostic(self):
        bound=self.bind();write=self.w._write
        def fail(*args):raise ConfigurationError('Synthetic consolidation failure')
        def write_failure(kind,key,record):
            if kind=='generations':raise OSError('Synthetic disk failure')
            return write(kind,key,record)
        self.w._generate_persistent=fail;self.w._write=write_failure
        job=self.w.start(self.map['key'],bound['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(300):
            done=self.w.job(job['key'])
            if done['status'] not in {'queued','running'}:break
            time.sleep(.01)
        self.assertEqual(done['status'],'failed')
        self.assertIn('Synthetic consolidation failure',done['error'])
        self.assertIn('Não foi possível salvar o relatório de falha',done['error'])

if __name__=='__main__':unittest.main()
