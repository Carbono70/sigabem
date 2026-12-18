import copy
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.config import configure, ConfigurationError
from novo_empacotador.narrative import compose_narrative, validate_narrative
from novo_empacotador.concise_landmarks import EXAMPLE
from test_landmark_narration import document, branch
from test_actions import source_shape
from test_scripting import make_candidate
from test_arrival_approach import settings as gap_settings

def run(changes=None, reverse=False, enabled=True):
    source=source_shape(changes=changes)
    for point in source['pois']:point['name']='Entrada '+point['id']
    d=document()
    d['guidance']['tactile_gaps']=gap_settings()
    if enabled:d['guidance']['concise_landmarks']=copy.deepcopy(EXAMPLE)
    c=make_candidate(source,d,reverse);p=prepare_action_plan(c,source)
    n=compose_narrative(c,p,method_version='narrative/6')
    validate_narrative(n,p,c)
    return c,p,n,n['routes'][0]['events']

def step(**kw):
    return {'escada':True,'step_count':1,'piso_tatil':False,'length_m':1.4,
            'warning_tactile_paving_a':True,'warning_tactile_paving_b':True,'vehicle_crossing':False,**kw}

class ConciseTests(unittest.TestCase):
    def test_marked_step_no_metric_and_two_separate_checkpoints(self):
        for reverse in (False,True):
            c,p,n,events=run({3:step()},reverse)
            movements=[e for e in events if e['kind']=='landmark_guidance']
            self.assertTrue(any('até o degrau sinalizado com blocos de alerta' in e['text'] for e in movements))
            self.assertTrue(any(e['text']=='Após o degrau, você reencontrará o piso tátil.' for e in movements))
            self.assertFalse(any('metro' in e['text'] for e in movements))
            self.assertTrue(any(e['text']=='Me avise quando chegar ao degrau.' for e in events))
            self.assertTrue(any(e['text']=='Me avise quando reencontrar o piso tátil.' for e in events))
            self.assertFalse(n['operational'])
            self.assertEqual(len(p['routes'][0]['sections']),3)
    def test_unknown_or_absent_signage_is_never_called_marked(self):
        for value in (None,False):
            c,p,n,events=run({3:step(warning_tactile_paving_b=value)})
            text=' '.join(e['text'] or '' for e in events)
            self.assertNotIn('até o degrau sinalizado',text)
            self.assertNotIn('Após o degrau, você reencontrará',text)
            self.assertIn('metro',text)
    def test_long_step_segment_keeps_distance(self):
        _,_,_,events=run({3:step(length_m=5)})
        self.assertTrue(any(e['kind']=='landmark_guidance' and 'metros' in e['text'] for e in events))
    def test_vehicle_warning_and_distance_are_preserved(self):
        _,_,_,events=run({3:step(vehicle_crossing=True)})
        self.assertTrue(any(e['kind']=='warning' and e['evidence']['clip']['event']['condition']=='vehicle' for e in events))
        self.assertTrue(any(e['kind']=='landmark_guidance' and 'metro' in e['text'] for e in events))
    def test_larger_gap_containing_step_is_not_reduced_to_step(self):
        _,_,_,events=run({3:step(),4:{'piso_tatil':False}})
        self.assertFalse(any(e['text']=='Após o degrau, você reencontrará o piso tátil.' for e in events))
        self.assertTrue(any(e['kind']=='landmark_guidance' and 'metro' in e['text'] for e in events))
    def test_old_configuration_keeps_original_words(self):
        _,_,_,events=run({3:step()},enabled=False)
        self.assertTrue(any(e['kind']=='landmark_guidance' and 'metro' in e['text'] for e in events))
        self.assertFalse(any(e['text']=='Após o degrau, você reencontrará o piso tátil.' for e in events))
    def test_brief_gap_uses_real_length_below_one_metre(self):
        _,_,_,events=run({3:{'piso_tatil':False,'length_m':.7}})
        self.assertTrue(any(e['text']=='Prossiga por essa breve interrupção até reencontrar o piso tátil.' for e in events))
        _,_,_,events=run({3:{'piso_tatil':False,'length_m':1.0}})
        self.assertFalse(any(e['text']=='Prossiga por essa breve interrupção até reencontrar o piso tátil.' for e in events))
    def test_bad_configuration_is_rejected(self):
        for key,value in [('brief_gap_under_m',2),('single_step_max_span_m',float('nan')),('last_junction_turn','{invented}')]:
            d=document();d['guidance']['concise_landmarks']=copy.deepcopy(EXAMPLE);d['guidance']['concise_landmarks'][key]=value
            with self.assertRaises(ConfigurationError):configure(d)

if __name__=='__main__':unittest.main()
