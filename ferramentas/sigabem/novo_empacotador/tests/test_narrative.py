import copy,json,sys,unittest,threading,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.narrative import compose_narrative,validate_narrative,spoken_distance
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.config import ConfigurationError
from novo_empacotador.reviewing import materialize_review
from test_actions import source_shape
from test_scripting import editorial_config,make_candidate,add_text
from test_reviewing import manual_review
import test_cuts

def metric_fixture(enabled=True,template=True):
    source=source_shape(changes={i:{'piso_tatil':False} for i in (2,3,4)})
    doc=editorial_config();doc['preparation']={'allow_metric_guidance':enabled}
    if template:doc['editorial']['templates']['metric_distance']=['Siga por {distance}.','Percorra {distance}.']
    else:doc['editorial']['templates'].pop('metric_distance',None)
    candidate=make_candidate(source,doc);plan=prepare_action_plan(candidate,source)
    return source,candidate,plan

class NarrativeTests(unittest.TestCase):
    def test_metric_distance_covers_each_action_and_records_sources(self):
        _,candidate,plan=metric_fixture();before=copy.deepcopy(plan);out=compose_narrative(candidate,plan)
        metric=[e for e in out['routes'][0]['events'] if e['kind']=='metric_movement']
        self.assertTrue(metric);self.assertIn('30 metros',metric[0]['text']);self.assertTrue(metric[0]['evidence']['length_sources'])
        self.assertEqual(plan,before);self.assertTrue(validate_narrative(out,plan,candidate));self.assertEqual(out,compose_narrative(candidate,plan))
    def test_disabled_or_absent_metric_catalogue_preserves_unresolved_action(self):
        for enabled,template in ((False,True),(True,False)):
            with self.subTest(enabled=enabled,template=template):
                _,candidate,plan=metric_fixture(enabled,template);out=compose_narrative(candidate,plan)
                self.assertFalse(any(e['kind']=='metric_movement' for e in out['routes'][0]['events']))
                self.assertTrue(any(e['kind']=='unresolved_action' and e['evidence']['action']['mode']=='metric_guidance' for e in out['routes'][0]['events']))
    def test_metre_precision_without_zero_metre_instruction(self):
        for length,text in ((.01,'menos de um metro'),(.99,'menos de um metro'),(1.,'aproximadamente um metro'),(1.5,'aproximadamente 2 metros'),(15.49,'aproximadamente 15 metros')):
            self.assertEqual(spoken_distance(length),text)
        for value in (0,-1,float('nan'),float('inf'),True,'10'):
            with self.assertRaises(ConfigurationError):spoken_distance(value)
    def test_native_prose_verbatim_and_arrival_is_conditional_on_confirmation(self):
        source,candidate,plan=metric_fixture();record=add_text(source,'arrival');record['text']='Texto territorial sintético.'
        from novo_empacotador.scripting import text_hash
        record['text_hash']=text_hash(record['text']);candidate=make_candidate(source,editorial_config());plan=prepare_action_plan(candidate,source)
        events=compose_narrative(candidate,plan)['routes'][0]['events'];arrival=next(e for e in events if e['kind']=='native_text')
        self.assertEqual(arrival['text'],record['text']);self.assertEqual(arrival['stage'],'after_final_checkpoint_confirmation')
        self.assertEqual(events[-1]['kind'],'farewell');self.assertLess(events.index(next(e for e in events if e['kind']=='checkpoint_pending')),events.index(arrival))
        self.assertTrue(any(e['kind']=='initial_orientation_pending' and e['text'] is None for e in events))
    def test_confirmation_policy_first_every_off(self):
        for frequency in ('first_checkpoint','every_checkpoint','off'):
            source=source_shape();doc=editorial_config();doc['editorial']['confirmation_reminder']['frequency']=frequency
            candidate=make_candidate(source,doc);plan=prepare_action_plan(candidate,source);events=compose_narrative(candidate,plan)['routes'][0]['events']
            expected=0 if frequency=='off' else 1 if frequency=='first_checkpoint' else len(plan['routes'][0]['sections'])
            self.assertEqual(sum(e['kind']=='confirmation_reminder' for e in events),expected)
            self.assertEqual(sum(e['kind']=='checkpoint_pending' for e in events),len(plan['routes'][0]['sections']))
    def test_manual_metric_command_is_preserved_without_double_narration(self):
        _,candidate,plan=metric_fixture();route=plan['routes'][0];section=next(s for s in route['sections'] if any(a.get('mode')=='metric_guidance' for a in s['actions']))
        action=next(a for a in section['actions'] if a.get('mode')=='metric_guidance')
        change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Instrução métrica sintética revisada.','presentation':'at_action'}
        reviewed=materialize_review(plan,candidate,manual_review(plan,candidate,[change]));out=compose_narrative(candidate,reviewed)
        events=[e for e in out['routes'][0]['events'] if action['id'] in e['action_ids']]
        self.assertEqual(len(events),1);self.assertEqual(events[0]['text'],change['text'])
    def test_warnings_precede_movements_at_the_same_position(self):
        _,candidate,plan=metric_fixture();events=compose_narrative(candidate,plan)['routes'][0]['events']
        warning=next(e for e in events if e['kind']=='warning');movements=[e for e in events if e['kind']=='metric_movement' and e['offset']==warning['offset']]
        self.assertTrue(movements);self.assertLess(warning['index'],movements[0]['index'])
    def test_altered_text_duplicate_coverage_and_approval_are_rejected(self):
        _,candidate,plan=metric_fixture();out=compose_narrative(candidate,plan)
        for kind in ('text','duplicate','approval'):
            changed=copy.deepcopy(out)
            if kind=='text':changed['routes'][0]['events'][-1]['text']='Adulterado'
            elif kind=='duplicate':changed['routes'][0]['events'].append(next(e for e in changed['routes'][0]['events'] if e['action_ids']))
            else:changed['operational']=True
            with self.assertRaises(ConfigurationError):validate_narrative(changed,plan,candidate)
    def test_warning_is_anticipated_before_manually_anticipated_action(self):
        source=source_shape(changes={3:{'tactile_defect':True}});candidate=make_candidate(source,editorial_config());plan=prepare_action_plan(candidate,source)
        route=plan['routes'][0];section=route['sections'][0];action=next(a for a in section['actions'] if a.get('start_offset')==3)
        change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],
                'text':'Comando sintético antecipado.','presentation':'section_start'}
        reviewed=materialize_review(plan,candidate,manual_review(plan,candidate,[change]));out=compose_narrative(candidate,reviewed);events=out['routes'][0]['events']
        warning=next(e for e in events if e['kind']=='warning');command=next(e for e in events if e['text']==change['text'])
        self.assertEqual(warning['offset'],0);self.assertEqual(warning['evidence']['physical_offset'],3);self.assertLess(warning['index'],command['index'])
        self.assertTrue(any(p['code']=='warning_anticipated_for_composite_review' for p in out['routes'][0]['pending']))

class NarrativeWorkspaceTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown
    change=test_cuts.CutTests.change
    def test_narrative_is_pinned_to_plan_and_manual_revision(self):
        base=self.w.prepare_actions(self.key);a=self.w.prepare_narrative(base['key']);self.assertEqual(a,self.w.narrative(a['key']))
        self.assertEqual(a,self.w.prepare_narrative(base['key']))
        section=base['action_plan']['routes'][0]['sections'][0];action=section['actions'][0]
        change={'kind':'action_text','route_id':self.route,'section_id':section['section_id'],'action_id':action['id'],'text':'Comando sintético para narrativa.','presentation':'at_action'}
        review=self.w.revise_actions(base['key'],0,[change],'Sintético','Revisar a narrativa')
        b=self.w.prepare_narrative(base['key'],review['key']);self.assertNotEqual(a['key'],b['key']);self.assertIn(change['text'],json.dumps(b,ensure_ascii=False));self.assertEqual(a,self.w.narrative(a['key']))
        cut=self.change();c=self.w.prepare_narrative(cut['action_plan_key']);self.assertEqual(len(c['narrative']['routes'][0]['events'])>0,True)
        with self.assertRaises(ConfigurationError):self.w.prepare_narrative(cut['action_plan_key'],review['key'])
    def test_saved_narrative_tampering_is_detected(self):
        base=self.w.prepare_actions(self.key);saved=self.w.prepare_narrative(base['key']);saved['narrative']['routes'][0]['events'][-1]['text']='Adulterado'
        self.w._path('narratives',saved['key']).write_text(json.dumps(saved),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.narrative(saved['key'])
    def test_narrative_http_preparation_and_export(self):
        from novo_empacotador.server import make_server
        base=self.w.prepare_actions(self.key);server=make_server(self.w,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        root=f'http://127.0.0.1:{server.server_port}'
        try:
            request=urllib.request.Request(root+'/api/prepare-narrative',json.dumps({'base_plan_key':base['key']}).encode(),{'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:saved=json.load(response)
            with urllib.request.urlopen(root+'/api/narratives/'+saved['key']) as response:self.assertEqual(saved,json.load(response))
        finally:server.shutdown();server.server_close();thread.join()

