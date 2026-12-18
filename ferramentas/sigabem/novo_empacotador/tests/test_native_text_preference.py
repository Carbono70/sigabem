"""Versioned preference preserves drafts, explicit choices and old artifacts."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from test_scripting import native_source,add_text,editorial_config,make_candidate
import test_cuts as cut_fixture
from novo_empacotador.scripting import select_native_texts
from novo_empacotador.config import ConfigurationError

REQUEST={'origin_id':'o','destination_id':'d','origin_locality_id':'loc-o','destination_locality_id':'loc-d'}
APPROVED=dict(review_status='approved',fact_check_status='confirmed',reviewed_by='Synthetic reviewer',reviewed_at='2026-11-23T00:00:00Z')

class NativePreferenceTests(unittest.TestCase):
 def select(self,source,version=2,policy='prefer_profile_specific'):
  settings=editorial_config()['navigation_texts'];settings['variant_policy']=policy
  return select_native_texts(source,REQUEST,settings,selection_version=version)
 def slot(self,result):return next(s for s in result['slots'] if s['scope']=='locality' and s['purpose']=='arrival_guidance')
 def source(self):
  source=native_source();add_text(source,'old-draft');add_text(source,'approved-version',**APPROVED);return source
 def test_sole_approved_confirmed_precedes_old_draft_and_preserves_both(self):
  source=self.source();before=copy.deepcopy(source);result=self.select(source);slot=self.slot(result)
  self.assertEqual(slot['selected_text_id'],'approved-version');self.assertEqual(slot['selection_basis'],'sole_approved_confirmed')
  self.assertEqual(set(slot['candidate_text_ids']),{'old-draft','approved-version'});self.assertEqual(source,before)
 def test_legacy_selection_remains_exactly_ambiguous(self):
  slot=self.slot(self.select(self.source(),version=1));self.assertEqual(slot['status'],'requires_explicit_resolution');self.assertNotIn('selection_basis',slot)
 def test_two_approved_versions_still_require_resolution(self):
  source=self.source();add_text(source,'another-approved',**APPROVED)
  slot=self.slot(self.select(source));self.assertIsNone(slot['selected_text_id']);self.assertEqual(slot['status'],'requires_explicit_resolution')
 def test_explicit_resolution_policy_is_not_overridden(self):
  self.assertEqual(self.slot(self.select(self.source(),policy='explicit_resolution'))['status'],'requires_explicit_resolution')
 def test_unverified_or_incomplete_approval_does_not_win(self):
  for change in ({'fact_check_status':'unverified'},{'reviewed_by':''},{'reviewed_at':'2026-11-23'},{'reviewed_at':'invalid'}):
   source=native_source();add_text(source,'old');add_text(source,'claimed-approved',**(APPROVED|change))
   self.assertNotEqual(self.slot(self.select(source))['selected_text_id'],'claimed-approved')
 def test_profile_preference_remains_before_approval_preference(self):
  source=native_source();add_text(source,'specific-draft');add_text(source,'general-approved',profile='general',**APPROVED)
  self.assertEqual(self.slot(self.select(source))['selected_text_id'],'specific-draft')
 def test_conflicting_approved_facts_are_never_preferred(self):
  source=native_source();add_text(source,'draft');add_text(source,'conflicting',**(APPROVED|{'fact_check_status':'conflicting'}))
  self.assertEqual(self.slot(self.select(source))['selected_text_id'],'draft')
 def test_invalid_selection_versions_fail(self):
  for version in (0,3,True,'2'):
   with self.assertRaises(ConfigurationError):self.select(self.source(),version=version)

class SelectionHistoryTests(unittest.TestCase):
 setUp=cut_fixture.CutTests.setUp
 tearDown=cut_fixture.CutTests.tearDown
 def test_new_plan_does_not_overwrite_or_invalidate_legacy_plan(self):
  old=self.w.prepare_actions(self.key,native_selection_version=1)
  story=self.w.prepare_narrative(old['key']);adaptation=self.w.prepare_adaptation(story['key'])
  preparation=self.w.prepare_package(adaptation['key'],'synthetic-selection-history','1','interface_test')
  path=self.w._path('action_plans',old['key']);before=path.read_bytes()
  new=self.w.prepare_actions(self.key,native_selection_version=2)
  self.assertNotEqual(old['key'],new['key']);self.assertEqual(path.read_bytes(),before)
  self.assertEqual(self.w.action_plan(old['key']),old);self.assertEqual(new['action_plan']['native_selection_version'],2)
  self.assertEqual(self.w.package_preparation(preparation['key']),preparation)

if __name__=='__main__':unittest.main()
