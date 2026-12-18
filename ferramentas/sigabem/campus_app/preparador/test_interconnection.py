import copy,unittest
from unittest.mock import patch
import core,interconnection,localities

def project():
    p=core.new_project('Ensaio sintético')
    nodes={'a':[0,0],'b':[0.0001,0],'c':[0.0002,0],'d':[0.0003,0]}
    segments=[{'id':a+b,'nodeA':a,'nodeB':b,'piso_tatil':True,'geometry':{'type':'LineString','coordinates':[nodes[a],nodes[b]]}} for a,b in [('a','b'),('b','c')]]
    p['source']={'sha256':'synthetic','snapshot':{'revision':1,'nodes':nodes,'segments':segments,'pois':[{'id':i,'name':i.upper(),'source_node_id':i} for i in nodes]}}
    p['selected_poi_ids']=['a','b','c']
    return p

class InterconnectionTests(unittest.TestCase):
    def test_all_ordered_pairs_and_no_mutation(self):
        p=project();before=copy.deepcopy(p);progress=[]
        r=interconnection.check(p,lambda *v:progress.append(v))
        self.assertEqual(r['pair_count'],6);self.assertEqual(r['connected'],6)
        self.assertTrue(r['all_pairs_have_route']);self.assertEqual(before,p)
        self.assertEqual(progress[-1][:2],(6,6))
    def test_missing_and_disconnected_accesses(self):
        p=project();p['selected_poi_ids']=['a','d']
        r=interconnection.check(p);self.assertEqual(r['unavailable'],2)
        self.assertTrue(all(x['status']=='access_pending' for x in r['pairs']))
        p['source']['snapshot']['pois'][-1].pop('source_node_id')
        self.assertFalse(interconnection.check(p)['all_pairs_have_route'])
    def test_direction_examined_independently(self):
        p=project();p['selected_poi_ids']=['a','b']
        graph={'node:a':[('node:b','ab',1)],'node:b':[]}
        with patch.object(interconnection,'build_graph',return_value=(graph,{}, {'ab':{'piso_tatil':True}}, [])):
            r=interconnection.check(p)
        self.assertEqual([x['status'] for x in r['pairs']],['connected','disconnected'])
    def test_stair_fallback_is_reported(self):
        p=project();p['source']['snapshot']['segments'][0]['escada']=True
        r=interconnection.check(p)
        self.assertEqual(r['connected'],6)
        self.assertTrue(any(x.get('connectivity_tier')=='barriers' and 'escada' in x['warning'] for x in r['pairs']))
    def test_no_connection_by_coordinate_proximity(self):
        p=project();p['source']['snapshot']['pois'][1]['source_node_id']='unknown'
        p['source']['snapshot']['pois'][1]['coordinates']=[0,0]
        r=interconnection.check(p);self.assertEqual(r['connected'],2)
    def test_shared_node_not_empty_trajectory(self):
        p=project();p['selected_poi_ids']=['a','b'];p['source']['snapshot']['pois'][1]['source_node_id']='a'
        r=interconnection.check(p)
        self.assertEqual([x['status'] for x in r['pairs']],['shared_arrival']*2)
        self.assertTrue(r['all_pairs_have_route']);self.assertEqual(r['shared_access'],2);self.assertEqual(r['unavailable'],0)
        self.assertTrue(all('segment_ids' not in x for x in r['pairs']))
    def test_needs_two_destinations(self):
        p=project();p['selected_poi_ids']=['a']
        with self.assertRaises(ValueError):interconnection.check(p)
    def test_separate_components(self):
        p=project();s=p['source']['snapshot'];s['nodes']['e']=[0.0004,0]
        s['segments'].append({'id':'de','nodeA':'d','nodeB':'e','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[s['nodes']['d'],s['nodes']['e']]}})
        p['selected_poi_ids']=['a','d']
        self.assertEqual([x['status'] for x in interconnection.check(p)['pairs']],['disconnected']*2)
    def test_locality_alternative_access_rescues_connection(self):
        p=project()
        config={'contract_version':localities.VERSION,'localities':[{'id':i,'name':i,'type':'unit_establishment','operational_status':'unknown','destination_selection':'included'} for i in ['multi','other']], 'accesses':[{'id':i,'poi_id':i,'availability':'unknown','navigation_enabled':'enabled','priority':'primary'} for i in ['a','b','d']], 'access_services':[{'id':i,'access_id':i,'locality_id':'other' if i=='b' else 'multi','mode':'direct','review_status':'confirmed'} for i in ['a','b','d']]}
        p['locality_configuration']=config;p['selected_poi_ids']=['a','b','d']
        r=interconnection.check(p);self.assertEqual(r['destination_count'],2);self.assertEqual(r['connected'],2)
        self.assertTrue(all(x.get('origin_access_id')!='d' and x.get('destination_access_id')!='d' for x in r['pairs']))

if __name__=='__main__':unittest.main()
