"""Policy propagation without rewriting historic reports or their dossiers."""
import unittest
import test_cuts as fixture
from test_actions import source_shape
from test_scripting import editorial_config, make_candidate
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.inspection import build_report
from novo_empacotador.config import ConfigurationError
from novo_empacotador.dossier import validate


class InspectionPolicyVersionTests(unittest.TestCase):
    setUp=fixture.CutTests.setUp
    tearDown=fixture.CutTests.tearDown

    def row(self, policy, method='inspection/2', ramp=True):
        source=source_shape(changes={0:{'rampa':ramp}})
        config=editorial_config();config['guidance']={'missing_information':{'ramp_slope_direction':policy}}
        candidate=make_candidate(source,config);plan=prepare_action_plan(candidate,source)
        report=build_report(candidate,plan,compose_narrative(candidate,plan),method_version=method)
        return [row for row in report['findings'] if row['code']=='ramp_slope_direction_missing']

    def test_require_resolution_is_not_downgraded_to_review(self):
        rows=self.row('require_resolution')
        self.assertTrue(rows);self.assertTrue(all(row['level']=='require_resolution' and row['level_basis']=='declared_policy' for row in rows))

    def test_report_only_and_review_keep_their_configured_levels(self):
        for policy in ('report_only','require_review'):
            self.assertTrue(all(row['level']==policy for row in self.row(policy)))

    def test_non_ramp_does_not_require_slope(self):
        self.assertEqual(self.row('require_resolution',ramp=False),[])

    def test_unknown_policy_remains_pending_for_review(self):
        self.assertTrue(all(row['level']=='require_review' and row['level_basis']=='review_default' for row in self.row('not_configured')))

    def test_legacy_method_replays_its_original_level_and_title(self):
        rows=self.row('require_resolution','inspection/1')
        self.assertTrue(rows);self.assertEqual(rows[0]['level'],'require_review')
        self.assertEqual(rows[0]['title'],'Conferir ocorrência: ramp_slope_direction_missing')

    def test_legacy_report_dossier_and_new_report_coexist(self):
        plan=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(plan['key'])
        old=self.w._inspection_record(story['key'],'inspection/1');self.w._write('inspections',old['key'],old)
        self.assertEqual(self.w.inspection(old['key']),old)
        dossier=self.w.prepare_dossier(old['key'])
        self.assertTrue(validate(self.w.dossier_archive(dossier['key'])))
        new=self.w.prepare_inspection(story['key'])
        self.assertEqual(new['report']['method_version'],'inspection/2');self.assertNotEqual(old['key'],new['key'])
        self.assertEqual(self.w.inspection(old['key']),old)
        self.assertTrue(validate(self.w.dossier_archive(dossier['key'])))

    def test_unsupported_method_is_rejected(self):
        with self.assertRaises(ConfigurationError):self.row('require_resolution','inspection/999')
