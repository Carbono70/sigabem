import copy
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.config import ConfigurationError,configure,digest
from novo_empacotador.metric_continuity import runs,settings
from novo_empacotador.narrative import compose_narrative,validate_narrative
from novo_empacotador.adaptation import adapt
from test_actions import source_shape
from test_scripting import add_reference,make_candidate
from test_landmark_narration import document,branch

def fixture(side='right',enabled=True,change=None):
    x=-1 if side=='right' else 1
    points=[[0,0],[.0001,0],[.0002,0],[.0002,-.0001],[.0002,-.0002],[.0002,-.0003],
            [.0002+x*.0001,-.0003],[.0002+x*.0002,-.0003],[.0002+x*.0003,-.0003]]
    lengths=[4.467777408438907,16.009164450209727,15.852723512793652,11.82329270204452,19.099592959865184]
    changes={i:{'piso_tatil':False,'piso':'Pedra','length_m':lengths[i]} for i in range(5)}
    if change:changes[change[0]].update(change[1])
    source=source_shape(points,changes)
    for point in source['pois']:point['name']='Entrada '+point['id']
    refs={}
    for offset in (1,3,4):
        branch(source,'n'+str(offset),tactile=False)
        data=add_reference(source,offset=offset,scope='topology_and_route_logic')
        data.update(reference_kind='operational',reference_description='Encontro técnico sem marco perceptível.',physical_passage_confirmed=False)
        source['editor_records'][-1]['id']='technical-'+str(offset)
        refs['technical-'+str(offset)]=digest(data)
    doc=document()
    if enabled:doc['guidance']['metric_continuity']={'enabled':True,'collinear_tolerance_degrees':1.0,'technical_reference_hashes':refs}
    candidate=make_candidate(source,doc)
    return source,candidate,prepare_action_plan(candidate,source)

def events(candidate,plan,version='narrative/7'):
    return compose_narrative(candidate,plan,method_version=version)['routes'][0]['events']

class MetricContinuityTests(unittest.TestCase):
    def test_raw_lengths_are_summed_then_rounded_with_all_action_ids_retained(self):
        source,c,p=fixture();before=copy.deepcopy(p)
        n=compose_narrative(c,p,method_version='narrative/7')
        movement=next(e for e in n['routes'][0]['events'] if e['kind']=='landmark_guidance')
        self.assertEqual(movement['text'],'Prossiga por aproximadamente 20 metros. Vire à direita. Prossiga por aproximadamente 45 metros até reencontrar o piso tátil.')
        runs_=movement['evidence']['metric_runs']
        self.assertAlmostEqual(runs_[0]['length_m_before_rounding'],20.476941858648633)
        self.assertAlmostEqual(runs_[1]['length_m_before_rounding'],46.775609174703355)
        self.assertEqual(sum(len(r['technical_straight_action_ids']) for r in runs_),3)
        expected=[a['id'] for s in p['routes'][0]['sections'] for a in s['actions']]
        self.assertCountEqual(expected,[a for e in n['routes'][0]['events'] for a in e['action_ids']])
        self.assertEqual(p,before);self.assertTrue(validate_narrative(n,p,c));self.assertFalse(n['operational'])

    def test_both_entry_sides_are_spoken_after_the_resume_checkpoint(self):
        for side,word in [('left','esquerda'),('right','direita')]:
            with self.subTest(side=side):
                s,c,p=fixture(side);all_events=events(c,p)
                turn=next(a for sec in p['routes'][0]['sections'] for a in sec['actions'] if a['kind']=='turn' and a['offset']==5)
                entry=next(e for e in all_events if turn['id'] in e['action_ids'])
                self.assertIn('Vire à '+word,entry['text'])
                self.assertNotIn(turn['id'],entry['evidence']['implicit_tactile_bend_action_ids'])
                self.assertEqual(entry['evidence']['tactile_entry_turn_action_id'],turn['id'])
                prior=all_events[:all_events.index(entry)]
                self.assertTrue(any(e['stage']=='await_checkpoint_confirmation' and e['offset']==5 for e in prior))
                self.assertNotIn('bifurcação',entry['text'])

    def test_legacy_method_six_keeps_fragmented_prose_and_is_reproducible(self):
        s,c,p=fixture()
        old=events(c,p,'narrative/6');new=events(c,p)
        old_text=next(e['text'] for e in old if e['kind']=='landmark_guidance')
        self.assertIn('4 metros. Siga em frente.',old_text)
        self.assertNotEqual(old,new);self.assertEqual(old,events(c,p,'narrative/6'))
        s,c,p=fixture(enabled=False)
        self.assertNotIn('metric_continuity_context',p['routes'][0])

    def test_changed_reference_hash_or_physical_approval_blocks_grouping(self):
        for field,value in [('source_sha256','f'*64),('approval_scope','physical_guidance'),('checkpoint_approved',True)]:
            s,c,p=fixture()
            # Test the projected decision from the actual source, not an assumed graph degree.
            policy=settings(c['package']['configuration']['effective']['configuration'])
            from novo_empacotador.metric_continuity import project
            from novo_empacotador.model import graph_from_snapshot
            graph=graph_from_snapshot(s,configure(c['package']['configuration']['effective']['configuration']))
            r=p['routes'][0];sections=r['sections'];actions=[a for sec in sections for a in sec['actions']]
            moves=[a for a in actions if a['kind']=='traverse'];ids=[sid for a in moves for sid in a['segment_ids']]
            nodes,_=graph.traverse(ids,'n0');edges=[graph.edges[k] for k in ids]
            refs={a['end_offset']:copy.deepcopy(a['end_native_reference_candidates']) for a in moves if a['end_native_reference_candidates']}
            refs[1][0][field]=value
            proof=project(graph,nodes,edges,{t['offset']:t for t in r['transitions']},refs,set(),sections,policy)
            self.assertFalse(next(j for j in proof['joins'] if j['offset']==1)['mergeable'])

    def test_surface_risk_and_physical_markers_prevent_consolidation(self):
        for change in [(3,{'piso':'Concreto'}),(3,{'vehicle_crossing':True}),(3,{'rampa':True,'slope_direction':'forward'}),(3,{'flood_prone':True})]:
            s,c,p=fixture(change=change)
            proof=p['routes'][0]['metric_continuity_context']['joins']
            self.assertFalse(next(j for j in proof if j['offset']==3)['mergeable'])
            self.assertTrue(validate_narrative(compose_narrative(c,p,method_version='narrative/7'),p,c))

    def test_missing_continuity_proof_fails_instead_of_guessing(self):
        s,c,p=fixture();p['routes'][0].pop('metric_continuity_context')
        with self.assertRaises(ConfigurationError):events(c,p)

    def test_later_warning_offset_and_unclassified_junction_are_not_omitted(self):
        s,c,p=fixture();route=p['routes'][0];policy=settings(c['package']['configuration']['effective']['configuration'])
        actions=route['sections'][0]['actions']
        grouped=runs(actions,route['metric_continuity_context'],policy,{1})
        self.assertTrue(any(x['kind']=='turn' and x['action'].get('offset')==1 for x in grouped))
        d=c['package']['configuration']['effective']['configuration']
        d['guidance']['metric_continuity']['technical_reference_hashes']={}
        candidate=make_candidate(s,d);plan=prepare_action_plan(candidate,s)
        proof=plan['routes'][0]['metric_continuity_context']['joins']
        self.assertFalse(next(j for j in proof if j['offset']==1)['mergeable'])

    def test_ramp_entry_keeps_both_turn_and_ramp_instruction(self):
        s,c,p=fixture()
        for e in s['segments']:
            if e['id']=='e5':e.update(rampa=True,slope_direction='forward')
        for e in s['editor_records']:
            if e['id']=='e5':e['data']=copy.deepcopy(next(a for a in s['segments'] if a['id']=='e5'))
        c=make_candidate(s,c['package']['configuration']['effective']['configuration']);p=prepare_action_plan(c,s)
        text=' '.join(e['text'] or '' for e in events(c,p))
        self.assertIn('Vire à direita. Suba a rampa',text)

    def test_invalid_configuration_is_rejected(self):
        for value in [True,{}, {'enabled':True,'collinear_tolerance_degrees':2,'technical_reference_hashes':{}},
                      {'enabled':True,'collinear_tolerance_degrees':1,'technical_reference_hashes':{'x':'wrong'}}]:
            d=document();d['guidance']['metric_continuity']=value
            with self.assertRaises(ConfigurationError):configure(d)

    def test_adaptation_preserves_new_prose_anchors_and_requires_new_version(self):
        s,c,p=fixture();n=compose_narrative(c,p,method_version='narrative/7')
        body=adapt(c,p,n,s,method_version='adaptation/7')
        self.assertTrue(all(r['status']=='draft' and not r['eligible'] for r in body['manifest_fields']['routes']))
        self.assertTrue(any('Vire à direita.' in (i['text'] or '') and i.get('start_anchor',{}).get('path_offset')==5 for i in body['manifest_fields']['instructions']))
        with self.assertRaises(ConfigurationError):adapt(c,p,n,s,method_version='adaptation/6')

    def test_workspace_selects_new_methods_and_reopens_old_method_exactly(self):
        from novo_empacotador.workspace import Workspace
        s,c,p=fixture()
        with tempfile.TemporaryDirectory() as directory:
            w=Workspace(directory);meta=c['package']['map']
            ck='a'*32;pk='b'*64
            mk=digest(meta['id'])[:32]+f"-r{meta['revision']}"
            w._write('maps',mk,{'key':mk,'snapshot':s,'sha256':digest(s)})
            w._write('candidates',ck,{'key':ck,'candidate':c,'sha256':digest(c)})
            w._write('action_plans',pk,{'key':pk,'candidate_key':ck,'action_plan':p,'sha256':digest(p)})
            old=w.prepare_narrative(pk,method_version='narrative/6')
            new=w.prepare_narrative(pk)
            self.assertEqual(new['narrative']['method_version'],'narrative/7')
            self.assertNotEqual(old['key'],new['key']);self.assertEqual(w.narrative(old['key']),old)
            adapted=w.prepare_adaptation(new['key'])
            self.assertEqual(adapted['adaptation']['method_version'],'adaptation/9')
            self.assertEqual(w.adaptation(adapted['key']),adapted)
            preparation=w.prepare_package(adapted['key'],'synthetic-landmarks','0.1.0','interface_test')['preparation']
            self.assertEqual(preparation['adaptation_sha256'],adapted['sha256'])
            self.assertFalse(preparation['approval_granted']);self.assertTrue(preparation['export_blocked'])
            self.assertTrue(all(r['status']=='draft' and not r['eligible'] for r in preparation['manifest_draft']['routes']))

if __name__=='__main__':unittest.main()
