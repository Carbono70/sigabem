import copy,unittest
import core,localities,locality_selection as sel,interconnection,source_context
import test_locality_units as units
import test_preparation_flow as flow

class PackageSelectionTests(unittest.TestCase):
    def ru(self):
        f=units.UnitTests();f.setUp();f.curated();return f.p
    def test_ru_selects_parent_and_expands_both_units_without_generic_arrival(self):
        p=self.ru();p['selected_locality_ids']=['sigabem:locality:ru']
        self.assertEqual(len(sel.effective(p)),2);self.assertEqual(set(core.selected_pois(p)),{'a','b'})
        self.assertEqual(interconnection.check(p)['pair_count'],2)
        with self.assertRaises(ValueError):localities.resolve_unit(p['locality_configuration'],'sigabem:locality:ru')
    def test_empty_explicit_selection_does_not_revert_to_old_pois(self):
        p=self.ru();p['selected_locality_ids']=[]
        self.assertEqual(core.selected_pois(p),[]);self.assertEqual(interconnection.destinations(p)[0],[])
        with self.assertRaises(ValueError):interconnection.check(p)
    def test_selection_preserves_map_configuration_routes_and_audio(self):
        p=self.ru();before=copy.deepcopy(p);ids=sel.validate(p,['sigabem:locality:ru'])
        self.assertEqual(p,before);self.assertEqual(ids,['sigabem:locality:ru'])
    def test_removing_destination_archives_and_restores_routes_without_losing_audio(self):
        p=self.ru();p['routes']=[{'id':'keep-route','origin':'a','destination':'b'}];p['audio']={'keep':{'reviewed':True}}
        before=copy.deepcopy(p['routes']);sel.apply(p,[])
        self.assertEqual(p['routes'],[]);self.assertEqual(p['selection_route_archive'][0]['route'],before[0])
        self.assertEqual(p['audio'],{'keep':{'reviewed':True}})
        sel.apply(p,['sigabem:locality:ru']);self.assertEqual(p['routes'],before);self.assertEqual(p['selection_route_archive'],[])
    def test_can_override_map_defaults_and_select_units_but_not_unknown_ids(self):
        p=self.ru()
        with self.assertRaises(ValueError):sel.validate(p,['absent'])
        for state in ('excluded','undecided'):
            p['locality_configuration']['localities'][0]['destination_selection']=state
            self.assertEqual(sel.validate(p,['sigabem:locality:ru']),['sigabem:locality:ru'])
        p['selected_locality_ids']=['sigabem:locality:ru:ref1']
        self.assertEqual(sel.effective(p),['sigabem:locality:ru:ref1'])
    def test_wire_selection_overrides_undecided_source_and_preserves_full_catalog(self):
        p=self.ru();p['selected_locality_ids']=['sigabem:locality:ru:ref1']
        for l in p['locality_configuration']['localities']:l['destination_selection']='undecided'
        before=copy.deepcopy(p['locality_configuration']);wire=localities.navigation_extension(p)
        self.assertEqual(len(wire['localities']),len(before['localities']))
        for l in wire['localities']:
            self.assertEqual(l['source_destination_selection'],'undecided')
            self.assertEqual(l['destination_selection'],'included' if l['id'].endswith('ref1') else 'excluded')
        self.assertEqual(set(core.selected_pois(p)),{'a'})
        self.assertEqual(p['locality_configuration'],before)
    def test_unselecting_used_locality_is_rejected_without_modifying_route(self):
        p=self.ru();p['routes']=[{'origin':'a','destination':'b'}];before=copy.deepcopy(p)
        with self.assertRaises(ValueError):sel.validate(p,[])
        self.assertEqual(p,before)
    def test_new_selection_can_include_previous_unselected_accesses(self):
        p=self.ru();p['selected_locality_ids']=[]
        self.assertEqual(sel.validate(p,['sigabem:locality:ru']),['sigabem:locality:ru'])
    def test_wire_excludes_unselected_localities_without_changing_map_curation(self):
        p=self.ru();p['selected_locality_ids']=[];before=copy.deepcopy(p['locality_configuration'])
        wire=localities.navigation_extension(p)
        self.assertTrue(all(l['destination_selection']=='excluded' and l['origin_selection']=='excluded' for l in wire['localities']))
        self.assertEqual(p['locality_configuration'],before)
    def test_legacy_project_is_not_implicitly_rewritten(self):
        p=self.ru();before=copy.deepcopy(p);self.assertEqual(sel.selected(p),['sigabem:locality:ru'])
        self.assertNotIn('selected_locality_ids',p);self.assertEqual(p,before)
    def test_bulk_generation_counts_locality_pairs_and_keeps_ru_unit_identity(self):
        p=self.ru();p['source']['snapshot']['project_id']='synthetic';p['selected_locality_ids']=['sigabem:locality:ru'];p['alternatives_per_pair']=1
        report=core.add_all_routes(p)
        self.assertEqual(report['pairs'],2);self.assertEqual(report['added'],2)
        self.assertTrue(all(r['origin_parent_locality_id']=='sigabem:locality:ru' and r['destination_parent_locality_id']=='sigabem:locality:ru' for r in p['routes']))
        self.assertEqual(core.add_all_routes(p)['added'],0)

if __name__=='__main__':unittest.main()
