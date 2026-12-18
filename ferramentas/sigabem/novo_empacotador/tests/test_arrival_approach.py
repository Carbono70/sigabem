import copy, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.narrative import compose_narrative, validate_narrative
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.adaptation import adapt
from novo_empacotador.config import configure, ConfigurationError
from novo_empacotador.scripting import text_hash
from test_actions import source_shape
from test_scripting import editorial_config, make_candidate, add_text

def settings():
    return {'enabled':True,
        'straight_template':'Você vai encontrar o fim do caminho tátil. Prossiga em linha reta por {distance} até reencontrar o piso tátil.',
        'turning_template':'O piso tátil termina. Siga as mudanças de direção indicadas por {distance} até reencontrar o piso tátil.',
        'resume_confirmation':'Me avise pelo botão quando reencontrar o piso tátil.',
        'end_confirmation':'Me avise pelo botão quando encontrar o fim do piso tátil.',
        'street_warning':'Atenção: trata-se de uma travessia de via com possível circulação de veículos.',
        'parking_warning':'Atenção: o percurso cruza uma entrada ou saída de estacionamento, com possível circulação de veículos.',
        'vehicle_warning':'Atenção: há possibilidade de circulação de veículos neste trecho.'}

def fixture(changes=None,points=None,approach=True):
    source=source_shape(points=points,changes=changes)
    doc=editorial_config();doc['preparation']={'allow_metric_guidance':True}
    doc['guidance']={'distance_rounding':{'step_m':5,'threshold_m':10},'tactile_gaps':settings()}
    if approach:
        text='Atenção à mudança de paralelepípedos para concreto liso na porta.'
        record=add_text(source,'arrival','d',review_status='approved',fact_check_status='confirmed',reviewed_by='Ricardo',reviewed_at='2026-11-26T12:00:00-03:00')
        record['approach_guidance']={'text':text,'text_hash':text_hash(text),'review_status':'approved',
            'fact_check_status':'confirmed','reviewed_by':'Ricardo','reviewed_at':'2026-11-26T12:00:00-03:00',
            'delivery_stage':'before_final_checkpoint_confirmation'}
    candidate=make_candidate(source,doc)
    return source, candidate, prepare_action_plan(candidate,source,native_selection_version=2)

class ApproachTests(unittest.TestCase):
    def test_notice_before_final_movement_and_arrival_after_confirmation(self):
        source,candidate,plan=fixture();before=copy.deepcopy(plan)
        story=compose_narrative(candidate,plan,method_version='narrative/5')
        events=story['routes'][0]['events'];notice=next(e for e in events if e['kind']=='arrival_approach')
        movements=[e for e in events if e['section_id']==notice['section_id'] and e['action_ids']]
        self.assertTrue(all(notice['index']<e['index'] for e in movements))
        arrival=next(e for e in events if e['kind']=='native_text' and e['evidence']['purpose']=='arrival_guidance')
        self.assertEqual(arrival['stage'],'after_final_checkpoint_confirmation')
        self.assertLess(notice['index'],arrival['index']);self.assertEqual(plan,before)
        adapted=adapt(candidate,plan,story,source)
        instruction=next(i for i in adapted['manifest_fields']['instructions'] if i['source_event_kind']=='arrival_approach')
        self.assertFalse(instruction['confirmable']);self.assertEqual(instruction['source_stage'],'section_movement')
    def test_old_method_does_not_change(self):
        _,candidate,plan=fixture()
        self.assertFalse(any(e['kind']=='arrival_approach' for e in compose_narrative(candidate,plan,method_version='narrative/3')['routes'][0]['events']))
    def test_invalid_hash_and_unapproved_approach_rejected(self):
        for field,value in [('text_hash','bad'),('review_status','draft'),('delivery_stage','after_final_checkpoint_confirmation')]:
            source,candidate,plan=fixture()
            entry=next(e for e in plan['routes'][0]['native_texts']['inventory'] if e['entity_id']=='arrival')
            entry['record']['approach_guidance'][field]=value
            with self.assertRaises(ConfigurationError):compose_narrative(candidate,plan,method_version='narrative/5')
    def test_moved_notice_rejected(self):
        _,candidate,plan=fixture();story=compose_narrative(candidate,plan,method_version='narrative/5')
        event=next(e for e in story['routes'][0]['events'] if e['kind']=='arrival_approach');event['stage']='after_final_checkpoint_confirmation'
        with self.assertRaises(ConfigurationError):validate_narrative(story,plan,candidate)
    def test_gap_length_risk_and_confirmation_are_pinned(self):
        for typ,word in [('street','travessia de via'),('parking_access','estacionamento'),('unknown','circulação de veículos')]:
            _,candidate,plan=fixture({2:{'piso_tatil':False,'vehicle_crossing':True,'vehicle_crossing_type':typ},3:{'piso_tatil':False}})
            events=compose_narrative(candidate,plan,method_version='narrative/5')['routes'][0]['events']
            event=next(e for e in events if e['kind']=='tactile_gap_approach')
            self.assertIn('linha reta',event['text']);self.assertIn(word,event['text']);self.assertIn('20 metros',event['text'])
            resume=next(e for e in events if e['kind']=='checkpoint_reference' and 'tactile_resume' in e['evidence'])
            self.assertIn('pelo botão',resume['text']);self.assertEqual(event['evidence']['length_m'],20)
            boundary=next(e for e in events if e['kind']=='checkpoint_reference' and e['evidence'].get('tactile_boundary',{}).get('to_mode')=='metric_guidance')
            self.assertLess(event['index'],boundary['index'])
    def test_curved_gap_never_says_straight(self):
        points=[[0.,0.],[.0001,0.],[.0002,0.],[.0002,.0001],[.0003,.0001],[.0004,.0001],[.0005,.0001],[.0006,.0001],[.0007,.0001]]
        _,candidate,plan=fixture({2:{'piso_tatil':False},3:{'piso_tatil':False}},points=points)
        event=next(e for e in compose_narrative(candidate,plan,method_version='narrative/5')['routes'][0]['events'] if e['kind']=='tactile_gap_approach')
        self.assertNotIn('linha reta',event['text']);self.assertIn('mudanças de direção',event['text'])
    def test_origin_without_tactile_is_not_a_gap_between_tactile_paths(self):
        _,candidate,plan=fixture({0:{'piso_tatil':False},1:{'piso_tatil':False}})
        self.assertFalse(any(e['kind']=='tactile_gap_approach' for e in compose_narrative(candidate,plan,method_version='narrative/5')['routes'][0]['events']))
    def test_internal_curve_of_one_segment_is_not_straight(self):
        source,candidate,_=fixture({2:{'piso_tatil':False},3:{'piso_tatil':False}})
        segment=source['segments'][2]
        segment['geometry']['coordinates'].insert(1,[.00025,.0001])
        next(e for e in source['editor_records'] if e['id']=='e2')['data']=copy.deepcopy(segment)
        candidate=make_candidate(source,candidate['package']['configuration']['effective']['configuration'])
        plan=prepare_action_plan(candidate,source,native_selection_version=2)
        event=next(e for e in compose_narrative(candidate,plan,method_version='narrative/5')['routes'][0]['events'] if e['kind']=='tactile_gap_approach')
        self.assertNotIn('linha reta',event['text'])
    def test_gap_boundaries_cannot_be_disabled(self):
        _,candidate,_=fixture();doc=copy.deepcopy(candidate['package']['configuration']['effective']['configuration'])
        doc['sections']['boundaries']['isolate_non_tactile_spans']=False
        with self.assertRaises(ConfigurationError):configure(doc)

if __name__=='__main__':unittest.main()
