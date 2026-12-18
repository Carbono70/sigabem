"""Exact per-occurrence policy effects and immutable assessment histories."""
import copy,json,sys,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.assessment import compose
from novo_empacotador.inspection_disposition import evaluate
from novo_empacotador.server import make_server
import test_assessment as fixture


def record(levels=('require_review','require_resolution','report_only')):
 findings=[{'id':'finding-'+str(i),'title':'Ocorrência fictícia '+str(i),'level':level,'source':{'artifact':'synthetic','pointer':'/'+str(i)},'target':{'available':False,'route_id':None}} for i,level in enumerate(levels)]
 report={'findings':findings,'candidate_sha256':'a'*64,'action_plan_sha256':'b'*64,'narrative_sha256':'c'*64}
 return {'key':digest({'narrative_key':'synthetic','report':report}),'sha256':digest(report),'narrative_key':'synthetic','report':report}


def assessed(r,status='reviewed',index=0,previous=None):
 return compose(r['key'],r['report'],previous,[{'finding_id':r['report']['findings'][index]['id'],'status':status,'note':'Análise fictícia documentada.','evidence':['Evidência fictícia']}],'Autor fictício','Motivo fictício','2026-11-22T12:00:00Z')


class InspectionDispositionTests(unittest.TestCase):
 def test_unassessed_report_preserves_all_required_work(self):
  r=record();before=copy.deepcopy(r);out=evaluate(r);body=out['disposition'];self.assertEqual(out['key'],digest(body));self.assertEqual(out,evaluate(r));self.assertEqual(r,before)
  self.assertEqual(body['summary']['resolution_required'],1);self.assertEqual(body['summary']['reviews_pending'],1);self.assertEqual(body['summary']['informational'],1)
  self.assertEqual(body['summary']['work_remaining_occurrences'],2);self.assertFalse(body['summary']['review_round_complete']);self.assertFalse(body['approval_granted'])

 def test_review_and_exception_apply_only_to_the_exact_review_occurrence(self):
  for status,effect in [('reviewed','review_recorded'),('accepted_exception','exception_recorded')]:
   r=record(('require_review','require_review'));a=assessed(r,status);before=copy.deepcopy(a);body=evaluate(r,a)['disposition']
   self.assertEqual(body['findings'][0]['effect'],effect);self.assertEqual(body['summary']['reviews_pending'],1);self.assertEqual(a,before)
   self.assertEqual(body['findings'][0]['finding_sha256'],digest(r['report']['findings'][0]))

 def test_reviewing_a_resolution_requirement_never_resolves_it(self):
  r=record(('require_resolution',));a=assessed(r);body=evaluate(r,a)['disposition']
  self.assertEqual(body['findings'][0]['effect'],'resolution_required');self.assertEqual(body['summary']['resolution_required'],1)
  self.assertFalse(body['summary']['review_round_complete']);self.assertFalse(body['package_ready'])

 def test_forged_resolution_exception_is_rejected_even_with_rehashed_assessment(self):
  r=record(('require_resolution',));a=assessed(r);a['review']['assessments'][0]['status']='accepted_exception';a['sha256']=digest(a['review'])
  with self.assertRaises(ConfigurationError):evaluate(r,a)

 def test_reopening_does_not_rewrite_an_older_saved_round(self):
  r=record(('require_review',));a=assessed(r);one=evaluate(r,a);b=assessed(r,'open',previous=a)
  self.assertTrue(one['disposition']['summary']['review_round_complete']);self.assertFalse(evaluate(r,b)['disposition']['summary']['review_round_complete']);self.assertEqual(one,evaluate(r,a))

 def test_manual_change_request_is_visible_even_for_an_informational_policy(self):
  r=record(('report_only',));a=assessed(r,'needs_change');body=evaluate(r,a)['disposition']
  self.assertEqual(body['findings'][0]['effect'],'informational');self.assertEqual(body['summary']['manual_changes_requested'],1);self.assertEqual(body['summary']['work_remaining_occurrences'],1)

 def test_empty_report_has_no_work_but_does_not_approve_any_package(self):
  body=evaluate(record(()))['disposition'];self.assertTrue(body['summary']['review_round_complete']);self.assertFalse(body['approval_granted']);self.assertFalse(body['physical_approval_granted']);self.assertFalse(body['package_ready'])

 def test_source_changes_and_foreign_or_invalid_decisions_are_rejected(self):
  for change in ('report','assessment','foreign','duplicate','missing_evidence'):
   r=record();a=assessed(r)
   if change=='report':r['report']['findings'][0]['title']='Changed'
   elif change=='assessment':a['review']['assessments'][0]['note']='Changed'
   elif change=='foreign':a['review']['report_key']='d'*64;a['sha256']=digest(a['review'])
   elif change=='duplicate':a['review']['assessments'].append(copy.deepcopy(a['review']['assessments'][0]));a['sha256']=digest(a['review'])
   else:a['review']['assessments'][0]['evidence']=[];a['sha256']=digest(a['review'])
   with self.assertRaises(ConfigurationError):evaluate(r,a)


class InspectionDispositionWorkspaceTests(unittest.TestCase):
 setUp=fixture.AssessmentTests.setUp
 tearDown=fixture.AssessmentTests.tearDown
 def test_http_is_pinned_to_saved_revision_and_does_not_mutate_sources(self):
  r=self.report;finding=r['report']['findings'][0]
  a=self.w.revise_inspection(r['key'],0,[{'finding_id':finding['id'],'status':'reviewed','note':'Análise fictícia.','evidence':['Evidência fictícia']}],'Autor fictício','Motivo fictício')
  before={str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')}
  direct=self.w.inspection_disposition(r['key'],a['key']);self.assertEqual(direct['disposition']['assessment_revision'],1)
  server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/inspection-disposition/{r["key"]}?assessment_key={a["key"]}') as response:self.assertEqual(json.load(response),direct)
  finally:server.shutdown();server.server_close();thread.join()
  self.assertEqual(before,{str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')})
  self.assertEqual(r,self.w.inspection(r['key']));self.assertEqual(a,self.w.inspection_review(a['key']))

if __name__=='__main__':unittest.main()
