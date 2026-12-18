"""Access choice is journey-scoped and cannot hide incomplete calculations."""
import copy,json,sys,threading,time,tomllib,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.access_choices import compare
from novo_empacotador.config import configure,digest,ConfigurationError
from novo_empacotador.model import graph_from_snapshot,Request
from novo_empacotador.pipeline import build_candidate
from novo_empacotador.workspace import Workspace,set_toml
from novo_empacotador.server import make_server
from test_workspace import CONFIG
import test_workspace as workspace_fixture
import test_cuts as cuts_fixture


def source():
    attrs={'rua':False,'piso_tatil':True,'escada':False,'rampa':False,'vehicle_crossing':False,'vehicle_shared_circulation':False,'directions':['forward','reverse']}
    return {'project_id':'synthetic-doors','project_name':'Mapa fictício de portas','revision':1,
        'nodes':{'n1':[0,0],'n2':[.0001,0],'n3':[.0002,0],'n4':[.0003,0]},
        'segments':[{'id':'tactile-long','nodeA':'n1','nodeB':'n3','length_m':60,**attrs},
            {'id':'short-gap','nodeA':'n2','nodeB':'n3','length_m':10,**attrs,'piso_tatil':False},
            {'id':'destination-link','nodeA':'n3','nodeB':'n4','length_m':10,**attrs}],
        'pois':[{'id':identifier,'name':'Porta fictícia '+identifier,'source_node_id':node,'active':True,'access_availability':'available','served_locality_ids':[locality]}
            for identifier,node,locality in [('a1','n1','A'),('a2','n2','A'),('b1','n3','B'),('b2','n4','B')]],
        'localities':[{'id':identifier,'name':'Localidade fictícia '+identifier,'review_status':'confirmed','operational_status':'active','destination_selection':'included','locality_type':'area'} for identifier in ('A','B')]}

def document(policy='offer_relevant_alternatives',continuous=True):
    doc=tomllib.loads(CONFIG);doc['id']='synthetic-access-choice';doc['project_id']='synthetic-doors'
    doc['recommendation']['prefer_continuous_tactile']=continuous
    doc['recommendation']['penalties']={k:0 for k in doc['recommendation']['penalties']}
    doc['selection']={'mode':'explicit','locality_ids':['A','B'],'pairs':'explicit','explicit_pairs':[{'origin_id':'A','destination_id':'B'}]}
    if policy is not None:doc['accesses']={'choice_policy':policy,'unknown_suitability_policy':'require_review'}
    return doc

def calculated(policy='offer_relevant_alternatives',continuous=True,snapshot=None,requests=None,doc=None):
    snapshot=snapshot or source();doc=doc or document(policy,continuous);config=configure(doc)
    points={p['id']:p for p in snapshot['pois']}
    requests=requests or [('a1','b1','A','B'),('a1','b2','A','B'),('a2','b1','A','B'),('a2','b2','A','B')]
    values=[Request(a,b,points[a]['source_node_id'],points[b]['source_node_id'],la,lb) for a,b,la,lb in requests]
    candidate=build_candidate(graph_from_snapshot(snapshot,config),config,values)
    return snapshot,candidate,compare(snapshot,candidate)

def best_ids(plan):
    group=plan['groups'][0]
    return next((r['origin_id'],r['destination_id']) for r in group['rows'] if r['pair_id']==group['best_known_pair_id'])

class AccessChoicesTests(unittest.TestCase):
    def test_offer_keeps_four_options_with_conditions_costs_and_provenance(self):
        snapshot,candidate,plan=calculated();before=copy.deepcopy((snapshot,candidate));group=plan['groups'][0]
        self.assertTrue(group['comparison_complete'],group['issues']);self.assertEqual(len(group['offered_pair_ids']),4)
        self.assertIsNone(group['selected_pair_id']);self.assertEqual(group['missing_combination_count'],0)
        self.assertEqual(best_ids(plan),('a1','b1'));self.assertEqual((snapshot,candidate),before)
        self.assertTrue(all(r['source_route_sha256'] and r['conditions'] for r in group['rows']))

    def test_best_ranked_prefers_continuity_even_when_other_door_is_shorter(self):
        _,_,plan=calculated('best_ranked_access');group=plan['groups'][0]
        self.assertEqual(best_ids(plan),('a1','b1'));self.assertEqual(group['selected_pair_id'],group['best_known_pair_id'])
        self.assertEqual(group['offered_pair_ids'],[group['selected_pair_id']])
        self.assertGreater(group['rows'][0]['physical_m'],min(r['physical_m'] for r in group['rows']))

    def test_equivalent_cost_is_used_when_continuity_preference_is_off(self):
        _,_,plan=calculated('best_ranked_access',False)
        self.assertEqual(best_ids(plan),('a2','b1'))

    def test_signed_specific_bonus_changes_equivalent_cost_not_physical_length(self):
        doc=document('best_ranked_access',False)
        doc['specific_rules']=[{'id':'synthetic-bonus','action':'adjust_segment_cost','segment_id':'tactile-long','equivalent_adjustment_m':-55,'reason':'Ajuste fictício para teste.'}]
        _,_,plan=calculated(doc=doc)
        self.assertEqual(best_ids(plan),('a1','b1'));self.assertEqual(plan['groups'][0]['rows'][0]['equivalent_m'],5)
        self.assertEqual(plan['groups'][0]['rows'][0]['physical_m'],60)

    def test_configured_tie_breaker_can_change_door_choice_after_equal_equivalent_cost(self):
        doc=document('best_ranked_access',False);doc['recommendation']['penalties'].update(short_gap_m=50,long_gap_m=50)
        _,_,physical=calculated(doc=doc);self.assertEqual(best_ids(physical),('a2','b1'))
        doc['recommendation']['tie_breaker']='lower_penalty'
        _,_,penalties=calculated(doc=doc);self.assertEqual(best_ids(penalties),('a1','b1'))

    def test_incomplete_candidate_never_claims_best_door_automatically(self):
        _,_,plan=calculated('best_ranked_access',requests=[('a1','b1','A','B')]);group=plan['groups'][0]
        self.assertEqual(group['missing_combination_count'],3);self.assertFalse(group['comparison_complete'])
        self.assertIsNone(group['selected_pair_id']);self.assertEqual(group['offered_pair_ids'],[])
        self.assertTrue(group['best_known_pair_id']);self.assertEqual(len(group['missing_combinations_sample']),3)

    def test_partial_offer_is_labeled_without_removing_known_options(self):
        _,_,plan=calculated(requests=[('a1','b1','A','B')]);group=plan['groups'][0]
        self.assertEqual(len(group['offered_pair_ids']),1);self.assertFalse(group['comparison_complete'])

    def test_search_uncertainty_prevents_automatic_choice(self):
        snapshot,candidate,_=calculated('best_ranked_access');candidate['report']['pairs'][0]['limits_reached']=['time_limit']
        candidate['package']['report_sha256']=digest(candidate['report']);group=compare(snapshot,candidate)['groups'][0]
        self.assertFalse(group['comparison_complete']);self.assertIsNone(group['selected_pair_id'])

    def test_directional_journeys_are_separate_groups(self):
        requests=[('a1','b1','A','B'),('b1','a1','B','A')]
        _,_,plan=calculated(requests=requests)
        self.assertEqual({(g['origin_locality_id'],g['destination_locality_id']) for g in plan['groups']},{('A','B'),('B','A')})
        self.assertTrue(all(g['missing_combination_count']==3 for g in plan['groups']))

    def test_inactive_or_unavailable_or_role_disabled_door_is_not_expected(self):
        for change in ({'active':False},{'access_availability':'unavailable'},{'origin':False}):
            snapshot=source();snapshot['pois'][1].update(change)
            _,_,plan=calculated(snapshot=snapshot,requests=[('a1','b1','A','B'),('a1','b2','A','B')])
            self.assertTrue(plan['groups'][0]['comparison_complete']);self.assertEqual(plan['groups'][0]['expected_access_combinations'],2)

    def test_unverified_service_or_locality_never_authorizes_an_automatic_choice(self):
        for change in ('service','locality','node'):
            snapshot=source()
            if change=='service':snapshot['access_services']=[]
            elif change=='locality':snapshot['localities'][0]['review_status']='pending'
            else:snapshot['pois'][1]['source_node_id']='missing'
            _,_,plan=calculated('best_ranked_access',snapshot=snapshot,requests=[('a1','b1','A','B')])
            self.assertIsNone(plan['groups'][0]['selected_pair_id']);self.assertFalse(plan['groups'][0]['comparison_complete'])

    def test_unknown_adequacy_does_not_silently_exclude_a_door(self):
        snapshot=source();snapshot['pois'][0]['source_metadata']={'access_suitability':{'visual':{'status':'unsuitable','note':'Registro fictício de dificuldade.','reviewed_at':'2026-11-22T01:00:00Z'}}}
        _,_,plan=calculated('best_ranked_access',snapshot=snapshot)
        self.assertEqual(best_ids(plan),('a1','b1'));self.assertFalse(plan['approval_granted'])

    def test_absent_policy_and_absent_locality_context_are_not_implicit_permissions(self):
        _,_,plan=calculated(None);self.assertFalse(plan['configured']);self.assertEqual(plan['groups'][0]['offered_pair_ids'],[])
        _,_,legacy=calculated(requests=[('a1','b1','','')])
        self.assertFalse(legacy['groups']);self.assertEqual(len(legacy['pairs_without_locality_context']),1)

    def test_shared_access_does_not_invent_internal_navigation(self):
        snapshot=source();snapshot['pois'][0]['served_locality_ids']=['A','B']
        _,_,plan=calculated(snapshot=snapshot,requests=[('a1','a1','A','B')])
        row=plan['groups'][0]['rows'][0];self.assertIsNone(row['recommended_route_id'])
        self.assertEqual(row['search_status'],'shared_access_no_traversal');self.assertFalse(plan['groups'][0]['comparison_complete'])

    def test_rehashed_altered_cost_or_preference_is_rejected(self):
        snapshot,candidate,_=calculated()
        for kind in ('cost','tier','distance'):
            altered=copy.deepcopy(candidate);route=altered['package']['pairs'][0]['routes'][0]
            if kind=='tier':route['recommendation_group']+=1
            else:
                route['distance_m']+=1;route['score']['equivalent_m']+=1
                if kind=='cost':route['score']['physical_m']+=1
            with self.subTest(kind=kind),self.assertRaises(ConfigurationError):compare(snapshot,altered)

    def test_snapshot_replacement_or_invalid_policy_is_rejected(self):
        snapshot,candidate,_=calculated();snapshot['revision']+=1
        with self.assertRaises(ConfigurationError):compare(snapshot,candidate)
        for value in ('none',True,[]):
            doc=document();doc['accesses']['choice_policy']=value
            with self.assertRaises(ConfigurationError):configure(doc)

    def test_comparison_is_repeatable_and_uses_stable_residual_order(self):
        snapshot,candidate,plan=calculated();self.assertEqual(plan,compare(snapshot,candidate))
        reverse=copy.deepcopy(candidate);reverse['package']['pairs'].reverse();reverse['report']['pairs'].reverse();reverse['package']['report_sha256']=digest(reverse['report'])
        self.assertEqual(plan['groups'],compare(snapshot,reverse)['groups'])

class AccessConsumerContractTests(unittest.TestCase):
    def test_complete_contract_retains_every_combination_and_provenance(self):
        from novo_empacotador.access_choices import consumer_contract
        for policy in ('offer_relevant_alternatives','best_ranked_access'):
            _,candidate,plan=calculated(policy)
            contract=consumer_contract(plan)
            self.assertEqual(contract['policy'],policy)
            self.assertEqual(contract['candidate_sha256'],digest(candidate))
            self.assertEqual(contract['configuration_sha256'],plan['configuration_sha256'])
            self.assertEqual(len(contract['groups'][0]['combinations']),4)
            self.assertEqual([r['rank'] for r in contract['groups'][0]['combinations']],[1,2,3,4])
            self.assertEqual(plan,compare(source(),candidate))

    def test_partial_unconfigured_or_unscoped_comparison_cannot_become_a_consumer_contract(self):
        from novo_empacotador.access_choices import consumer_contract
        _,_,plan=calculated(requests=[('a1','b1','A','B')]);self.assertIsNone(consumer_contract(plan))
        _,_,plan=calculated(policy=None);self.assertIsNone(consumer_contract(plan))
        _,_,plan=calculated();plan['pairs_without_locality_context']=['other'];self.assertIsNone(consumer_contract(plan))

class AccessChoiceWorkspaceTests(unittest.TestCase):
    setUp=workspace_fixture.WorkspaceTests.setUp
    tearDown=workspace_fixture.WorkspaceTests.tearDown
    wait=workspace_fixture.WorkspaceTests.wait

    def test_seventh_preparation_includes_consumer_contract_and_preserves_sixth(self):
        from novo_empacotador.package_readiness import report
        native=source();native['access_services']=[]
        for point in native['pois']:
            point.update(origin=True,destination=True,access_service_ids=['service-'+point['id']])
            native['access_services'].append({'id':'service-'+point['id'],'from':point['id'],'to':point['served_locality_ids'][0],'review_status':'confirmed','mode':'direct','priority':'primary'})
        mapped=self.w.import_map(native);text=cuts_fixture.fixture_toml(cuts_fixture.editorial_config())
        for section,key,value in [('accesses','choice_policy','offer_relevant_alternatives'),('selection','mode','explicit'),('selection','locality_ids',['A','B'])]:text=set_toml(text,section,key,value)
        cfg=self.w.import_configuration(text)
        pairs=[{'origin_id':a,'destination_id':b,'origin_locality_id':'A','destination_locality_id':'B'} for a in ('a1','a2') for b in ('b1','b2')]
        done=self.wait(self.w.start(mapped['key'],cfg['key'],pairs)['key']);self.assertEqual(done['status'],'completed')
        actions=self.w.prepare_actions(done['candidate_key']);story=self.w.prepare_narrative(actions['key']);adapt=self.w.prepare_adaptation(story['key'])
        values={'package_id':'synthetic-consumer','package_version':'1','purpose':'guidance'}
        old=self.w._package_body(adapt['key'],values,'2026-11-22T03:00:00Z',method_version='package-preparation/6')
        self.assertNotIn('producer_access_choices',old['manifest_draft'])
        self.assertTrue(any(b['code']=='access_choice_consumer_integration_required' for b in old['blockers']))
        new=self.w.prepare_package(adapt['key'],**values);body=new['preparation']
        self.assertEqual(new,self.w.package_preparation(new['key']))
        self.assertEqual(body['method_version'],'package-preparation/7')
        self.assertEqual(len(body['manifest_draft']['producer_access_choices']['groups'][0]['combinations']),4)
        self.assertEqual(body['manifest_draft']['compatibility']['min_app_version'],'0.21.0')
        self.assertFalse(any(b['code']=='access_choice_consumer_integration_required' for b in body['blockers']))
        self.assertEqual(next(s for s in report(new)['stages'] if s['id']=='access_choice_consumer')['status'],'complete')
        self.assertTrue(body['export_blocked']);self.assertFalse(body['approval_granted'])
        self.assertEqual(old,self.w._package_body(adapt['key'],values,'2026-11-22T03:00:00Z',method_version='package-preparation/6'))

    def test_configuration_revision_and_http_report_are_pinned(self):
        mapped=self.w.import_map(source());text=CONFIG
        for section,key,value in [('accesses','choice_policy','offer_relevant_alternatives'),('selection','mode','explicit'),('selection','locality_ids',['A','B'])]:text=set_toml(text,section,key,value)
        cfg=self.w.import_configuration(text)
        edited=self.w.revise_configuration(cfg['key'],{'accesses.choice_policy':'best_ranked_access'},'Selecionar a melhor combinação')
        self.assertIn('offer_relevant_alternatives oferece',edited['toml'])
        self.assertEqual(self.w.read('configurations',cfg['key']),cfg)
        pairs=[{'origin_id':a,'destination_id':b,'origin_locality_id':'A','destination_locality_id':'B'} for a in ('a1','a2') for b in ('b1','b2')]
        done=self.wait(self.w.start(mapped['key'],edited['key'],pairs)['key']);self.assertEqual(done['status'],'completed')
        server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/access-choices/{done["candidate_key"]}') as response:record=json.load(response)
            self.assertEqual(record,self.w.access_choices(done['candidate_key']));self.assertEqual(record['sha256'],digest(record['plan']))
            self.assertTrue(record['plan']['groups'][0]['selected_pair_id'])
        finally:server.shutdown();server.server_close();thread.join()

class AccessChoicePreparationTests(unittest.TestCase):
    setUp=cuts_fixture.CutTests.setUp
    tearDown=cuts_fixture.CutTests.tearDown

    def test_new_preparation_freezes_plan_and_preserves_historical_five(self):
        from novo_empacotador.package_readiness import report
        cfg=self.w.revise_configuration(self.cfg['key'],{'accesses.choice_policy':'best_ranked_access'},'Configurar escolha fictícia')
        job=self.w.start(self.map['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        actions=self.w.prepare_actions(done['candidate_key']);story=self.w.prepare_narrative(actions['key']);adapt=self.w.prepare_adaptation(story['key'])
        values={'package_id':'synthetic-choices','package_version':'1','purpose':'guidance'}
        old=self.w._package_body(adapt['key'],values,'2026-11-22T01:00:00Z',method_version='package-preparation/5')
        self.assertNotIn('access_choice_plan',old)
        new=self.w.prepare_package(adapt['key'],**values)
        self.assertEqual(new,self.w.package_preparation(new['key']))
        self.assertEqual(new['preparation']['access_choice_plan'],self.w.access_choices(done['candidate_key'])['plan'])
        stage=next(s for s in report(new)['stages'] if s['id']=='access_choice_consumer')
        self.assertEqual(stage['status'],'blocked');self.assertFalse(new['preparation']['approval_granted'])
        self.assertEqual(old,self.w._package_body(adapt['key'],values,'2026-11-22T01:00:00Z',method_version='package-preparation/5'))

if __name__=='__main__':unittest.main()
