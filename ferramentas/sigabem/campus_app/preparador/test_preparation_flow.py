import copy,unittest
import core,editorial,native_localities,route_presentations,section_partition
import test_navigation_texts as fixtures

class PreparationFlowTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.NavigationTextsTests();fixture.setUp();self.p=fixture.p;self.r=fixture.r
    def test_presentations_are_drafts_and_do_not_replace_legacy_text(self):
        original=copy.deepcopy(self.p['routes']);audio=copy.deepcopy(self.p['audio'])
        result=route_presentations.propose(self.p,self.r['id']);self.assertEqual(len(result['added']),4)
        self.assertEqual(self.p['routes'],original);self.assertEqual(self.p['audio'],audio)
        self.assertTrue(all(e['review_status']=='draft' for e in self.p['navigation_texts']['entries']))
        full=next(e for e in self.p['navigation_texts']['entries'] if e['purpose']=='journey_overview' and e['target_type']=='route')
        self.assertIn('estimados pelo mapa',full['text']);self.assertNotIn('N metros',full['text'])
        again=route_presentations.propose(self.p,self.r['id']);self.assertEqual(again['added'],[])
    def test_presentation_warns_on_stairs_without_claiming_exclusive_access(self):
        self.p['source']['snapshot']['segments'][0].update(escada=True,piso_tatil=False)
        route_presentations.propose(self.p,self.r['id'])
        text=' '.join(e['text'] for e in self.p['navigation_texts']['entries'])
        self.assertIn('escada cadastrada',text);self.assertIn('sem piso tátil',text);self.assertNotIn('apenas através',text)
    def test_partition_preview_and_approval_do_not_rewrite_routes(self):
        before=copy.deepcopy(self.p['routes']);plan=section_partition.preview(self.p)
        self.assertEqual(self.p['routes'],before);section_partition.approve(self.p,plan)
        self.assertEqual(self.p['routes'],before)
        self.assertEqual([s for x in plan['routes'][0]['sections'] for s in x['segment_ids']],self.r['segment_ids'])
        editorial.suggest(self.p,self.r,replace=True)
        self.assertEqual(self.r['editorial']['section_partition_id'],plan['id'])
    def test_partition_rejects_stale_or_modified_plan(self):
        plan=section_partition.preview(self.p);plan['routes'][0]['sections'][0]['segment_ids'].reverse()
        with self.assertRaises(ValueError):section_partition.approve(self.p,plan)
    def test_opposite_direction_is_not_geometric_reuse(self):
        core.add_route(self.p,'c','a',['bc','ab'],'Volta')
        plan=section_partition.preview(self.p,{'reuse_level':100})
        self.assertEqual(plan['metrics']['geometry_reuse_ratio'],0)
    def test_only_final_cut_when_no_intermediate_reference(self):
        self.r['editorial']['endpoint_references']={}
        plan=section_partition.preview(self.p,{'min_section_m':.01,'max_section_m':.1})
        self.assertEqual(len(plan['routes'][0]['sections']),1)
        self.assertEqual(plan['routes'][0]['sections'][0]['length_warning'],'long')

class NativeLocalitiesTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.NavigationTextsTests();fixture.setUp();self.p=fixture.p
        self.p['source']['snapshot']['locality_context']={'records':[
            {'id':'native-building','kind':'source','rev':2,'data':{'type':'locality_record','schema_version':1,'name':'Prédio','locality_type':'building','operational_status':'active','destination_selection':'included','review_status':'confirmed'}},
            {'id':'native-unit','kind':'source','rev':1,'data':{'type':'locality_record','schema_version':1,'name':'Unidade','locality_type':'unit_establishment','operational_status':'unknown','destination_selection':'excluded','review_status':'confirmed','building_locality_id':'native-building'}},
            {'id':'service','kind':'relation','data':{'type':'access_service','from':'a','to':'native-building','mode':'direct','review_status':'confirmed'}}]}
        for p in self.p['source']['snapshot']['pois']:p['active']=True
    def test_native_ids_states_and_shared_list_preserved(self):
        before=copy.deepcopy(self.p);proposal=native_localities.proposal(self.p);c=proposal['configuration']
        self.assertEqual([p['id'] for p in c['localities']],['native-building','native-unit'])
        self.assertEqual(c['localities'][1]['destination_selection'],'excluded')
        self.assertEqual(c['accesses'][0]['availability'],'unknown');self.assertEqual(c['accesses'][0]['navigation_enabled'],'enabled')
        self.assertEqual(c['locality_relations'][0]['parent_id'],'native-building');self.assertEqual(before,self.p)
    def test_legacy_building_id_or_name_does_not_create_service(self):
        self.p['source']['snapshot']['pois'][1].update(name='Prédio',building_id='native-building')
        c=native_localities.proposal(self.p)['configuration'];self.assertEqual(len(c['access_services']),1)
    def test_existing_configuration_is_not_overwritten(self):
        self.p['locality_configuration']={'kept':'user data'}
        r=native_localities.proposal(self.p);self.assertTrue(r['has_existing_configuration']);self.assertEqual(self.p['locality_configuration'],{'kept':'user data'})
    def test_unknown_service_mode_is_pending_not_assumed_direct(self):
        self.p['source']['snapshot']['locality_context']['records'][-1]['data'].pop('mode')
        r=native_localities.proposal(self.p)
        self.assertEqual(r['configuration']['access_services'][0]['review_status'],'pending')
        self.assertTrue(any(i['issue']=='access_mode_pending' for i in r['issues']))
    def test_explicit_unknown_navigation_is_not_overridden_by_legacy_active(self):
        self.p['source']['snapshot']['pois'][0]['source_metadata']={'navigation_enabled':'unknown','access_availability':'available'}
        access=native_localities.proposal(self.p)['configuration']['accesses'][0]
        self.assertEqual(access['navigation_enabled'],'unknown');self.assertEqual(access['availability'],'available')

if __name__=='__main__':unittest.main()
