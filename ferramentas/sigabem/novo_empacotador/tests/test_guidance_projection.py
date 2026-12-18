"""Synthetic native provenance, oriented drafts and unchanged old methods."""
import copy
import hashlib
import json
import unittest
import test_adaptation as adaptation_fixture
from test_actions import source_shape
from novo_empacotador.adaptation import adapt
from novo_empacotador.config import digest
adapted=adaptation_fixture.adapted


def shape(changes=None):
    source=source_shape(changes=changes)
    for s in source['segments']:
        s['tatil_interrupcoes']=False
        row=next(r for r in source['editor_records'] if r['id']==s['id']);row['data']=copy.deepcopy(s)
    return source


class GuidanceProjectionTests(unittest.TestCase):
    def test_exact_segment_projection_hash_and_native_revision(self):
        source,*_,result=adapted(shape());p=result['guidance_projection']
        self.assertEqual(p['status'],'ready');self.assertEqual(p['contract']['entries'],[])
        for s in source['segments']:
            proof=p['segment_provenance'][s['id']]
            self.assertEqual(json.loads(proof['canonical_json']),s)
            self.assertEqual(hashlib.sha256(proof['canonical_json'].encode()).hexdigest(),proof['sha256'])
            self.assertEqual(p['segment_revisions'][s['id']],1)
        self.assertTrue(result['export_blocked']);self.assertFalse(p['operational'])

    def test_gap_generates_leave_and_resume_without_inventing_physical_evidence(self):
        *_,result=adapted(shape({3:{'piso_tatil':False}}));p=result['guidance_projection']
        self.assertEqual([(e['event_type'],e['anchor']['segment_id']) for e in p['contract']['entries']],[('leave_tactile','e3'),('resume_tactile','e4')])
        for e in p['contract']['entries']:
            self.assertEqual(e['anchor']['fraction'],0);self.assertEqual(e['anchor']['direction'],'forward')
            self.assertEqual(e['review_status'],'draft');self.assertEqual(e['evidence_refs'],[])
            self.assertIsNone(e['distance']);self.assertIsNone(e['landmark']);self.assertIsNone(e['reviewed_by'])
            self.assertFalse(e['physical_passage_confirmed'])
        self.assertEqual(p['status'],'blocked')
        self.assertEqual(result['manifest_fields']['guidance_transitions'],p['contract'])

    def test_reverse_anchor_starts_at_native_end_and_event_types_reverse(self):
        from test_scripting import make_candidate
        from novo_empacotador.actions import prepare_action_plan
        from novo_empacotador.narrative import compose_narrative
        source=shape({3:{'piso_tatil':False}});candidate=make_candidate(source,reverse=True)
        plan=prepare_action_plan(candidate,source);result=adapt(candidate,plan,compose_narrative(candidate,plan),source)
        events=result['guidance_projection']['contract']['entries']
        self.assertEqual([(e['event_type'],e['anchor']['segment_id']) for e in events],[('leave_tactile','e3'),('resume_tactile','e2')])
        self.assertTrue(all(e['anchor']['fraction']==1 and e['anchor']['direction']=='reverse' for e in events))

    def test_vehicle_zone_has_distinct_pre_entry_event_and_never_assumes_absence(self):
        *_,r=adapted(shape({3:{'piso_tatil':False,'vehicle_crossing':True},4:{'vehicle_crossing':None,'vehicle_shared_circulation':None}}));events=r['guidance_projection']['contract']['entries']
        self.assertEqual([e['event_type'] for e in events],['leave_tactile','before_vehicle_zone','resume_tactile'])
        self.assertEqual(events[1]['vehicle_risk'],'present');self.assertEqual(events[-1]['vehicle_risk'],'unknown')
        self.assertEqual(len({e['id'] for e in events}),3)

    def test_missing_revision_is_not_replaced_by_map_revision(self):
        source=shape();next(r for r in source['editor_records'] if r['id']=='e3').pop('rev')
        *_,result=adapted(source);p=result['guidance_projection']
        self.assertNotIn('e3',p['segment_revisions']);self.assertNotIn('e3',p['segment_provenance'])
        self.assertIn('segment_native_revision_missing',[i['code'] for i in p['issues']])

    def test_altered_projection_does_not_certify_native_segment(self):
        source=shape();source['segments'][0]['piso']='alterado fora do registro'
        *_,result=adapted(source);p=result['guidance_projection']
        self.assertNotIn('e0',p['segment_provenance']);self.assertIn('segment_native_record_mismatch',[i['code'] for i in p['issues']])

    def test_initial_metric_route_does_not_invent_departure_from_tactile(self):
        *_,result=adapted(shape({i:{'piso_tatil':False} for i in range(8)}));p=result['guidance_projection']
        self.assertEqual(p['contract']['entries'],[])
        self.assertIn('initial_metric_orientation_requires_review',[i['code'] for i in p['issues']])

    def test_unknown_does_not_bridge_two_unrelated_known_states(self):
        *_,result=adapted(shape({3:{'piso_tatil':None},4:{'piso_tatil':False}}));p=result['guidance_projection']
        self.assertFalse(any(e['event_type']=='leave_tactile' for e in p['contract']['entries']))
        self.assertIn('guidance_tactile_state_unknown',[i['code'] for i in p['issues']])

    def test_old_methods_remain_without_new_fields(self):
        source,candidate,plan,story,new=adapted(shape({3:{'piso_tatil':False}}))
        for version in ('adaptation/1','adaptation/2'):
            old=adapt(candidate,plan,story,source,method_version=version)
            self.assertNotIn('guidance_projection',old)
            self.assertNotIn('segment_provenance',old['manifest_fields'])
        self.assertEqual(new['method_version'],'adaptation/4')

    def test_native_transition_is_preserved_without_converting_logic_approval_to_physical(self):
        source=shape({3:{'piso_tatil':False}})
        row={'id':'native-connection','kind':'source','rev':2,'data':{'type':'orientation_transition','anchors':{'to':{'segment_id':'e3'}},'review_status':'approved','approval_scope':'topology_and_route_logic'}}
        source['editor_records'].append(row)
        *_,result=adapted(source);p=result['guidance_projection']
        self.assertEqual(p['native_transition_sources'],[row])
        entry=p['contract']['entries'][0];self.assertEqual(entry['native_transition_candidate_ids'],['native-connection'])
        self.assertEqual(entry['review_status'],'draft');self.assertFalse(entry['physical_passage_confirmed'])

    def test_metric_anchor_is_a_movement_at_the_oriented_start_not_a_warning(self):
        *_,result=adapted(shape({3:{'piso_tatil':False,'vehicle_crossing':True}}))
        e=result['guidance_projection']['contract']['entries'][0]
        self.assertIsNotNone(e['instruction_id'])
        i=next(i for i in result['manifest_fields']['instructions'] if i['id']==e['instruction_id'])
        self.assertIn(i['source_event_kind'],('metric_movement','unresolved_action'));self.assertEqual(i['segment_id'],'e3')


class GuidanceHistoryTests(unittest.TestCase):
    setUp=adaptation_fixture.AdaptationTests.setUp
    tearDown=adaptation_fixture.AdaptationTests.tearDown
    def test_saved_method_two_is_reconstructed_after_new_adaptation(self):
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key'])
        old=self.w._adaptation_record(story['key'],'adaptation/2');self.w._write('adaptations',old['key'],old)
        current=self.w.prepare_adaptation(story['key'])
        self.assertNotEqual(old['key'],current['key']);self.assertEqual(self.w.adaptation(old['key']),old)
        self.assertEqual(self.w.adaptation(current['key']),current)
