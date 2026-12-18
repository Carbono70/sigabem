"""Policies concern unknown attributes only, scoped to the used native map."""
import copy,unittest
from test_actions import source_shape
from test_scripting import editorial_config,make_candidate
import test_guidance_review as workspace_fixture
from novo_empacotador.missing_information import audit
from novo_empacotador.config import ConfigurationError


def result(policies,changes=None):
    source=source_shape(changes=changes);doc=editorial_config();doc['guidance']={'missing_information':policies}
    candidate=make_candidate(source,doc);return source,candidate,audit(source,candidate)


class MissingInformationTests(unittest.TestCase):
    def test_no_implicit_policies_are_invented_for_legacy_configuration(self):
        *_,r=result({});self.assertFalse(r['configured']);self.assertEqual(r['findings'],[]);self.assertIn('tactile_paving',r['parameters_without_policy'])

    def test_all_three_declared_policy_levels_are_preserved(self):
        for level in ('report_only','require_review','require_resolution'):
            *_,r=result({'floor_material':level},{0:{'piso':None}})
            rows=[f for f in r['findings'] if f.get('segment_id')=='e0'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['policy'],level)

    def test_known_false_attributes_are_filled_not_missing_or_unusable(self):
        *_,r=result({'tactile_paving':'require_resolution','stairs':'require_resolution','ramp':'require_resolution','accessibility':'require_review'},{0:{'piso_tatil':False,'escada':False,'rampa':False,'acessivel':False}})
        self.assertFalse(any(f.get('segment_id')=='e0' for f in r['findings']))

    def test_material_floor_condition_and_tactile_condition_remain_separate(self):
        *_,r=result({'floor_material':'require_review','floor_condition':'require_review','tactile_condition':'report_only'},{0:{'piso_tatil':True,'piso':'Concreto','estado':'Não avaliado','tactile_condition':None}})
        fields={f['parameter'] for f in r['findings'] if f.get('segment_id')=='e0'};self.assertEqual(fields,{'floor_condition','tactile_condition'})
        *_,r=result({'floor_condition':'require_review'},{0:{'estado':'Bom','floor_condition':None}})
        self.assertEqual(next(f['field'] for f in r['findings'] if f.get('segment_id')=='e0'),'floor_condition')

    def test_ramp_direction_uses_specific_policy_without_duplicate_generic_slope(self):
        *_,r=result({'slope_direction':'report_only','ramp_slope_direction':'require_resolution'},{0:{'rampa':True,'slope_direction':None,'slope_grade':5}})
        rows=[f for f in r['findings'] if f.get('segment_id')=='e0'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['parameter'],'ramp_slope_direction');self.assertEqual(rows[0]['policy'],'require_resolution')

    def test_flat_non_ramp_does_not_require_slope_direction(self):
        *_,r=result({'slope_direction':'require_review','ramp_slope_direction':'require_resolution'},{i:{'rampa':False,'slope_grade':0,'slope_direction':None} for i in range(8)})
        self.assertEqual(r['findings'],[])

    def test_categorical_inclination_requires_direction_outside_ramps(self):
        *_,r=result({'slope_direction':'require_review'},{0:{'rampa':False,'slope_grade':'moderate','slope_direction':None}})
        self.assertTrue(any(f['segment_id']=='e0' for f in r['findings']))

    def test_vehicle_unknown_applies_only_without_tactile_and_never_writes_map(self):
        source,_,r=result({'vehicle_crossing':'require_resolution'},{0:{'piso_tatil':True,'vehicle_crossing':None},1:{'piso_tatil':False,'vehicle_crossing':None}})
        self.assertEqual([f['segment_id'] for f in r['findings']],['e1']);self.assertIsNone(source['segments'][0]['vehicle_crossing']);self.assertFalse(r['map_modified'])

    def test_warning_endpoints_are_independent_without_generic_fallback(self):
        *_,r=result({'warning_tactile_paving':'require_review'},{0:{'rampa':True,'warning_tactile_paving':True,'warning_tactile_paving_a':True,'warning_tactile_paving_b':None}})
        fields=[f['field'] for f in r['findings'] if f.get('segment_id')=='e0'];self.assertEqual(fields,['warning_tactile_paving_b'])

    def test_empty_obstacle_inventory_is_not_proof_of_absence(self):
        *_,r=result({'obstacles':'require_review'},{0:{'obstacles':[]},1:{'obstacles':[{'id':'obstaculo-sintetico','warning_tactile_paving':True}]}})
        ids={f['segment_id'] for f in r['findings']};self.assertIn('e0',ids);self.assertNotIn('e1',ids)

    def test_invalid_or_unknown_policy_is_exposed_as_resolution_required(self):
        *_,r=result({'tactile_paving':'ignore','unknown_field':'report_only'})
        self.assertTrue(all(f['policy']=='require_resolution' for f in r['findings']));self.assertEqual(len(r['findings']),2)

    def test_default_policy_and_deduplication_across_routes(self):
        source,candidate,r=result({'default_action':'report_only'});candidate=copy.deepcopy(candidate);candidate['package']['pairs'][0]['routes'].append(copy.deepcopy(candidate['package']['pairs'][0]['routes'][0]));again=audit(source,candidate)
        self.assertEqual(len(again['findings']),len(r['findings']));self.assertEqual(again['used_segment_count'],r['used_segment_count'])

    def test_preparation_retains_findings_and_blocks_only_review_or_resolution(self):
        from novo_empacotador.actions import prepare_action_plan
        from novo_empacotador.narrative import compose_narrative
        from novo_empacotador.adaptation import adapt
        from novo_empacotador.package_preparation import compose
        from novo_empacotador.config import digest
        for policy in ('report_only','require_review','require_resolution'):
            source,candidate,_=result({'floor_material':policy},{0:{'piso':None}});plan=prepare_action_plan(candidate,source);body=adapt(candidate,plan,compose_narrative(candidate,plan),source)
            record={'key':digest(body),'sha256':digest(body),'candidate_key':digest(candidate),'adaptation':body}
            prepared=compose(record,candidate,source,{'package_id':'synthetic-missing','package_version':'1','purpose':'guidance'},'2026-11-21T12:00:00+00:00')
            self.assertTrue(prepared['missing_information_report']['findings'])
            blockers=[b for b in prepared['blockers'] if b['code']=='map_information_requires_action']
            self.assertEqual(bool(blockers),policy!='report_only')


class MissingInformationWorkspaceTests(unittest.TestCase):
    setUp=workspace_fixture.GuidanceReviewTests.setUp
    tearDown=workspace_fixture.GuidanceReviewTests.tearDown
    def test_web_revision_preserves_comments_and_allows_only_declared_policy_values(self):
        config_key=self.w.candidate(self.adaptation['candidate_key'])['package']['configuration']['id']
        base=next(r for r in self.w.catalogue()['configurations'] if r['id']==config_key)
        updated=self.w.revise_configuration(base['key'],{'guidance.missing_information.tactile_paving':'require_resolution'},'Política sintética')
        self.assertIn('report_only',updated['toml']);self.assertIn('require_resolution',updated['toml'])
        with self.assertRaises(ConfigurationError):self.w.revise_configuration(updated['key'],{'guidance.missing_information.tactile_paving':'ignore'},'Inválido')
