import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import urllib.request
import urllib.error

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.workspace import Workspace, Conflict, set_toml
from novo_empacotador.config import ConfigurationError
from novo_empacotador.contract import validate_candidate
from novo_empacotador.server import make_server

CONFIG='''# Synthetic test configuration; not a physical project.
schema_version = 2
id = "synthetic-web"
project_id = "synthetic"
revision = 1
support_profile = "visual"
name = "Mapa sintético de teste"
change_note = "Initial fixture"
[calculation]
direction_policy = "explicit_edges"
[recommendation.penalties]
decision_junction_m = 10.0
short_gap_m = 50.0
long_gap_m = 80.0
stairway_m = 35.0
unmarked_obstacle_or_step_m = 25.0
unknown_warning_obstacle_or_step_m = 15.0
marked_obstacle_or_step_m = 15.0
unmarked_ramp_m = 5.0
tactile_defect_m = 5.0
'''


def snapshot():
    attrs={'rua':False,'piso_tatil':True,'escada':False,'rampa':False,'vehicle_crossing':False,'vehicle_shared_circulation':False,'directions':['forward','reverse']}
    return {'project_id':'synthetic-web-map','project_name':'Mapa sintético de teste','revision':1,
      'nodes':{'o':[0,0],'m':[.001,.001],'d':[.002,0]},
      'segments':[{'id':'a','nodeA':'o','nodeB':'m','length_m':30,**attrs},
                  {'id':'b','nodeA':'m','nodeB':'d','length_m':30,**attrs},
                  {'id':'short','nodeA':'o','nodeB':'d','length_m':10,**attrs,'piso_tatil':False}],
      'pois':[{'id':'origin','name':'Entrada sintética','source_node_id':'o'},
              {'id':'destination','name':'Destino sintético','source_node_id':'d'}]}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def wait(self,key):
        for _ in range(300):
            job=self.w.job(key)
            if job['status'] not in ['queued','running']:return job
            time.sleep(.01)
        self.fail('Synthetic generation did not complete')
    def test_configuration_revisions_preserve_comments_and_history(self):
        a=self.w.import_configuration(CONFIG)
        b=self.w.revise_configuration(a['key'],{'recommendation.penalties.long_gap_m':90},'Adjust #1')
        self.assertEqual(b['revision'],2)
        self.assertIn('# Synthetic test configuration',b['toml'])
        self.assertEqual(tomllib.loads(b['toml'])['recommendation']['penalties']['long_gap_m'],90)
        self.assertEqual(self.w.configuration(a['key'])[0]['toml'],CONFIG)
        self.assertEqual(tomllib.loads(b['toml'])['change_note'],'Adjust #1')
        with self.assertRaises(Conflict):self.w.revise_configuration(a['key'],{},'stale')
    def test_conflicting_revision_and_invalid_values_do_not_write(self):
        a=self.w.import_configuration(CONFIG)
        with self.assertRaises(Conflict):self.w.import_configuration(CONFIG.replace('long_gap_m = 80.0','long_gap_m = 90.0'))
        with self.assertRaises(ConfigurationError):self.w.revise_configuration(a['key'],{'distribution.max_routes_per_pair':9},'Invalid')
        self.assertEqual(len(self.w.catalogue()['configurations']),1)
    def test_optional_vehicle_value_can_be_explicitly_removed(self):
        a=self.w.import_configuration(CONFIG)
        b=self.w.revise_configuration(a['key'],{'recommendation.penalties.vehicle_crossing_m':50},'Set experimental value')
        c=self.w.revise_configuration(b['key'],{'recommendation.penalties.vehicle_crossing_m':None},'Return to pending calibration')
        self.assertNotIn('vehicle_crossing_m',tomllib.loads(c['toml'])['recommendation']['penalties'])
        self.assertIn('# vehicle_crossing_m = 50',c['toml'])
    def test_map_immutable_identity_and_hash(self):
        s=snapshot();a=self.w.import_map(s)
        self.assertEqual(a,self.w.import_map(s))
        altered=copy.deepcopy(s);altered['segments'][0]['length_m']=90
        with self.assertRaises(Conflict):self.w.import_map(altered)
        altered['revision']=2
        self.assertEqual(self.w.import_map(altered)['revision'],2)
    def test_generation_pins_versions_and_exports_only_selected(self):
        c=self.w.import_configuration(CONFIG);m=self.w.import_map(snapshot())
        job=self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])
        done=self.wait(job['key']);self.assertEqual(done['status'],'completed',done)
        out=self.w.candidate(done['candidate_key']);self.assertTrue(validate_candidate(out))
        self.assertEqual(out['package']['map']['revision'],1)
        self.assertEqual(out['package']['configuration']['revision'],1)
        routes=out['package']['pairs'][0]['routes']
        self.assertEqual({r['id'] for r in routes},{r['route_id'] for r in out['preparation_plan']})
        self.assertFalse(out['report']['audio_synthesized'])
    def test_multiple_directed_pairs_aggregate_report_hash(self):
        c=self.w.import_configuration(CONFIG);m=self.w.import_map(snapshot())
        job=self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'},{'origin_id':'destination','destination_id':'origin'}])
        done=self.wait(job['key']);self.assertEqual(done['status'],'completed',done)
        result=self.w.candidate(done['candidate_key']);self.assertEqual(len(result['package']['pairs']),2)
        self.assertTrue(validate_candidate(result))
    def test_hard_preferences_and_temporary_override(self):
        c=self.w.import_configuration(CONFIG);m=self.w.import_map(snapshot())
        done=self.wait(self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])['key'])
        pair=self.w.candidate(done['candidate_key'])['package']['pairs'][0]
        prefs={'conditions':{'tactile_discontinuity':'must_avoid'}}
        choice=self.w.choose(done['candidate_key'],pair['id'],prefs)
        self.assertEqual(len(choice['compatible_route_ids']),1)
        override=self.w.choose(done['candidate_key'],pair['id'],prefs,{'conditions':{'tactile_discontinuity':'no_preference'},'distance':'shortest_distance'})
        self.assertEqual(len(override['compatible_route_ids']),2)
        self.assertEqual(prefs['conditions']['tactile_discontinuity'],'must_avoid')
    def test_scoped_adjustment_cannot_be_bypassed_by_missing_locality(self):
        text=CONFIG+'''\n[[specific_rules]]
id="library"
action="prefer_path_via_segments"
reason="synthetic scoped rule"
segment_ids=["a"]
endpoint_locality_ids=["library"]
enforcement="required"
'''
        c=self.w.import_configuration(text);m=self.w.import_map(snapshot())
        with self.assertRaisesRegex(ConfigurationError,'locality_id'):self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])
    def test_path_traversal_rejected(self):
        for key in ['../outside','x','a'*32+'/../outside']:
            with self.assertRaises(ConfigurationError):self.w.read('maps',key)
    def test_known_disabled_access_and_roles_are_not_ignored(self):
        c=self.w.import_configuration(CONFIG);s=snapshot();s['pois'][0]['origin']=False;m=self.w.import_map(s)
        with self.assertRaisesRegex(ConfigurationError,'desativado'):self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])
    def test_explicit_locality_selection_does_not_expand_silently(self):
        c=self.w.import_configuration(CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=["allowed"]\n')
        s=snapshot();s['pois'][0]['locality_id']='outside';s['pois'][1]['locality_id']='allowed';m=self.w.import_map(s)
        with self.assertRaisesRegex(ConfigurationError,'seleção explícita'):self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])
    def test_toml_inline_comments_and_quoted_hash_preserved(self):
        text='revision = 1 # Keep\nchange_note = "old # text" # Note\n[x]\na = 1\n'
        changed=set_toml(text,'','change_note','new # text')
        self.assertIn('# Note',changed)
        self.assertEqual(tomllib.loads(changed)['change_note'],'new # text')
    def test_cancellation_never_commits_partial_candidate(self):
        from novo_empacotador.demo import fixture
        doc,g,r=fixture();from novo_empacotador.config import configure
        import threading
        job={'key':'a'*32,'status':'queued','cancel':threading.Event(),'completed':0,'total':1,'error':None,'candidate_key':None}
        job['cancel'].set();self.w._generate(job,g,configure(doc),[r])
        self.assertEqual(job['status'],'cancelled');self.assertEqual(self.w.catalogue()['candidates'],[])


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name);self.server=make_server(self.w)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
    def send(self,path,value,headers=None):
        req=urllib.request.Request(self.url+path,data=json.dumps(value).encode(),headers=headers or {'Content-Type':'application/json','X-SigaBem-Local':'1'})
        return urllib.request.urlopen(req)
    def test_static_api_and_origin_guards(self):
        self.assertIn('Novo Empacotador',urllib.request.urlopen(self.url).read().decode())
        response=self.send('/api/configurations',{'toml':CONFIG});self.assertEqual(response.status,201)
        with self.assertRaises(urllib.error.HTTPError) as error:self.send('/api/configurations',{'toml':CONFIG},{'Content-Type':'application/json'})
        self.assertEqual(error.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as error:self.send('/api/configurations',{'toml':CONFIG},{'Content-Type':'application/json','X-SigaBem-Local':'1','Origin':'https://outside.invalid'})
        self.assertEqual(error.exception.code,403)
    def test_template_preserves_approved_penalties_without_importing_map(self):
        template=json.load(urllib.request.urlopen(self.url+'/api/template'))
        self.assertEqual(tomllib.loads(template['toml'])['recommendation']['penalties']['stairway_m'],35)
        self.assertEqual(self.w.catalogue()['maps'],[])
    def test_download_preserves_hashes_without_browser_numeric_reencoding(self):
        c=self.w.import_configuration(CONFIG);m=self.w.import_map(snapshot())
        key=self.w.start(m['key'],c['key'],[{'origin_id':'origin','destination_id':'destination'}])['key']
        for _ in range(300):
            job=self.w.job(key)
            if job['status']=='completed':break
            time.sleep(.01)
        self.assertEqual(job['status'],'completed',job)
        exported=json.load(urllib.request.urlopen(self.url+'/api/candidate-download/'+job['candidate_key']))
        self.assertTrue(validate_candidate(exported))
        self.assertEqual(exported,self.w.candidate(job['candidate_key']))


if __name__=='__main__':unittest.main()
