import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.actions import turn_between,prepare_action_plan,validate_action_plan
from novo_empacotador.config import configure,ConfigurationError,digest
from novo_empacotador.model import graph_from_snapshot
from novo_empacotador.workspace import Workspace,set_toml
from novo_empacotador.server import make_server
from test_scripting import native_source,editorial_config,make_candidate,add_reference
from test_sectioning import config_text


def source_shape(points=None,changes=None):
    s=native_source(changes)
    points=points or [[i*.0001,0.] for i in range(9)]
    s['nodes']={f'n{i}':p for i,p in enumerate(points)}
    for segment in s['segments']:
        segment['geometry']={'type':'LineString','coordinates':[s['nodes'][segment['nodeA']],s['nodes'][segment['nodeB']]]}
        next(r for r in s['editor_records'] if r['id']==segment['id'])['data']=copy.deepcopy(segment)
    return s


def close_shape(distance=.5):
    points=[[0.,0.],[.0001,0.],[.0001,.0000045],[.0002,.0000045],[.0003,.0000045],
            [.0004,.0000045],[.0005,.0000045],[.0006,.0000045],[.0007,.0000045]]
    return source_shape(points,{0:{'rampa':True,'slope_direction':'forward'},1:{'length_m':distance}})


def fixture_toml(doc):
    text=config_text()
    for section,values in (('navigation_texts',doc['navigation_texts']),('editorial',{k:doc['editorial'][k] for k in ('close_decisions_m','merge_forward','farewell')}),('editorial.confirmation_reminder',doc['editorial']['confirmation_reminder']),('editorial.variation',doc['editorial']['variation']),('editorial.templates',doc['editorial']['templates'])):
        for key,value in values.items():text=set_toml(text,section,key,value)
    for rule in doc['editorial']['rules']:text+='\n[[editorial.rules]]\n'+''.join(k+' = '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in rule.items())
    return text


class ActionPlanTests(unittest.TestCase):
    def test_straight_segments_merge_only_inside_each_section(self):
        s=source_shape();c=make_candidate(s);p=prepare_action_plan(c,s)
        self.assertEqual([len(section['actions']) for section in p['routes'][0]['sections']],[1,1])
        self.assertEqual(p['routes'][0]['sections'][0]['actions'][0]['segment_ids'],['e0','e1','e2','e3'])
        self.assertTrue(validate_action_plan(p,c));self.assertFalse(p['operational'])
    def test_merge_forward_false_keeps_all_segment_movements(self):
        s=source_shape();doc=editorial_config();doc['editorial']['merge_forward']=False
        p=prepare_action_plan(make_candidate(s,doc),s)
        self.assertEqual(sum(len(sec['actions']) for sec in p['routes'][0]['sections']),8)
    def test_continuity_keeps_native_references_and_surface_changes(self):
        s=source_shape();add_reference(s,offset=2);s['segments'][3]['piso']='Material sintético diferente'
        p=prepare_action_plan(make_candidate(s),s);moves=[a for a in p['routes'][0]['sections'][0]['actions'] if a['kind']=='traverse']
        self.assertEqual([a['segment_ids'] for a in moves],[['e0','e1'],['e2'],['e3']])
        self.assertEqual(moves[0]['end_native_reference_candidates'][0]['entity_id'],'transition')
    def test_left_and_right_use_oriented_polyline_tangents(self):
        s=close_shape();c=make_candidate(s);p=prepare_action_plan(c,s)
        turns=p['routes'][0]['transitions']
        self.assertEqual(turns[0]['classification'],'left');self.assertAlmostEqual(turns[0]['angle_degrees'],90)
        self.assertEqual(turns[1]['classification'],'right');self.assertAlmostEqual(turns[1]['angle_degrees'],-90)
    def test_reverse_path_reverses_turn_side_and_slope(self):
        s=close_shape();p=prepare_action_plan(make_candidate(s,reverse=True),s)
        self.assertEqual(next(t for t in p['routes'][0]['transitions'] if t['node_id']=='n1')['classification'],'right')
        ramp=next(a for sec in p['routes'][0]['sections'] for a in sec['actions'] if a['kind']=='traverse' and 'e0' in a['segment_ids'])
        self.assertEqual(ramp['slope'],'down')
    def test_duplicate_polyline_vertices_do_not_change_tangent(self):
        s=close_shape();s['segments'][0]['geometry']['coordinates'].append(s['nodes']['n1'])
        graph=graph_from_snapshot(s,configure(editorial_config()));t=turn_between(graph.edges['e0'],'forward',graph.edges['e1'],'forward',s)
        self.assertEqual(t['classification'],'left')
    def test_missing_and_misaligned_geometry_are_not_replaced_by_node_chords(self):
        for kind in ('missing','misaligned'):
            s=close_shape()
            if kind=='missing':s['segments'][0].pop('geometry')
            else:s['segments'][0]['geometry']['coordinates'][-1]=[.00009,0.]
            p=prepare_action_plan(make_candidate(s),s)
            self.assertEqual(p['routes'][0]['transitions'][0]['classification'],'unknown')
    def test_close_pair_inside_section_uses_anchored_approach_at_start(self):
        s=close_shape();p=prepare_action_plan(make_candidate(s),s)
        clip=next(c for sec in p['routes'][0]['sections'] for c in sec['action_clips'] if c['expression']=='template:approach_then_close_pair')
        self.assertEqual(clip['offset'],0);self.assertIn('até o final da rampa',clip['variables']['reference_until'])
        self.assertEqual(len(clip['action_ids']),4)
    def test_equal_threshold_or_disabled_threshold_does_not_say_close(self):
        for distance,threshold in ((1.,1.),(.5,0.)):
            s=close_shape(distance);doc=editorial_config();doc['editorial']['close_decisions_m']=threshold
            p=prepare_action_plan(make_candidate(s,doc),s)
            self.assertFalse(any('close' in c['expression'] for sec in p['routes'][0]['sections'] for c in sec['action_clips']))
    def test_third_close_action_keeps_group_order_without_repeating_actions(self):
        points=[[0.,0.],[.0001,0.],[.0001,.0000045],[.0001045,.0000045],[.0001045,.0001],
                [.0001045,.0002],[.0001045,.0003],[.0001045,.0004],[.0001045,.0005]]
        s=source_shape(points,{0:{'rampa':True,'slope_direction':'forward'},1:{'length_m':.5},2:{'length_m':.5}})
        p=prepare_action_plan(make_candidate(s),s)
        clips=[c for sec in p['routes'][0]['sections'] for c in sec['action_clips']]
        self.assertEqual([c['expression'] for c in clips[:2]],['template:approach_then_close_pair','template:close_followup'])
        self.assertTrue(validate_action_plan(p,make_candidate(s)))
    def test_no_pair_crosses_mandatory_checkpoint(self):
        s=close_shape();doc=editorial_config();doc['sections']['boundaries']['isolate_ramps']=True;s['segments'][1]['rampa']=True
        p=prepare_action_plan(make_candidate(s,doc),s)
        self.assertFalse(any('close_pair' in c['expression'] for sec in p['routes'][0]['sections'] for c in sec['action_clips']))
    def test_vehicle_warning_or_metric_mode_prevents_close_grouping(self):
        s=close_shape();s['segments'][1].update(piso_tatil=False,vehicle_crossing=True,vehicle_crossing_type='street')
        p=prepare_action_plan(make_candidate(s),s)
        self.assertFalse(any('close' in c['expression'] for sec in p['routes'][0]['sections'] for c in sec['action_clips']))
    def test_metric_guidance_disabled_preserves_path_but_adds_pending(self):
        s=source_shape(changes={3:{'piso_tatil':False}});doc=editorial_config();doc['preparation']={'allow_metric_guidance':False}
        p=prepare_action_plan(make_candidate(s,doc),s)
        self.assertTrue(any(x['code']=='metric_guidance_disabled_or_not_configured' for x in p['routes'][0]['pending']))
        self.assertIn('e3',[e for sec in p['routes'][0]['sections'] for a in sec['actions'] if a['kind']=='traverse' for e in a['segment_ids']])
    def test_snapshot_mutation_and_tampered_action_coverage_are_rejected(self):
        s=source_shape();c=make_candidate(s);p=prepare_action_plan(c,s);other=copy.deepcopy(s);other['revision']=99
        with self.assertRaises(ConfigurationError):prepare_action_plan(c,other)
        p['routes'][0]['sections'][0]['actions'][0]['oriented_segments'].pop()
        with self.assertRaises(ConfigurationError):validate_action_plan(p,c)
    def test_candidate_is_unchanged_and_export_reproducible(self):
        s=close_shape();c=make_candidate(s);before=copy.deepcopy(c);p=prepare_action_plan(c,s)
        self.assertEqual(p,prepare_action_plan(c,s));self.assertEqual(c,before)
        self.assertFalse(p['audio_synthesized']);self.assertEqual(p['approval']['field'],'not_evaluated')
        self.assertTrue(any(x['code']=='initial_user_orientation_requires_review' for x in p['routes'][0]['pending']))


class ActionWorkspaceTests(unittest.TestCase):
    def test_http_persistence_uses_frozen_candidate_and_preserves_previous_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);m=w.import_map(close_shape());c=w.import_configuration(fixture_toml(editorial_config()))
            job=w.start(m['key'],c['key'],[{'origin_id':'o','destination_id':'d'}])
            for _ in range(300):
                done=w.job(job['key'])
                if done['status'] not in {'queued','running'}:break
                time.sleep(.01)
            self.assertEqual(done['status'],'completed',done)
            prior=w.prepare_editorial(done['candidate_key']);prior_bytes=w._path('editorials',prior['key']).read_bytes()
            w.revise_configuration(c['key'],{'editorial.close_decisions_m':0,'editorial.merge_forward':False},'Future candidate only')
            server=make_server(w);thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                url=f'http://127.0.0.1:{server.server_port}'
                req=urllib.request.Request(url+'/api/prepare-actions',data=json.dumps({'candidate_key':done['candidate_key']}).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})
                record=json.load(urllib.request.urlopen(req));self.assertEqual(record,w.prepare_actions(done['candidate_key']))
                self.assertEqual(record['action_plan']['settings'],{'close_decisions_m':1.,'merge_forward':True})
                self.assertEqual(record,json.load(urllib.request.urlopen(url+'/api/action-plans/'+record['key'])))
                self.assertEqual(prior_bytes,w._path('editorials',prior['key']).read_bytes())
            finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
