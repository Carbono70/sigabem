"""Preserve prose/partitions while locating the true start of merged movement."""
import copy
import unittest
import test_guidance_projection as fixture
import test_guidance_review as review_fixture
from novo_empacotador.adaptation import adapt
from novo_empacotador.guidance_projection import project_guidance
from novo_empacotador.instruction_anchors import movement_start
from novo_empacotador.config import digest


def versions():
    source,candidate,plan,story,current=fixture.adapted(fixture.shape({3:{'piso_tatil':False,'vehicle_crossing':True}}))
    return source,candidate,plan,story,adapt(candidate,plan,story,source,method_version='adaptation/3'),current


class InstructionAnchorTests(unittest.TestCase):
    def test_merged_tactile_resumption_has_exact_start_without_losing_covered_segments(self):
        *_,old,current=versions()
        e=current['guidance_projection']['contract']['entries'][-1]
        self.assertIsNotNone(e['instruction_id'])
        i=next(i for i in current['manifest_fields']['instructions'] if i['id']==e['instruction_id'])
        self.assertEqual(i['segment_id'],'e4');self.assertGreater(len(i['segment_ids']),1)
        self.assertEqual(i['start_anchor']['path_offset'],4)
        self.assertEqual(i['segment_ids'],next(j for j in old['manifest_fields']['instructions'] if j['id']==i['id'])['segment_ids'])
        self.assertFalse(any(i['code']=='guidance_transition_instruction_anchor_unresolved' for i in current['guidance_projection']['issues']))
        self.assertTrue(any(i['code']=='guidance_transition_instruction_anchor_unresolved' for i in old['guidance_projection']['issues']))

    def test_all_prose_event_lineage_and_confirmations_are_identical(self):
        *_,old,current=versions()
        self.assertEqual(old['event_lineage'],current['event_lineage']);self.assertEqual(old['source_events'],current['source_events'])
        for left,right in zip(old['manifest_fields']['instructions'],current['manifest_fields']['instructions']):
            for field in ('id','text','confirmable','section_id','source_event_id','source_action_ids','segment_ids'):self.assertEqual(left[field],right[field])
        self.assertEqual(old['manifest_fields']['sections'],current['manifest_fields']['sections'])
        self.assertTrue(current['export_blocked']);self.assertFalse(current['approval_granted'])

    def test_segment_map_route_and_physical_distance_do_not_change(self):
        source,_,_,_,old,current=versions()
        self.assertEqual(old['manifest_fields']['routes'],current['manifest_fields']['routes'])
        self.assertEqual(digest(source['segments']),digest(current['manifest_fields']['segments']))

    def test_reverse_resumption_anchors_at_native_end(self):
        from test_scripting import make_candidate
        from novo_empacotador.actions import prepare_action_plan
        from novo_empacotador.narrative import compose_narrative
        source=fixture.shape({3:{'piso_tatil':False}});candidate=make_candidate(source,reverse=True);plan=prepare_action_plan(candidate,source)
        current=adapt(candidate,plan,compose_narrative(candidate,plan),source)
        event=current['guidance_projection']['contract']['entries'][-1]
        i=next(i for i in current['manifest_fields']['instructions'] if i['id']==event['instruction_id'])
        self.assertEqual(i['start_anchor']['segment_id'],'e2');self.assertEqual(i['start_anchor']['direction'],'reverse');self.assertEqual(i['start_anchor']['fraction'],1)

    def test_warnings_and_confirmations_do_not_acquire_movement_start(self):
        *_,current=versions()
        warnings=[i for i in current['manifest_fields']['instructions'] if i['source_event_kind']=='warning'];self.assertTrue(warnings)
        for i in current['manifest_fields']['instructions']:
            if i['source_event_kind']=='warning' or i['source_stage']=='await_checkpoint_confirmation':self.assertNotIn('start_anchor',i)

    def test_unresolved_text_is_not_filled_by_structural_anchor(self):
        *_,current=versions()
        entries=[i for i in current['manifest_fields']['instructions'] if i.get('start_anchor') and i['text'] is None]
        self.assertTrue(entries);self.assertIn('event_text_unresolved',[i['code'] for i in current['blockers']])

    def test_tampered_start_direction_offset_or_action_leaves_transition_pending(self):
        source,_,plan,_,_,current=versions()
        eid=current['guidance_projection']['contract']['entries'][-1]['instruction_id']
        for key,value in (('direction','reverse'),('path_offset',0),('fraction',1),('source_action_id','foreign'),('source_event_id','foreign')):
            fields=copy.deepcopy(current['manifest_fields']);i=next(i for i in fields['instructions'] if i['id']==eid);i['start_anchor'][key]=value
            projection=project_guidance(source,fields,plan,method_version='guidance-projection/2')
            self.assertIsNone(projection['contract']['entries'][-1]['instruction_id'])

    def test_ambiguous_matching_instructions_are_not_chosen_by_list_order(self):
        source,_,plan,_,_,current=versions();fields=copy.deepcopy(current['manifest_fields']);event=current['guidance_projection']['contract']['entries'][-1]
        i=copy.deepcopy(next(i for i in fields['instructions'] if i['id']==event['instruction_id']));i['id']='ambiguous';fields['instructions'].append(i);fields['routes'][0]['instruction_ids'].append(i['id'])
        projection=project_guidance(source,fields,plan,method_version='guidance-projection/2')
        self.assertIsNone(projection['contract']['entries'][-1]['instruction_id'])

    def test_transition_inside_existing_instruction_is_not_moved_to_its_start(self):
        _,candidate,plan,story,_,_=versions();route=candidate['package']['pairs'][0]['routes'][0]
        actions={a['id']:a for s in plan['routes'][0]['sections'] for a in s['actions']}
        first=next(a for a in actions.values() if a['kind']=='traverse' and a['start_offset']==0)
        later=next(a for a in actions.values() if a['kind']=='traverse' and a['start_offset']==3)
        event={'id':'composite','stage':'section_movement','kind':'action_expression','offset':0,'action_ids':[first['id'],later['id']]}
        anchor=movement_start(route,event,actions);self.assertEqual(anchor['segment_id'],'e0');self.assertNotEqual(anchor['segment_id'],'e3')
        event['offset']=3;self.assertIsNone(movement_start(route,event,actions))


class InstructionAnchorHistoryTests(unittest.TestCase):
    setUp=review_fixture.GuidanceReviewTests.setUp
    tearDown=review_fixture.GuidanceReviewTests.tearDown
    def test_method_three_review_and_preparation_remain_reproducible(self):
        old=self.w._adaptation_record(self.adaptation['narrative_key'],'adaptation/3');self.w._write('adaptations',old['key'],old)
        event=old['adaptation']['guidance_projection']['contract']['entries'][0]
        review=self.w.save_guidance_review(old['key'],0,[{'event_id':event['id'],'native_id':'native-physical'}],'Revisor fictício','Conferência histórica')
        prepared=self.w.prepare_package(old['key'],'synthetic-anchor-history','1','guidance',guidance_review_key=review['key'])
        current=self.w.prepare_adaptation(self.adaptation['narrative_key'])
        self.assertNotEqual(current['key'],old['key']);self.assertEqual(current['adaptation']['method_version'],'adaptation/4')
        self.assertEqual(self.w.adaptation(old['key']),old);self.assertEqual(self.w.guidance_review(review['key']),review);self.assertEqual(self.w.package_preparation(prepared['key']),prepared)
        self.assertEqual(self.w.guidance_review_context(current['key'])['revision'],0)
