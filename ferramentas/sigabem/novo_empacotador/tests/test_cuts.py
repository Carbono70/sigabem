import copy,json,sys,tempfile,time,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.workspace import Workspace,Conflict
from novo_empacotador.sectioning import prepare_section_draft
from novo_empacotador.actions import validate_action_plan
from novo_empacotador.server import make_server
from test_actions import source_shape,fixture_toml
from test_scripting import editorial_config,make_candidate

class CutTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Workspace(self.tmp.name)
        self.source=source_shape();self.map=self.w.import_map(self.source)
        self.cfg=self.w.import_configuration(fixture_toml(editorial_config()))
        job=self.w.start(self.map['key'],self.cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        self.key=done['candidate_key'];self.candidate=self.w.candidate(self.key)
        self.base=self.w.prepare_sections(self.key);self.route=self.base['preparation']['routes'][0]['route_id']
    def tearDown(self):self.tmp.cleanup()
    def change(self,offset=2,operation='insert',expected=0,**kw):
        return self.w.revise_cuts(self.key,expected,kw.get('route_id',self.route),offset,operation,kw.get('actor','Autor sintético'),kw.get('reason','Ajuste sintético dos cortes'))
    def test_insert_rebuilds_all_dependencies_without_changing_candidate(self):
        before=copy.deepcopy(self.candidate);old=self.w.prepare_actions(self.key)
        saved=self.change();self.assertEqual(saved,self.w.cut_review(saved['key']))
        divided=saved['preparation']['routes'][0];self.assertEqual([s['end_offset'] for s in divided['sections']],[2,4,8])
        self.assertEqual([x for s in divided['sections'] for x in s['segment_ids']],before['package']['pairs'][0]['routes'][0]['segment_ids'])
        plan=self.w.action_plan(saved['action_plan_key'])['action_plan'];self.assertTrue(validate_action_plan(plan,before))
        self.assertEqual(plan['section_draft_sha256'],digest(saved['preparation']))
        self.assertEqual(self.w.editorial(saved['editorial_key'])['editorial']['section_draft_sha256'],digest(saved['preparation']))
        self.assertNotEqual(saved['action_plan_key'],old['key']);self.assertEqual(self.w.action_review_history(saved['action_plan_key'])['latest_revision'],0)
        self.assertEqual(self.candidate,before);self.assertFalse(saved['audio_synthesized']);self.assertEqual(saved['manual_adjustments'],'not_automatically_reapplied')
    def test_remove_target_and_restore_have_immutable_history(self):
        a=self.change(offset=4,operation='remove');self.assertEqual(len(a['preparation']['routes'][0]['sections']),1)
        b=self.change(operation='restore_route',expected=1);self.assertEqual(b['cuts'],{})
        self.assertEqual(b['preparation'],self.base['preparation']);self.assertEqual(b['parent_sha256'],a['sha256'])
        self.assertEqual(self.w.cut_history(self.key)['latest_revision'],2);self.assertEqual(self.w.cut_review(a['key']),a)
    def test_manual_commands_remain_in_old_plan_only(self):
        base=self.w.prepare_actions(self.key);route=base['action_plan']['routes'][0];section=route['sections'][0];action=section['actions'][0]
        review=self.w.revise_actions(base['key'],0,[{'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],
            'action_id':action['id'],'text':'Comando sintético revisado.','presentation':'at_action'}],'Autor sintético','Correção anterior ao corte')
        cut=self.change();self.assertEqual(self.w.action_review_history(cut['action_plan_key'])['latest_revision'],0)
        self.assertEqual(self.w.action_review(review['key']),review)
        self.assertNotIn('Comando sintético revisado.',json.dumps(self.w.action_plan(cut['action_plan_key'])))
    def test_equivalent_candidate_shares_history_and_recomputed_artifacts(self):
        first=self.change();job=self.w.start(self.map['key'],self.cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        key=done['candidate_key'];self.assertNotEqual(key,self.key)
        second=self.w.revise_cuts(key,1,self.route,3,'insert','Autor sintético','Mesmo conteúdo, outro registro de geração')
        third=self.w.revise_cuts(key,2,self.route,3,'remove','Autor sintético','Voltar à divisão da revisão 1')
        self.assertEqual(third['action_plan_key'],first['action_plan_key']);self.assertEqual(second['revision'],2)
    def test_compare_and_swap_and_invalid_operations_leave_no_revision(self):
        self.change()
        with self.assertRaises(Conflict):self.change(offset=3)
        for kw in ({'offset':0},{'offset':8},{'offset':2},{'offset':3,'operation':'remove'}, {'offset':True},{'actor':''},{'reason':''},{'route_id':'absent'},{'operation':'split_native_segment'}):
            with self.subTest(kw=kw),self.assertRaises(ConfigurationError):self.change(expected=1,**kw)
        self.assertEqual(self.w.cut_history(self.key)['latest_revision'],1)
    def test_hash_tampering_is_detected(self):
        saved=self.change();path=self.w._path('cut_reviews',saved['key']);saved['reason']='tampered';path.write_text(json.dumps(saved),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.cut_history(self.key)
    def test_parallel_saves_allow_only_one_revision(self):
        outcomes=[]
        def run(offset):
            try:outcomes.append(self.change(offset=offset)['revision'])
            except Conflict:outcomes.append('conflict')
        threads=[threading.Thread(target=run,args=(p,)) for p in (2,3)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertCountEqual(outcomes,[1,'conflict'])
    def test_http_revision_history_and_export(self):
        server=make_server(self.w,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        root=f'http://127.0.0.1:{server.server_port}'
        try:
            body={'candidate_key':self.key,'expected_revision':0,'route_id':self.route,'offset':2,'operation':'insert','actor':'Sintético','reason':'Ensaio HTTP'}
            request=urllib.request.Request(root+'/api/revise-cuts',json.dumps(body).encode(),{'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:saved=json.load(response)
            with urllib.request.urlopen(root+'/api/cut-history/'+self.key) as response:self.assertEqual(json.load(response)['latest_revision'],1)
            with urllib.request.urlopen(root+'/api/cut-reviews/'+saved['key']) as response:self.assertEqual(json.load(response),saved)
        finally:server.shutdown();server.server_close();thread.join()

class StructuralCutTests(unittest.TestCase):
    def test_all_mandatory_boundaries_are_protected(self):
        for change in ({'piso_tatil':False},{'escada':True,'step_count':5},{'vehicle_crossing':True,'vehicle_crossing_type':'street'}, {'vehicle_shared_circulation':True}):
            with self.subTest(change=change):
                source=source_shape(changes={3:change});candidate=make_candidate(source);base=prepare_section_draft(candidate,source);route=base['routes'][0]
                positions=[0]+[s['end_offset'] for s in route['sections']]
                for cut in (3,4):
                    with self.assertRaises(ConfigurationError):prepare_section_draft(candidate,source,{route['route_id']:[p for p in positions if p!=cut]})
    def test_isolated_occurrence_cannot_be_subdivided(self):
        source=source_shape(changes={i:{'piso_tatil':False} for i in (2,3,4)})
        candidate=make_candidate(source);base=prepare_section_draft(candidate,source);route=base['routes'][0]
        positions=sorted({0,3,*[s['end_offset'] for s in route['sections']]})
        with self.assertRaises(ConfigurationError):prepare_section_draft(candidate,source,{route['route_id']:positions})
    def test_reverse_path_and_integer_validation(self):
        source=source_shape();candidate=make_candidate(source,reverse=True);base=prepare_section_draft(candidate,source);rid=base['routes'][0]['route_id']
        divided=prepare_section_draft(candidate,source,{rid:[0,2,8]})['routes'][0]
        self.assertEqual(divided['sections'][0]['start_node'],'n8');self.assertEqual(divided['sections'][0]['end_node'],'n6')
        for cuts in ([0,2,2,8],[0,8,2],[0,True,8],[0,2.5,8],[0,9],[],[2,8]):
            with self.subTest(cuts=cuts),self.assertRaises(ConfigurationError):prepare_section_draft(candidate,source,{rid:cuts})
