"""Preparation-bound decisions and effective non-audio gates."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import test_cuts as fixture
from novo_empacotador.config import ConfigurationError
from novo_empacotador.workspace import Conflict


class PackageReviewTests(unittest.TestCase):
 setUp=fixture.CutTests.setUp
 tearDown=fixture.CutTests.tearDown
 def prepared(self):
  actions=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(actions['key']);adapt=self.w.prepare_adaptation(story['key'])
  return self.w.prepare_package(adapt['key'],'synthetic-package-review','1','interface_test')
 def decision(self,item,status='reviewed'):
  return {'finding_id':item['id'],'status':status,'note':'Conferência fictícia da ocorrência e de seu contexto.','evidence':['Registro de teste, não aplicável a fatos reais.']}
 def test_effective_review_is_reconstructed_and_can_be_reopened_without_changing_preparation(self):
  prep=self.prepared();context=self.w.package_review_context(prep['key']);item=next(i for i in context['items'] if i['level']=='require_review')
  a=self.w.revise_package_review(prep['key'],0,[self.decision(item)],'Revisor fictício','Conferir fonte fictícia')
  b=self.w.revise_package_review(prep['key'],1,[self.decision(item,'open')],'Revisor fictício','Reabrir fonte fictícia')
  self.assertEqual(a,self.w.package_review(a['key']));self.assertEqual(b,self.w.package_review(b['key']));self.assertEqual(prep,self.w.package_preparation(prep['key']))
  self.assertEqual(b['review']['parent_record_sha256'],a['sha256'])
  with self.assertRaises(Conflict):self.w.revise_package_review(prep['key'],0,[self.decision(item)],'x','motivo')
 def test_source_gate_cannot_be_replaced_by_a_generic_review(self):
  prep=self.prepared();ctx=self.w.package_review_context(prep['key'],0,100);field=next(i for i in ctx['items'] if i['kind']=='route_field_review')
  with self.assertRaises(ConfigurationError):self.w.revise_package_review(prep['key'],0,[self.decision(field,'accepted_exception')],'x','motivo')
  before=copy.deepcopy(prep);out=self.w.non_audio_finalization(prep['key'])['finalization']
  self.assertFalse(out['ready_for_audio']);self.assertIn('text_content',out['pending_non_audio_gates']);self.assertFalse(out['operational_export_available']);self.assertEqual(prep,before)
 def test_decisions_are_pinned_to_exact_preparation_and_are_not_transferred(self):
  prep=self.prepared();item=self.w.package_review_context(prep['key'])['items'][0]
  a=self.w.revise_package_review(prep['key'],0,[self.decision(item)],'x','motivo')
  other=self.w.prepare_package(prep['preparation']['adaptation_key'],'synthetic-package-review','2','interface_test')
  with self.assertRaises(ConfigurationError):self.w.non_audio_finalization(other['key'],a['key'])

if __name__=='__main__':unittest.main()
