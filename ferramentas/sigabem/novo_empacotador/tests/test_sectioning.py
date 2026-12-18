import copy
import itertools
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import configure, digest, ConfigurationError
from novo_empacotador.model import graph_from_snapshot, Request
from novo_empacotador.pipeline import build_candidate
from novo_empacotador.sectioning import BOUNDARIES, validate_settings, draft_route, prepare_section_draft, _partition
from novo_empacotador.workspace import Workspace
from novo_empacotador.server import make_server
from test_workspace import CONFIG

def settings(**changes):
    return {'target_segments':4,'min_length_m':10.,'max_length_m':50.,
            'boundaries':dict(zip(BOUNDARIES,(True,True,True,False,False,True,False))),**changes}

def config_text():
    cfg=settings()
    return CONFIG+'\n[sections]\ntarget_segments = 4\nmin_length_m = 10.0\nmax_length_m = 50.0\n[sections.boundaries]\n'+''.join(f'{k} = {str(v).lower()}\n' for k,v in cfg['boundaries'].items())

def chain(count=8,changes=None,lengths=None):
    attrs={'rua':False,'piso_tatil':True,'escada':False,'rampa':False,
           'vehicle_crossing':False,'vehicle_shared_circulation':False,'directions':['forward','reverse']}
    return {'project_id':'synthetic-section-map','revision':1,
            'nodes':{f'n{i}':[i*.0001,(i%2)*.0001] for i in range(count+1)},
            'segments':[{'id':f'e{i}','nodeA':f'n{i}','nodeB':f'n{i+1}',
                         'length_m':lengths[i] if lengths else 10.,**attrs,**(changes or {}).get(i,{})} for i in range(count)],
            'pois':[{'id':'o','source_node_id':'n0'},{'id':'d','source_node_id':f'n{count}'}]}

def candidate(snapshot,reverse=False):
    import tomllib
    config=configure(tomllib.loads(config_text()))
    graph=graph_from_snapshot(snapshot,config)
    n=len(snapshot['segments'])
    req=Request('d' if reverse else 'o','o' if reverse else 'd',f'n{n}' if reverse else 'n0','n0' if reverse else f'n{n}')
    return build_candidate(graph,config,[req])

class SectioningTests(unittest.TestCase):
    def test_default_four_segments_and_exact_coverage(self):
        source=chain();c=candidate(source);before=copy.deepcopy(c)
        out=prepare_section_draft(c,source);sections=out['routes'][0]['sections']
        self.assertEqual([len(s['segment_ids']) for s in sections],[4,4])
        self.assertEqual([e for s in sections for e in s['segment_ids']],[f'e{i}' for i in range(8)])
        self.assertTrue(all(s['checkpoint']['reference'] is None for s in sections))
        self.assertEqual(out['approval']['field'],'not_evaluated');self.assertEqual(c,before)
        self.assertEqual(out,prepare_section_draft(c,source))

    def test_non_tactile_span_and_nested_street_crossing(self):
        source=chain(changes={i:{'piso_tatil':False,**({'vehicle_crossing':True,'vehicle_crossing_type':'street'} if i==3 else {})} for i in (2,3,4)})
        out=prepare_section_draft(candidate(source),source)
        sections=out['routes'][0]['sections']
        self.assertEqual([(s['start_offset'],s['end_offset']) for s in sections],[(0,2),(2,3),(3,4),(4,5),(5,8)])
        self.assertTrue(all(s['exception_context'] for s in sections))
        self.assertEqual(sum(s['length_m'] for s in sections),80)

    def test_physical_crossing_not_split_by_targets(self):
        source=chain(count=7,changes={i:{'vehicle_crossing':True,'vehicle_crossing_type':'street','vehicle_crossing_id':'one'} for i in range(7)})
        sections=prepare_section_draft(candidate(source),source)['routes'][0]['sections']
        self.assertEqual(len(sections),1);self.assertIn('above_max_length',sections[0]['exceptions'])

    def test_reverse_traversal_keeps_directions_and_boundaries(self):
        source=chain(count=5,changes={1:{'escada':True,'step_count':4}})
        out=prepare_section_draft(candidate(source,True),source)
        sections=out['routes'][0]['sections']
        self.assertEqual([e['segment_id'] for s in sections for e in s['oriented_segments']],['e4','e3','e2','e1','e0'])
        self.assertTrue(all(e['direction']=='reverse' for s in sections for e in s['oriented_segments']))
        stairs=next(s for s in sections if s['segment_ids']==['e1'])
        self.assertEqual((stairs['start_node'],stairs['end_node']),('n2','n1'))

    def test_ramp_and_single_step_flags_are_independent(self):
        source=chain(changes={2:{'escada':True,'step_count':1},5:{'rampa':True}})
        c=candidate(source)
        self.assertEqual(len(prepare_section_draft(c,source)['routes'][0]['sections']),2)
        cfg=settings();cfg['boundaries']['isolate_single_steps']=True;cfg['boundaries']['isolate_ramps']=True
        graph=graph_from_snapshot(source,configure(c['package']['configuration']['effective']['configuration']))
        pair=c['package']['pairs'][0];out=draft_route(graph,pair['routes'][0],pair['request'],cfg)
        self.assertIn(['e2'],[s['segment_ids'] for s in out['sections']]);self.assertIn(['e5'],[s['segment_ids'] for s in out['sections']])

    def test_single_long_native_segment_stays_indivisible(self):
        source=chain(1,lengths=[120.]);out=prepare_section_draft(candidate(source),source)
        self.assertEqual(out['routes'][0]['sections'][0]['length_m'],120)
        self.assertIn('above_max_length',out['routes'][0]['sections'][0]['exceptions'])

    def test_unknown_data_and_unsupported_obstacle_boundaries_are_pending(self):
        source=chain(1,changes={0:{'piso_tatil':None,'escada':True,'step_count':None}})
        c=candidate(source);config=configure(c['package']['configuration']['effective']['configuration']);graph=graph_from_snapshot(source,config)
        cfg=settings();cfg['boundaries']['isolate_obstacle_passages']=True
        pair=c['package']['pairs'][0];out=draft_route(graph,pair['routes'][0],pair['request'],cfg)
        codes={p['code'] for p in out['pending']}
        self.assertTrue({'stair_count_unknown','boundary_information_unknown','obstacle_passage_boundaries_not_supported'} <= codes)
        self.assertFalse(any(e['condition']=='non_tactile' for e in out['boundary_events']))

    def test_snapshot_mismatch_and_unselected_plan_are_rejected(self):
        source=chain();c=candidate(source);other=copy.deepcopy(source);other['revision']=2
        with self.assertRaises(ConfigurationError):prepare_section_draft(c,other)
        c['preparation_plan'].append({'route_id':'discarded'})
        with self.assertRaises(ConfigurationError):prepare_section_draft(c,source)

    def test_discarded_alternative_is_not_prepared(self):
        import tomllib
        source=chain();shortcut=copy.deepcopy(source['segments'][0])
        shortcut.update(id='shortcut',nodeA='n0',nodeB='n8',length_m=5.,piso_tatil=False)
        source['segments'].append(shortcut)
        doc=tomllib.loads(config_text());doc['distribution']={'max_routes_per_pair':1}
        config=configure(doc);graph=graph_from_snapshot(source,config)
        c=build_candidate(graph,config,[Request('o','d','n0','n8')])
        self.assertGreater(len(c['report']['pairs'][0]['candidate_inventory']),1)
        draft=prepare_section_draft(c,source)
        self.assertEqual(len(draft['routes']),1)
        self.assertEqual(draft['routes'][0]['route_id'],c['package']['pairs'][0]['routes'][0]['id'])
        self.assertNotIn('shortcut',[e for s in draft['routes'][0]['sections'] for e in s['segment_ids']])

    def test_settings_validate_at_import_without_silent_values(self):
        for change in ({'target_segments':True},{'target_segments':11},{'min_length_m':0},{'max_length_m':5},{'reuse_level':70}):
            with self.subTest(change=change),self.assertRaises(ConfigurationError):validate_settings(settings(**change))
        with self.assertRaises(ConfigurationError):validate_settings(None)

    def test_partition_matches_exhaustive_small_cases(self):
        cfg=settings()
        for lengths in ([5,5,5,5,5],[3,40,3,40,3],[80,1,1,1,1,1],[10]*8):
            def cost(ends):
                start=0;total=0
                for end in ends:
                    length=sum(lengths[start:end]);total+=((end-start-4)/4)**2+(max(0,10-length)/10)**2+(max(0,length-50)/50)**2;start=end
                return round(total,12),len(ends),ends
            n=len(lengths)
            possibilities=[tuple(i+1 for i,b in enumerate(bits) if b)+(n,) for bits in itertools.product((False,True),repeat=n-1)]
            self.assertEqual(_partition(lengths,cfg),min(possibilities,key=cost))

class PreparationWorkspaceTests(unittest.TestCase):
    def test_frozen_configuration_idempotence_and_http_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);m=w.import_map(chain());cfg=w.import_configuration(config_text())
            job=w.start(m['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
            for _ in range(300):
                done=w.job(job['key'])
                if done['status'] not in {'queued','running'}:break
                time.sleep(.01)
            self.assertEqual(done['status'],'completed',done)
            before=w._path('candidates',done['candidate_key']).read_bytes()
            # New config must not affect preparation of the previous candidate.
            w.revise_configuration(cfg['key'],{'sections.target_segments':2},'Different future target')
            server=make_server(w);thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                url=f'http://127.0.0.1:{server.server_port}'
                req=urllib.request.Request(url+'/api/prepare-sections',data=json.dumps({'candidate_key':done['candidate_key']}).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})
                record=json.load(urllib.request.urlopen(req))
                self.assertEqual(record['preparation']['settings']['target_segments'],4)
                self.assertEqual(len(record['preparation']['routes']),len(w.candidate(done['candidate_key'])['preparation_plan']))
                self.assertEqual(record,w.prepare_sections(done['candidate_key']))
                saved=json.load(urllib.request.urlopen(url+'/api/preparations/'+record['key']))
                self.assertEqual(record,saved);self.assertEqual(before,w._path('candidates',done['candidate_key']).read_bytes())
            finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
