import copy
import unittest
from pyproj import Transformer
from tatil.network_adjustment import Network, observed_traverse, fingerprint


def fixture():
    inverse=Transformer.from_crs('EPSG:32723','EPSG:4326',always_xy=True)
    points={n:list(inverse.transform(684000+x,7466000+y)) for n,x,y in [('a',0,0),('b',10,0),('c',10,10),('d',0,10),('e',20,0)]}
    segments=[]
    for sid,a,b,tactile in [('1','a','b',True),('2','b','c',True),('3','c','d',True),('4','d','a',True),('5','b','e',False)]:
        segments.append(dict(id=sid,number=sid,rev=1,geometry=dict(type='LineString',coordinates=[points[a],points[b]]),attributes=dict(nodeA=a,nodeB=b,piso_tatil=tactile)))
    return dict(id='base',project_id='project',map_revision=1,segments=segments,geojson=dict(type='FeatureCollection',features=[dict(id=s['id'],geometry=s['geometry'],properties=dict(type='route')) for s in segments]))


class NetworkTests(unittest.TestCase):
    def test_preserves_anchor_topology_original_and_non_tactile(self):
        base=fixture();before=fingerprint(base);net=Network(base)
        p=net.propose(dict(fixed_nodes=['a'],observations=[dict(kind='length',segment_id='1',value=11,sigma=.02,source='trena',reference='map_endpoints',quantity='horizontal')]))
        changes={c['segment_id']:c for c in p['changes']}
        self.assertIn('5',changes)
        self.assertEqual(changes['1']['after']['coordinates'][0],base['segments'][0]['geometry']['coordinates'][0])
        self.assertEqual(changes['1']['after']['coordinates'][1],changes['5']['after']['coordinates'][0])
        self.assertLess(abs(p['checks'][0]['residual']),.1)
        self.assertEqual(fingerprint(base),before);self.assertFalse(p['can_apply'])

    def test_rejects_wrong_measurement_reference_and_nan(self):
        net=Network(fixture())
        for reference,value in [('alert_centres',12),('map_endpoints',float('nan'))]:
            with self.assertRaises(ValueError):net.propose(dict(observations=[dict(kind='length',segment_id='1',value=value,sigma=.1,source='video',reference=reference,quantity='horizontal')]))

    def test_cycles_and_repeated_visits(self):
        net=Network(fixture());circuits=net.suggest();self.assertEqual(len(circuits),1)
        self.assertEqual(circuits[0]['kind'],'circuit');self.assertEqual(len(circuits[0]['visits']),4)
        r=net.route([dict(segment_id='1',direction='A-B'),dict(segment_id='1',direction='B-A')]);self.assertEqual(r['kind'],'circuit')
        with self.assertRaises(ValueError):net.route([dict(segment_id='1'),dict(segment_id='3')])

    def test_loop_closure_not_forced(self):
        legs=[dict(visit_id=str(i),length_m=l,azimuth_deg=a,source='trena e direções conferidas') for i,(l,a) in enumerate([(10,0),(10,90),(10,180),(9,270)])]
        r=observed_traverse(legs,True);self.assertAlmostEqual(r['closure_error_m'],1);self.assertEqual(r['total_m'],39)
        with self.assertRaises(ValueError):observed_traverse([legs[0],legs[0]])

    def test_holdout_does_not_enter_solve(self):
        net=Network(fixture());o=dict(kind='length',segment_id='1',value=11,sigma=.1,source='trena',reference='map_endpoints',quantity='horizontal')
        a=net.propose(dict(observations=[o]));b=net.propose(dict(observations=[o,{**o,'value':100,'holdout':True}]))
        self.assertEqual(a['changes'],b['changes']);self.assertGreater(b['checks'][1]['normalized_residual'].__abs__(),100)

    def test_turn_convention(self):
        net=Network(fixture());p=net.propose(dict(observations=[dict(kind='turn',node_id='b',incoming='1',outgoing='2',value=90,sigma=1,source='esquadro')]))
        self.assertAlmostEqual(p['checks'][0]['before'],90,places=4)

    def test_inconsistent_node_coordinates_refused(self):
        b=fixture();b['segments'][1]['geometry']['coordinates'][0]=[-43,-23]
        with self.assertRaises(ValueError):Network(b).propose(dict(observations=[{}]))

    def test_building_conflict_flagged(self):
        b=fixture();coords=b['segments'][0]['geometry']['coordinates'];x,y=coords[1]
        b['geojson']['features'].append(dict(id='building',properties=dict(source_layer_id='edificacoes-contornos'),geometry=dict(type='Polygon',coordinates=[[[x-.00001,y-.00001],[x+.0001,y-.00001],[x+.0001,y+.0001],[x-.00001,y+.0001],[x-.00001,y-.00001]]])))
        p=Network(b).propose(dict(observations=[dict(kind='length',segment_id='1',value=11,sigma=.1,source='trena',reference='map_endpoints',quantity='horizontal')]))
        self.assertTrue(any('building' in c['building_conflicts'] for c in p['changes']))

if __name__=='__main__':unittest.main()
