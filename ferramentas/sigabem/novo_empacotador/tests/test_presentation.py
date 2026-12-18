"""Presentation uses physical distance and the reviewed partition, never route costs."""
import copy
import json
import sys
import time
import tomllib
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError, configure, digest
from novo_empacotador.presentation import distance_text
from novo_empacotador.narrative import compose_narrative, validate_narrative
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.adaptation import adapt
from novo_empacotador.scripting import text_hash
from test_actions import source_shape, fixture_toml
from test_scripting import editorial_config, make_candidate, add_text
import test_cuts


def example(count=True, rounding=10, source=None):
    source=source or source_shape()
    doc=editorial_config()
    doc['presentation']={'include_section_count':count,'distance_rounding_m':rounding}
    doc['preparation']={'allow_metric_guidance':True}
    doc['editorial']['templates']['metric_distance']=['Siga por {distance}.']
    candidate=make_candidate(source,doc)
    return source,candidate,prepare_action_plan(candidate,source)


class PresentationTests(unittest.TestCase):
    def test_rounding_examples_and_positive_midpoint(self):
        for length,interval,expected in ((125,10,'130 metros'),(124.9,10,'120 metros'),(12.5,5,'15 metros'),(1.5,1,'2 metros'),(2.75,.5,'3 metros')):
            with self.subTest(length=length,interval=interval):
                self.assertEqual(distance_text(length,interval),'Distância estimada: aproximadamente '+expected+'.')

    def test_small_distance_never_becomes_zero_and_zero_interval_preserves_decimals(self):
        self.assertEqual(distance_text(.1,10),'Distância estimada: menos de 10 metros.')
        self.assertEqual(distance_text(.1,1),'Distância estimada: menos de 1 metro.')
        self.assertEqual(distance_text(12.345,0),'Distância estimada: aproximadamente 12,345 metros.')
        self.assertEqual(distance_text(1,0),'Distância estimada: aproximadamente 1 metro.')

    def test_extreme_finite_values_do_not_overflow(self):
        self.assertIn('metros.',distance_text(1e308,1e-308))
        self.assertTrue(distance_text(1e-308,1e308).startswith('Distância estimada: menos de '))

    def test_invalid_settings_rejected_before_candidate_generation(self):
        values=[None,[],{}, {'include_section_count':'true','distance_rounding_m':10},
                {'include_section_count':True,'distance_rounding_m':True},
                *({'include_section_count':True,'distance_rounding_m':v} for v in (-1,float('inf'),float('nan'),'10')),
                {'include_section_count':True,'distance_rounding_m':10,'unknown':True}]
        for value in values:
            doc=editorial_config();doc['presentation']=value
            with self.subTest(value=value),self.assertRaises(ConfigurationError):configure(doc)

    def test_summary_uses_real_distance_and_preserves_candidate_and_plan(self):
        _,candidate,plan=example();before=copy.deepcopy((candidate,plan));story=compose_narrative(candidate,plan)
        summary=story['routes'][0]['events'][0]
        original=candidate['package']['pairs'][0]['routes'][0]
        self.assertEqual(summary['kind'],'route_presentation')
        self.assertEqual(summary['evidence']['real_length_m'],original['distance_m'])
        self.assertEqual(summary['evidence']['effective_section_count'],len(plan['routes'][0]['sections']))
        self.assertIn('2 trechos',summary['text']);self.assertEqual((candidate,plan),before)
        self.assertTrue(validate_narrative(story,plan,candidate))
        self.assertEqual(story,compose_narrative(candidate,plan))

    def test_omit_count_and_round_only_total_not_metric_movements(self):
        source=source_shape(changes={i:{'piso_tatil':False} for i in (2,3,4)})
        _,candidate,plan=example(False,100,source)
        events=compose_narrative(candidate,plan)['routes'][0]['events']
        self.assertNotIn('trecho',events[0]['text']);self.assertIn('menos de 100 metros',events[0]['text'])
        metric=next(e for e in events if e['kind']=='metric_movement')
        self.assertIn('30 metros',metric['text'])

    def test_historical_method_and_missing_section_keep_old_event_sequence(self):
        _,candidate,plan=example()
        old=compose_narrative(candidate,plan,method_version='narrative/1')
        self.assertFalse(any(e['kind']=='route_presentation' for e in old['routes'][0]['events']))
        self.assertTrue(validate_narrative(old,plan,candidate))
        source=source_shape();c=make_candidate(source,editorial_config());p=prepare_action_plan(c,source)
        new=compose_narrative(c,p);old=compose_narrative(c,p,method_version='narrative/1')
        self.assertEqual(new['routes'],old['routes'])
        with self.assertRaises(ConfigurationError):compose_narrative(c,p,method_version='future')

    def test_changed_summary_is_rejected_even_with_recomputed_text_hash(self):
        _,candidate,plan=example();story=compose_narrative(candidate,plan)
        for change in ('text','count','missing','duplicate','order','version'):
            altered=copy.deepcopy(story);events=altered['routes'][0]['events']
            if change=='text':events[0]['text']='Distância estimada: aproximadamente 999 metros.';events[0]['text_sha256']=text_hash(events[0]['text'])
            elif change=='count':events[0]['evidence']['effective_section_count']=999
            elif change=='missing':events.pop(0)
            elif change=='duplicate':events.append(copy.deepcopy(events[0]))
            elif change=='order':events.append(events.pop(0))
            else:altered['method_version']='future'
            with self.subTest(change=change),self.assertRaises(ConfigurationError):validate_narrative(altered,plan,candidate)

    def test_adaptation_preserves_summary_and_native_prose_as_separate_sources(self):
        source=source_shape();native=add_text(source,'departure',target='loc-o',purpose='exit_guidance')
        source,candidate,plan=example(source=source);story=compose_narrative(candidate,plan)
        result=adapt(candidate,plan,story,source)
        summary=story['routes'][0]['events'][0]
        self.assertEqual(sum(row['source_event_id']==summary['id'] for row in result['event_lineage']),1)
        text=next(t for t in result['manifest_fields']['navigation_texts']['entries'] if t['purpose']=='departure_preparation')
        self.assertIn(summary['id'],text['source_event_ids'])
        self.assertTrue(any(e['kind']=='native_text' and e['text']==native['text'] for e in result['source_events'][0]['events']))
        # A missing initial orientation must still prevent a complete phase;
        # the new summary cannot hide an unresolved navigation instruction.
        self.assertIsNone(text['text']);self.assertGreater(len(text['source_event_ids']),1)
        old=compose_narrative(candidate,plan,method_version='narrative/1')
        self.assertTrue(adapt(candidate,plan,old,source)['coverage']['complete'])


class PresentationWorkspaceTests(unittest.TestCase):
    setUp=test_cuts.CutTests.setUp
    tearDown=test_cuts.CutTests.tearDown

    def prepare(self):
        cfg=self.w.revise_configuration(self.cfg['key'],{'presentation.include_section_count':True,'presentation.distance_rounding_m':10},'Configurar resumo sintético')
        job=self.w.start(self.map['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
        for _ in range(700):
            done=self.w.job(job['key'])
            if done['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(done['status'],'completed',done)
        return cfg,done['candidate_key']

    def test_configuration_comments_values_and_history_are_preserved(self):
        cfg,key=self.prepare()
        self.assertEqual(tomllib.loads(cfg['toml'])['presentation'],{'include_section_count':True,'distance_rounding_m':10})
        self.assertIn('Empate positivo arredonda para cima',cfg['toml'])
        self.assertIn('false omite a quantidade',cfg['toml'])
        self.assertNotIn('presentation',self.w.configuration(self.cfg['key'])[0]['document'])
        with self.assertRaises(ConfigurationError):self.w.revise_configuration(cfg['key'],{'presentation.distance_rounding_m':-1},'Inválida')
        self.assertEqual(len(self.w.catalogue()['configurations']),2)

    def test_manual_cuts_change_summary_only_in_new_narrative(self):
        cfg,key=self.prepare();base=self.w.prepare_actions(key);old=self.w.prepare_narrative(base['key'])
        route=base['action_plan']['routes'][0]
        cut=self.w.revise_cuts(key,0,route['route_id'],2,'insert','Autor sintético','Separar trecho')
        new=self.w.prepare_narrative(cut['action_plan_key'])
        self.assertIn('2 trechos',old['narrative']['routes'][0]['events'][0]['text'])
        self.assertIn('3 trechos',new['narrative']['routes'][0]['events'][0]['text'])
        self.assertEqual(self.w.narrative(old['key']),old)
        self.assertEqual(self.w.narrative(new['key']),new)

    def test_historical_narrative_record_still_reconstructs_and_exports(self):
        cfg,key=self.prepare();base=self.w.prepare_actions(key);candidate=self.w.candidate(key)
        story=compose_narrative(candidate,base['action_plan'],method_version='narrative/1')
        ident=digest({'narrative':story,'base_plan_key':base['key'],'review_key':None})
        record={'key':ident,'id':ident,'revision':1,'candidate_key':key,'base_plan_key':base['key'],'review_key':None,'name':'Histórico sintético','sha256':digest(story),'narrative':story}
        self.w._write('narratives',ident,record)
        self.assertEqual(self.w.narrative(ident),record)
        self.assertEqual(self.w.prepare_adaptation(ident)['adaptation']['narrative_sha256'],digest(story))


if __name__=='__main__':unittest.main()
