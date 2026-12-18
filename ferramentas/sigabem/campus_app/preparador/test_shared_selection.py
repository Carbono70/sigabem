import copy,unittest
import localities,source_context
import test_source_context,test_locality_units

class SharedSelectionTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_source_context.ContextTests();self.fixture.setUp();self.fixture.configured();self.p=self.fixture.p
    def test_no_origin_exceptions_for_all_excluded_localities(self):
        c=self.p['locality_configuration']
        for name in ('Galeria','EdUFF','Lanchonete','Centro de Vivências','Auditório M','Biblioteca F'):
            c['localities'].append({'id':name,'name':name,'type':'unit_establishment','operational_status':'unknown','destination_selection':'excluded','origin_selection':'included'})
        before=copy.deepcopy(c)
        for p in c['localities']:
            if p['destination_selection']=='excluded':
                with self.assertRaises(ValueError):localities.resolve_unit(c,p['id'],role='origin',project=self.p)
                self.assertEqual(localities.eligible(self.p,c,p['id'],'origin'),[])
        self.assertEqual(c,before)
    def test_history_does_not_remove_destination_from_origin_list(self):
        c=self.p['locality_configuration'];place=next(p for p in c['localities'] if p['id']=='pics');place['origin_selection']='excluded'
        before=copy.deepcopy(c)
        self.assertEqual(source_context.origin_state(self.p,'pics'),'included')
        self.assertEqual(localities.resolve_unit(c,'pics',role='origin',project=self.p),'pics')
        wire=localities.navigation_extension(self.p)
        self.assertEqual(next(p for p in wire['localities'] if p['id']=='pics')['origin_selection'],'included')
        self.assertEqual(c,before)
    def test_unknown_disabled_or_unavailable_access_is_symmetric(self):
        c=self.p['locality_configuration'];a=next(a for a in c['accesses'] if a['poi_id']=='pics')
        self.assertEqual(a['availability'],'unknown')
        for field,value in [('navigation_enabled','unknown'),('navigation_enabled','disabled'),('availability','unavailable')]:
            temp=copy.deepcopy(c);access=next(a for a in temp['accesses'] if a['poi_id']=='pics');access[field]=value
            self.assertEqual(localities.eligible(self.p,temp,'pics','origin'),localities.eligible(self.p,temp,'pics','destination'))
            self.assertEqual(localities.eligible(self.p,temp,'pics','origin'),[])
    def test_units_keep_shared_curated_choices_and_own_accesses(self):
        fixture=test_locality_units.UnitTests();fixture.setUp();fixture.curated();p=fixture.p;c=p['locality_configuration'];parent='sigabem:locality:ru'
        for role in ('origin','destination'):
            with self.assertRaises(ValueError):localities.resolve_unit(c,parent,role=role,project=p)
            unit=localities.resolve_unit(c,parent,'sigabem:locality:ru:ref1',role=role,project=p)
            self.assertEqual([a['poi_id'] for a in localities.eligible(p,c,unit,role)],['a'])
        c['localities'][1]['destination_selection']='excluded'
        for role in ('origin','destination'):
            with self.assertRaises(ValueError):localities.resolve_unit(c,parent,'sigabem:locality:ru:ref1',role=role,project=p)
    def test_missing_graph_link_is_pending_not_curatorial_exclusion(self):
        for p in self.p['source']['snapshot']['pois']:
            if p['id']=='pics':p['source_node_id']=None
        self.assertEqual(source_context.destination_state(self.p,'pics'),'included')
        self.assertEqual(source_context.origin_state(self.p,'pics'),'included')
        self.assertEqual(localities.eligible(self.p,self.p['locality_configuration'],'pics'),[])

if __name__=='__main__':unittest.main()
