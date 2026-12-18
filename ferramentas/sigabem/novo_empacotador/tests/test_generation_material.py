"""Bounded source loading retains exact recomposition and fresh integrity checks."""
import copy
import json
from collections import Counter
from unittest.mock import patch
import unittest
import test_cuts as fixture
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.adaptation import adapt
from novo_empacotador.scripting import text_hash


class GenerationMaterialTests(unittest.TestCase):
    setUp=fixture.CutTests.setUp
    tearDown=fixture.CutTests.tearDown

    def sources(self):
        base=self.w.prepare_actions(self.key)
        story=self.w.prepare_narrative(base['key'])
        return base,story

    def counts(self,operation):
        with patch.object(self.w,'read',wraps=self.w.read) as reader:
            result=operation()
        return result,Counter(call.args[0] for call in reader.call_args_list)

    def test_prepare_and_read_narrative_load_each_large_source_once(self):
        base,story=self.sources()
        for operation in (lambda:self.w.prepare_narrative(base['key']),lambda:self.w.narrative(story['key'])):
            result,reads=self.counts(operation)
            self.assertEqual(result,story)
            self.assertEqual(reads['candidates'],1)
            self.assertEqual(reads['action_plans'],1)

    def test_adaptation_keeps_identical_body_and_single_source_reads(self):
        base,story=self.sources()
        expected=adapt(self.candidate,base['action_plan'],story['narrative'],self.source,method_version='adaptation/4')
        record,reads=self.counts(lambda:self.w.prepare_adaptation(story['key']))
        self.assertEqual(record['adaptation'],expected)
        self.assertEqual(record['key'],digest({'narrative_key':story['key'],'adaptation':expected}))
        self.assertEqual(reads['candidates'],1)
        self.assertEqual(reads['action_plans'],1)
        self.assertEqual(reads['narratives'],1)
        saved,reads=self.counts(lambda:self.w.adaptation(record['key']))
        self.assertEqual(saved,record)
        self.assertEqual(reads['candidates'],1)

    def test_inspection_keeps_single_source_reads(self):
        _,story=self.sources()
        _,reads=self.counts(lambda:self.w.prepare_inspection(story['key']))
        self.assertEqual(reads['candidates'],1)
        self.assertEqual(reads['action_plans'],1)
        self.assertEqual(reads['narratives'],1)

    def test_reviewed_narrative_preserves_manual_text_without_extra_reads(self):
        base,_=self.sources()
        section=base['action_plan']['routes'][0]['sections'][0]
        change={'kind':'action_text','route_id':self.route,'section_id':section['section_id'],
                'action_id':section['actions'][0]['id'],'text':'Texto sintético revisado.','presentation':'at_action'}
        review=self.w.revise_actions(base['key'],0,[change],'Synthetic reviewer','Synthetic reason')
        story,reads=self.counts(lambda:self.w.prepare_narrative(base['key'],review['key']))
        self.assertIn(change['text'],json.dumps(story,ensure_ascii=False))
        self.assertEqual(reads['candidates'],1)
        self.assertEqual(reads['action_plans'],1)
        self.assertEqual(reads['action_reviews'],1)
        self.assertEqual(self.w.narrative(story['key']),story)

    def test_rehashed_narrative_forgery_still_fails_exact_recomposition(self):
        base,story=self.sources();forged=copy.deepcopy(story)
        event=next(e for e in forged['narrative']['routes'][0]['events'] if e['text'])
        event['text']='Texto sintético adulterado.';event['text_sha256']=text_hash(event['text'])
        key=digest({'narrative':forged['narrative'],'base_plan_key':base['key'],'review_key':None})
        forged.update(key=key,id=key,sha256=digest(forged['narrative']))
        self.w._path('narratives',key).write_text(json.dumps(forged),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.prepare_adaptation(key)
        with self.assertRaises(ConfigurationError):self.w.narrative(key)

    def test_sources_are_checked_again_on_next_request(self):
        _,story=self.sources();self.w.narrative(story['key'])
        path=self.w._path('candidates',self.key)
        raw=json.loads(path.read_text(encoding='utf-8'))
        raw['candidate']['report']['tampered_after_first_request']=True
        path.write_text(json.dumps(raw),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.narrative(story['key'])
        with self.assertRaises(ConfigurationError):self.w.prepare_adaptation(story['key'])


if __name__=='__main__':unittest.main()
