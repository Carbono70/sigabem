import unittest
from tatil.geometry_evidence import apply_review
from tatil.route_analysis import analyze_route
from tatil.occurrence_detector import select_candidate

class AssistedTests(unittest.TestCase):
    def apply(self,r,**kw):return apply_review(r,dict(route_revision=1,**kw),100,3,1)
    def test_boundary_before_angle_and_invalidation(self):
        with self.assertRaises(ValueError):self.apply({},kind='angle',index=0,seconds=20,signed_turn_deg=45)
        r=self.apply({},kind='boundary',index=0,seconds=20)
        r=self.apply(r,kind='angle',index=0,seconds=20,signed_turn_deg=45,lines=[[.1,.9],[.3,.5],[.3,.5],[.8,.2]])
        self.assertEqual(r['turns']['0']['source'],'human_visual_estimate')
        r=self.apply(r,kind='boundary',index=0,seconds=21)
        self.assertNotIn('0',r['turns'])
    def test_rejected_boundary_invalidates_angle(self):
        r=self.apply({},kind='boundary',index=0,seconds=20)
        r=self.apply(r,kind='angle',index=0,seconds=20,signed_turn_deg=45)
        r=self.apply(r,kind='decision',validation_id='boundary-0',decision='rejected')
        self.assertNotIn('0',r['turns'])
    def test_limits_and_counts(self):
        r=self.apply({},kind='start',seconds=3,azimuth_deg=180,direction_source='map')
        r=self.apply(r,kind='finish',seconds=95)
        with self.assertRaises(ValueError):self.apply(r,kind='boundary',index=0,seconds=2)
        with self.assertRaises(ValueError):self.apply(r,kind='segment',index=0,assessment='reviewed',counts={'direcional':-1})
    def test_occurrence_memory_and_acceptance_invalidated(self):
        r=self.apply({},kind='accept_proposal')
        r=self.apply(r,kind='occurrence',occurrence_id='sample-1',seconds=12,category='broken',status='confirmed')
        self.assertNotIn('proposal_acceptance',r)
        self.assertEqual(r['occurrences']['sample-1']['category'],'broken')
        r=self.apply(r,kind='occurrence',occurrence_id='sample-1',seconds=12,category='manhole',status='rejected')
        self.assertEqual(len(r['occurrences']),1)
    def test_confidence_is_not_probability(self):
        self.assertIsNone(select_candidate({'normal':.31,'broken':.20},100))
        self.assertIsNone(select_candidate({'normal':.25,'broken':.26},100))
        self.assertIsNone(select_candidate({'normal':.2,'broken':.3},3))
        self.assertEqual(select_candidate({'normal':.2,'broken':.3},100)['confidence'],'low')
    def test_walkthrough_order_and_trimmed_counts(self):
        legs=[dict(segment_id=str(i),number=str(i),coordinates=[[i*.0001,0],[(i+1)*.0001,0]],map_length_m=11) for i in range(3)]
        media=dict(metadata=dict(duration_seconds=100),sha256='a'*64)
        review={'start':{'seconds':5,'azimuth_deg':180},'finish':{'seconds':90},'boundaries':{'0':{'seconds':30},'1':{'seconds':60}}}
        r=analyze_route(legs,None,media,review,None)
        self.assertEqual([q['kind'] for q in r['validations'][:5]],['start','segment','boundary','turn','segment'])
        self.assertEqual(r['rows'][0]['interval_seconds'],[5,30])
        self.assertEqual(r['rows'][-1]['interval_seconds'],[60,90])
        self.assertFalse(next(q for q in r['validations'] if q['id']=='turn-0')['blocked'])
        self.assertEqual(r['occurrence_assessment'],'not_evaluated')
    def test_closure_preserves_confirmed_angle(self):
        import math
        from tatil.geometry_evidence import proposed_chain
        coords=[[0,0],[.001,0],[.001,.001],[0,0]]
        rows=[dict(coordinates=[a,b],estimated_length_m=20,map_length_m=30) for a,b in zip(coords,coords[1:])]
        r=proposed_chain(rows,{'0':{'measurement':{'signed_turn_deg':45},'source':'human_visual_estimate'}})
        vectors=[[b-a for a,b in zip(l['points_m'][0],l['points_m'][1])] for l in r['legs']]
        a,b=vectors[:2]
        self.assertAlmostEqual(math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a[0]*b[0]+a[1]*b[1])),45)
    def test_boundary_change_reopens_segment_even_on_first_confirmation(self):
        r=self.apply({},kind='segment',index=0,assessment='reviewed',interval_seconds=[0,20])
        r=self.apply(r,kind='boundary',index=0,seconds=22)
        self.assertNotIn('0',r['segments'])
