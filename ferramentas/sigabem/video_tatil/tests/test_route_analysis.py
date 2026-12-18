import unittest,tempfile
from pathlib import Path
from tatil.route_analysis import analyze_route,route_segments
from tatil.filming import FilmingStore
from tatil.video import atomic_json

class RouteTests(unittest.TestCase):
    def fixture(self):
        legs=[dict(segment_id=str(i),number=str(i),direction='A-B',coordinates=[[i*.0001,0],[(i+1)*.0001,0]],map_length_m=11.12) for i in range(3)]
        media=dict(sha256='a'*64,metadata=dict(duration_seconds=30))
        run=dict(run_id='test',settings=dict(tile_cm=25),counts=dict(direcional=30,alerta=4,indeterminado=0),coverage_complete=False,tiles=[dict(time_seconds=i+.5,type='direcional') for i in range(30)],blocks=[dict(id=str(i),start_seconds=i,end_seconds=i+1,counts=dict(direcional=1,alerta=0,indeterminado=0)) for i in range(30)]+[dict(id='alert',start_seconds=10,end_seconds=10,counts=dict(direcional=0,alerta=4,indeterminado=0))])
        return legs,media,run
    def test_conservation_sources_and_no_invented_positions(self):
        legs,media,run=self.fixture();r=analyze_route(legs,run,media,{},None)
        self.assertEqual(len(r['rows']),3)
        self.assertEqual(sum(s['estimated_counts']['direcional'] for s in r['rows']),30)
        self.assertEqual(sum(s['estimated_counts']['alerta'] for s in r['rows']),4)
        self.assertEqual(r['rows'][0]['angle_source'],'unknown')
        self.assertTrue(all(q['status']=='pending' for q in r['questions']))
        self.assertIsNone(r['partial_sketch_closure_m'])
        self.assertFalse(r['telemetry_available'])
    def test_confirmed_boundaries_remove_only_targeted_question(self):
        legs,media,run=self.fixture();r=analyze_route(legs,run,media,{'boundaries':{'0':{'seconds':8}},'coverage':'partial'},None)
        self.assertEqual(r['rows'][0]['interval_seconds'],[0,8])
        self.assertNotIn('boundary-0',[q['id'] for q in r['questions']])
        self.assertEqual(next(q for q in r['validations'] if q['id']=='boundary-0')['status'],'confirmed')
        self.assertEqual(sum(s['estimated_counts']['direcional'] for s in r['rows']),30)
    def test_no_video_does_not_invent_counts(self):
        legs,media,_=self.fixture();r=analyze_route(legs,None,media,{},None)
        self.assertIsNone(r['counts']);self.assertTrue(all(x['directional_nominal_m'] is None for x in r['rows']))
    def test_occurrence_time_is_not_distance(self):
        legs,media,run=self.fixture();floor={'review':{'observations':[dict(seconds=12,conditions=['ponding'],notes='água',measurement=None)]},'conditions':{'ponding':'Água'},'automatic':None}
        r=analyze_route(legs,run,media,{},floor);self.assertIsNone(r['occurrences'][0]['position_m']);self.assertEqual(r['occurrences'][0]['position_confidence'],'unlocated')
    def test_invalid_and_stale_reviews_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=FilmingStore(root/'filming',root/'uploads')
            base={'id':'b','project_id':'p','map_revision':1,'segments':[{'id':str(i),'attributes':{'piso_tatil':True}} for i in range(3)]}
            m=store.save_mission(dict(title='Circuito',route_kind='circuit',base=base,visits=[dict(segment_id=str(i),direction='A-B') for i in range(3)]))
            data=store.summary();data['executions'].append(dict(id='e',mission_id=m['id'],media=[dict(sha256='a'*64,metadata=dict(duration_seconds=30))],analyses=[]));atomic_json(store.file,data)
            req=dict(revision=0,route_revision=0,video='a'*64,kind='boundary',index=1,seconds=20)
            store.geometry_review('e',req)
            with self.assertRaises(ValueError):store.geometry_review('e',req)
            with self.assertRaises(ValueError):store.geometry_review('e',dict(req,revision=1,index=0,seconds=21))
            self.assertEqual(store.summary()['executions'][0]['revision'],1)
            with self.assertRaises(ValueError):store.update_route(m['id'],dict(revision=0,visits=[dict(segment_id='missing',direction='A-B')]),base)

    def test_proposal_priors_do_not_change_video_observations(self):
        from copy import deepcopy
        legs,media,run=self.fixture();a=analyze_route(legs,run,media,{},None)
        changed=deepcopy(legs)
        for leg in changed:leg['map_length_m']*=8;leg['coordinates']=[[0,0],[1,1]]
        b=analyze_route(changed,run,media,{},None)
        self.assertEqual([r['interval_seconds'] for r in a['rows']],[r['interval_seconds'] for r in b['rows']])
        self.assertNotEqual(a['reconstruction'],b['reconstruction'])
        self.assertEqual([r['estimated_length_m'] for r in a['rows']],[r['estimated_length_m'] for r in b['rows']])
        self.assertTrue(b['reconstruction']['complete'])
        self.assertTrue(all(r['proposal_coordinates'] is None for r in b['rows']))

    def test_alert_area_count_differs_from_crossed_depth_and_joints(self):
        legs,media,run=self.fixture()
        review={'scale':{'tile_cm':25,'joint_mm':4},'boundaries':{'0':{'seconds':10},'1':{'seconds':20}},'alerts':{'alert':{'seconds':10,'crossed_tiles':2}}}
        r=analyze_route(legs,run,media,review,None)
        self.assertEqual(sum(x['estimated_counts']['alerta'] for x in r['rows']),4)
        self.assertEqual(sum(x['alert_crossed_tiles'] for x in r['rows']),2)
        self.assertAlmostEqual(r['rows'][0]['estimated_length_m'],11*.25+10*.004)

    def test_video_angle_and_scale_persist_without_map(self):
        from tatil.geometry_evidence import apply_review,measured_chain
        points=[[100,100],[200,100],[200,200],[100,200],[100,250],[200,250],[200,250],[200,150]]
        r=apply_review({},dict(route_revision=0,kind='turn',index=0,seconds=10,points=points),30,3,0)
        self.assertAlmostEqual(r['turns']['0']['measurement']['signed_turn_deg'],90)
        r=apply_review(r,dict(route_revision=0,kind='scale',tile_cm=25,joint_mm=3),30,3,0)
        self.assertIn('0',r['turns'])
        chain=measured_chain([{'estimated_length_m':10},{'estimated_length_m':5}],r['turns'])
        self.assertTrue(chain['complete']);self.assertAlmostEqual(chain['legs'][1]['points_m'][1][1],5)
        with self.assertRaises(ValueError):apply_review(r,dict(route_revision=0,kind='scale',tile_cm=0),30,3,0)

if __name__=='__main__':unittest.main()

class ProposalTests(unittest.TestCase):
    def test_reject_and_reopen_persist(self):
        from tatil.geometry_evidence import apply_review
        r={'route_revision':1,'boundaries':{'0':{'seconds':10}}}
        r=apply_review(r,dict(route_revision=1,kind='decision',validation_id='boundary-0',decision='rejected'),30,3,1)
        self.assertNotIn('0',r['boundaries'])
        self.assertEqual(r['decisions']['boundary-0'],'rejected')
        r=apply_review(r,dict(route_revision=1,kind='boundary',index=0,seconds=12),30,3,1)
        self.assertNotIn('boundary-0',r['decisions'])
    def test_closed_proposal_connected(self):
        from tatil.geometry_evidence import proposed_chain
        coords=[[0,0],[.001,0],[.001,.001],[0,0]]
        rows=[dict(coordinates=[a,b],estimated_length_m=20,map_length_m=30) for a,b in zip(coords,coords[1:])]
        r=proposed_chain(rows,{})
        self.assertTrue(r['closed'])
        self.assertEqual(r['legs'][0]['points_m'][0],r['legs'][-1]['points_m'][-1])
        for a,b in zip(r['legs'],r['legs'][1:]):self.assertEqual(a['points_m'][-1],b['points_m'][0])
    def test_nonconsecutive_merge_rejected(self):
        from tatil.geometry_evidence import apply_review
        with self.assertRaises(ValueError):apply_review({},dict(route_revision=0,kind='topology',operation='merge',indices=[0,2]),30,3,0)
