import copy, unittest
import localities

class LocalityTests(unittest.TestCase):
    def setUp(self):
        self.p={'source':{'snapshot':{'pois':[{'id':str(i),'source_id':'final/GRG-FINAL-POI-GRA-NO-0'+str(i),'source_node_id':'n'+str(i)} for i in (15,16)]}},'routes':[],'selected_poi_ids':['15','16']}
        self.c=localities.iacs_proposal(self.p)
    def test_iacs_one_option_two_stable_accesses(self):
        before=copy.deepcopy(self.p)
        self.assertEqual(len(localities.validate(self.p,self.c)['localities']),1)
        self.assertEqual([a['poi_id'] for a in localities.eligible(self.p,self.c,'sigabem:locality:iacs')],['15','16'])
        self.assertEqual(before,self.p)
    def test_physical_and_navigation_states_independent(self):
        self.c['accesses'][0].update(availability='available',navigation_enabled='disabled')
        self.assertEqual([a['poi_id'] for a in localities.eligible(self.p,self.c,'sigabem:locality:iacs')],['16'])
        self.c['accesses'][1]['availability']='unavailable'
        self.assertEqual(localities.eligible(self.p,self.c,'sigabem:locality:iacs'),[])
    def test_inactive_or_undecided_not_destination(self):
        for k,v in [('operational_status','inactive'),('destination_selection','undecided')]:
            c=copy.deepcopy(self.c);c['localities'][0][k]=v
            self.assertEqual(localities.eligible(self.p,c,'sigabem:locality:iacs'),[])
    def test_invalid_references_ids_and_cycles(self):
        for change in ('duplicate','reference','cycle','building'):
            c=copy.deepcopy(self.c)
            if change=='duplicate':c['accesses'].append(c['accesses'][0])
            if change=='reference':c['access_services'][0]['access_id']='missing'
            if change=='cycle':c['locality_relations']=[{'id':'r','parent_id':'sigabem:locality:iacs','child_id':'sigabem:locality:iacs','kind':'part_of','review_status':'confirmed'}]
            if change=='building':c['access_services'][0]['mode']='building_access'
            with self.assertRaises(ValueError):localities.validate(self.p,c)
    def test_unknown_preserved_and_no_legacy_inference(self):
        self.p['source']['snapshot']['pois'].append({'id':'other','name':'IACS','building_id':'same'})
        issues=localities.report(self.p,self.c)['issues']
        self.assertIn({'id':'other','issue':'legacy_unassociated'},issues)
        self.assertTrue(any(i['issue']=='availability_unknown' for i in issues))
    def test_export_blocks_disabled_existing_route(self):
        self.p['locality_configuration']=self.c
        self.p['routes']=[{'origin':'15','destination':'16'}]
        self.c['accesses'][0]['navigation_enabled']='disabled'
        with self.assertRaises(ValueError):localities.manifest_extension(self.p)
    def test_export_preserves_contract(self):
        self.p['locality_configuration']=self.c
        self.assertEqual(localities.manifest_extension(self.p)['contract_version'],'localities-v1')
    def test_no_proposal_when_source_access_missing(self):
        self.p['source']['snapshot']['pois'].pop()
        with self.assertRaises(ValueError):localities.iacs_proposal(self.p)

if __name__=='__main__':unittest.main()
