import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.adaptation import adapt
from novo_empacotador.departure_projection import project,FEATURE,MIN_APP_VERSION
from novo_empacotador.package_preparation import compose
from novo_empacotador.distribution import project as compact
from test_departure_handoff import material

class DepartureProjectionTests(unittest.TestCase):
 def setUp(self):
  self.source,self.candidate,self.plan,self.binding=material()
  story=compose_narrative(self.candidate,self.plan,method_version='narrative/4',departure_handoffs=[self.binding])
  body=adapt(self.candidate,self.plan,story,self.source,method_version='adaptation/5')
  self.record={'key':'a'*64,'candidate_key':'synthetic','sha256':digest(body),'adaptation':body}
 def refresh(self):self.record['sha256']=digest(self.record['adaptation'])
 def test_exact_prefix_source_text_and_first_instruction_are_preserved(self):
  before=copy.deepcopy(self.record);value=project(self.record);e=value['entries'][0];r=self.record['adaptation']['manifest_fields']['routes'][0]
  self.assertEqual(value['contract_version'],FEATURE);self.assertEqual(e['covered_oriented_segments'],r['oriented_path'][:1]);self.assertEqual(e['first_instruction_id'],r['instruction_ids'][0])
  self.assertEqual(e['source_binding_sha256'],digest(self.binding));self.assertEqual(e['source_text_hash'],self.binding['text_hash']);self.assertEqual(self.record,before)
 def test_no_binding_preserves_absence(self):
  del self.record['adaptation']['departure_handoffs'];self.refresh();self.assertIsNone(project(self.record))
 def test_tampered_adaptation_is_rejected(self):
  self.record['adaptation']['departure_handoffs'][0]['convergence_node_id']='other'
  with self.assertRaises(ConfigurationError):project(self.record)
 def test_ambiguous_prefix_or_wrong_convergence_is_rejected(self):
  original=copy.deepcopy(self.record)
  for kind in ('repeated','node'):
   self.record=copy.deepcopy(original)
   if kind=='repeated':
    route=self.record['adaptation']['manifest_fields']['routes'][0];route['oriented_path'].append(copy.deepcopy(route['oriented_path'][0]))
   else:self.record['adaptation']['departure_handoffs'][0]['convergence_node_id']='other'
   self.refresh()
   with self.assertRaises(ConfigurationError):project(self.record)
 def test_incomplete_preparation_cannot_be_projected_as_complete(self):
  t=next(t for t in self.record['adaptation']['manifest_fields']['navigation_texts']['entries'] if t['purpose']=='departure_preparation');t['text']=None;self.refresh()
  with self.assertRaises(ConfigurationError):project(self.record)
 def test_version_eight_declares_future_capability_and_retains_all_gates(self):
  args=(self.record,self.candidate,self.source,{'package_id':'synthetic-handoff','package_version':'1','purpose':'interface_test'},'2026-11-24T12:00:00+00:00')
  old=compose(*args,method_version='package-preparation/7');new=compose(*args,method_version='package-preparation/8')
  self.assertNotIn('departure_preparation_coverage',old['manifest_draft']);m=new['manifest_draft'];self.assertEqual(m['departure_preparation_coverage'],project(self.record));self.assertIn(FEATURE,m['compatibility']['required_features']);self.assertEqual(m['compatibility']['min_app_version'],MIN_APP_VERSION)
  self.assertTrue(new['export_blocked']);self.assertFalse(new['approval_granted']);self.assertTrue(any(b['code']=='departure_coverage_navigation_runtime_required' for b in new['blockers']))
  self.assertEqual(old,compose(*args,method_version='package-preparation/7'))
 def test_distribution_compaction_keeps_coverage_exactly(self):
  coverage=project(self.record);manifest={'departure_preparation_coverage':coverage,'routes':[]}
  result,_=compact(manifest);self.assertEqual(result['departure_preparation_coverage'],coverage)

 def test_version_nine_preserves_contract_and_removes_only_the_implemented_integration_requirements(self):
  args=(self.record,self.candidate,self.source,{'package_id':'synthetic-handoff','package_version':'2','purpose':'interface_test'},'2026-11-24T12:00:00+00:00')
  old=compose(*args,method_version='package-preparation/8');new=compose(*args,method_version='package-preparation/9')
  self.assertEqual(new['manifest_draft'],old['manifest_draft'])
  removed={'departure_handoff_consumer_validation_required','departure_coverage_navigation_runtime_required'}
  self.assertEqual(new['blockers'],[b for b in old['blockers'] if b['code'] not in removed])
  self.assertFalse(new['approval_granted']);self.assertTrue(new['export_blocked']);self.assertEqual(new['state'],'draft_blocked')
