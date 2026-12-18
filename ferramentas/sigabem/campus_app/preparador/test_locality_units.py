import copy,unittest
import core,localities,interconnection
from test_interconnection import project

class UnitTests(unittest.TestCase):
    def setUp(self):
        self.p=project()
        for p,suffix in zip(self.p['source']['snapshot']['pois'],['026','027','015','016']):p['source_id']='final/GRG-FINAL-POI-GRA-NO-'+suffix
        self.c=localities.ru_proposal(self.p)
    def curated(self):
        for p in self.c['localities']:p['destination_selection']='included'
        for a in self.c['accesses']:a['navigation_enabled']='enabled'
        self.p['locality_configuration']=self.c
    def test_names_hierarchy_and_no_state_inference(self):
        self.assertEqual([p['short_name'] for p in self.c['localities']],['RU','Ref1','Ref2'])
        self.assertTrue(all(p['operational_status']=='unknown' and p['destination_selection']=='undecided' for p in self.c['localities']))
        self.assertEqual([a['availability'] for a in self.c['accesses']],['unknown']*2)
        self.assertTrue(all(a['navigation_enabled']=='unknown' for a in self.c['accesses']))
    def test_no_automatic_unit_even_if_only_one(self):
        self.curated();parent='sigabem:locality:ru'
        with self.assertRaises(ValueError):localities.resolve_unit(self.c,parent)
        self.c['localities'][2]['destination_selection']='excluded'
        with self.assertRaises(ValueError):localities.resolve_unit(self.c,parent)
        with self.assertRaises(ValueError):localities.resolve_unit(self.c,parent,'sigabem:locality:ru:ref2')
        self.assertEqual(localities.resolve_unit(self.c,parent,'sigabem:locality:ru:ref1'),'sigabem:locality:ru:ref1')
        self.assertEqual(localities.eligible(self.p,self.c,parent),[])
    def test_wire_v2_and_minimum_version(self):
        self.curated();wire=localities.navigation_extension(self.p)
        self.assertEqual(wire['schema_version'],3);self.assertFalse(wire['unit_groups'][0]['allow_parent_access'])
        self.assertEqual(wire['localities'][1]['parent_id'],'sigabem:locality:ru')
        self.assertEqual(core.minimum_app_version(self.p),'0.14.0')
    def test_association_alone_does_not_create_unit_menu(self):
        self.c['unit_groups']=[]
        self.assertFalse(localities.requires_unit_selection(self.c))
        self.assertEqual(localities.unit_children(self.c,'sigabem:locality:ru'),[])
    def test_no_overwrite_existing_configuration(self):
        self.p['locality_configuration']=self.c;before=copy.deepcopy(self.p)
        with self.assertRaises(ValueError):localities.ru_proposal(self.p)
        self.assertEqual(before,self.p)
    def test_interconnection_checks_each_unit_not_nearest(self):
        self.curated();r=interconnection.check(self.p)
        self.assertEqual(r['destination_count'],2);self.assertEqual(r['pair_count'],2)
        self.assertTrue(all('ref' in x['origin'] and 'ref' in x['destination'] for x in r['pairs']))
        self.c['accesses'][1]['navigation_enabled']='disabled'
        self.assertEqual(interconnection.check(self.p)['unavailable'],2)

if __name__=='__main__':unittest.main()
