"""Read-only bridge: actual consumer validation and exact source evidence."""
import copy,json,subprocess,threading,unittest,urllib.request
from pathlib import Path
from unittest.mock import patch
import test_cuts as fixture
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.manifest_validation import validate_manifest,diagnose,NODE,APP
from novo_empacotador.server import make_server


def manifest():
 return {'format':'campus-accessible-navigation','schema_version':1,'package_id':'synthetic-preflight','package_version':'1','campus_id':'synthetic','source_revision':1,'generated_at':'2026-11-22T03:00:00Z','publication_status':'lab',
  'pois':[{'id':'a','name':'Fictício A'},{'id':'b','name':'Fictício B'}],
  'routes':[{'id':'r','origin':'a','destination':'b','title':'Fictício','status':'draft','eligible':False,'distance_m':10,'distance_method':'synthetic','estimated_time_minutes':None,'recommendation_reason':None,'overview':'Somente ensaio.','conditions':[],'section_ids':['s'],'instruction_ids':['i'],'segment_ids':['e']}],
  'sections':[{'id':'s','title':'Trecho fictício','instruction_ids':['i'],'segment_ids':['e']}],
  'instructions':[{'id':'i','text':'Instrução fictícia.','confirmable':True,'section_id':'s','segment_id':'e'}],
  'audio':[],'segments':[{'id':'e'}]}


def preparation(value):
 body={'identity':{'package_id':value['package_id'],'package_version':value['package_version'],'purpose':'interface_test'},'manifest_draft':value,'approval_granted':False}
 return {'key':digest(['synthetic','1']),'sha256':digest(body),'preparation':body}


class ManifestValidationTests(unittest.TestCase):
 def test_valid_structure_has_exact_sources_without_approval(self):
  value=manifest();before=copy.deepcopy(value);record=preparation(value);out=diagnose(record);body=out['diagnostic']
  self.assertEqual(value,before);self.assertEqual(body['error_count'],0);self.assertTrue(body['validator']['valid'])
  self.assertEqual(body['manifest_sha256'],digest(value));self.assertEqual(out['sha256'],digest(body));self.assertEqual(out,diagnose(record))
  self.assertFalse(body['approval_granted']);self.assertFalse(body['package_ready']);self.assertTrue(body['export_blocked'])
  self.assertEqual({r['path'] for r in body['validator']['validator_files']},{'schema.ts','compatibility.ts','departure-coverage.ts','localities.ts','access-choices.ts','producer-ranking.ts','navigation-texts.ts','navigation-phase-timing.ts','guidance-transitions.ts','audio-playlists.ts'})

 def test_missing_voice_does_not_hide_independent_structural_errors(self):
  value=manifest();value.update(schema_version=2,compatibility={'app_id':'sigabem','min_app_version':'0.21.0','required_features':[]})
  value['instructions'][0]['text']=None
  out=diagnose(preparation(value))['diagnostic']
  self.assertFalse(out['validator']['valid']);self.assertTrue(out['validator']['structure_check_ran'])
  self.assertIn('voice_info',out['validator']['errors'][0]);self.assertGreater(out['error_count'],len(out['validator']['errors']))
  finding=next(f for f in out['findings'] if f['target'] and f['target']['kind']=='instruction')
  self.assertEqual(finding['target']['id'],'i');self.assertEqual(finding['target']['route_ids'],['r']);self.assertEqual(finding['target']['source_sha256'],digest(value['instructions'][0]))
  self.assertNotIn('voice_info',value)

 def test_unknown_capability_stops_dependent_inspection(self):
  value=manifest();value['compatibility']={'app_id':'sigabem','min_app_version':'0.21.0','required_features':['not-supported']}
  result=validate_manifest(value);self.assertFalse(result['valid']);self.assertFalse(result['structure_check_ran'])

 def test_malformed_manifest_reports_rejection_instead_of_acceptance(self):
  for value in (None,[],{}, {'schema_version':1,'routes':None}):
   self.assertFalse(validate_manifest(value)['valid'])

 def test_rehashed_foreign_access_evidence_is_rejected_by_actual_consumer(self):
  path=APP.parents[1]/'test/fixtures/access-choice-projection-v1.json'
  value=json.loads(path.read_text(encoding='utf-8'))
  value['producer_access_choices']['configuration_sha256']='c'*64
  result=validate_manifest(value)
  self.assertTrue(any('producer_access_choices' in e for e in result['inspection_errors']))

 def test_unavailable_runtime_and_timeout_never_generate_a_certificate(self):
  with self.assertRaises(ConfigurationError):validate_manifest(manifest(),node=Path('missing-node-for-test'))
  with patch('novo_empacotador.manifest_validation.subprocess.run',side_effect=subprocess.TimeoutExpired('node',45)):
   with self.assertRaises(ConfigurationError):validate_manifest(manifest())

 def test_invalid_engine_output_or_changed_sources_are_rejected(self):
  good=validate_manifest(manifest())
  for mutate in (lambda v:v.update(manifest_sha256='0'*64),lambda v:v.update(valid=False),lambda v:v.update(validator_files=[]),lambda v:v['validator_files'][0].update(sha256='0'*64),lambda v:v.update(bridge_sha256='0'*64),lambda v:v.update(inspection_errors=['inconsistent'])):
   bad=copy.deepcopy(good);mutate(bad)
   with patch('novo_empacotador.manifest_validation.subprocess.run',return_value=subprocess.CompletedProcess([],0,json.dumps(bad).encode(),b'')):
    with self.assertRaises(ConfigurationError):validate_manifest(manifest())
  for output in (b'not json',b'null',b'{}'):
   with patch('novo_empacotador.manifest_validation.subprocess.run',return_value=subprocess.CompletedProcess([],0,output,b'')):
    with self.assertRaises(ConfigurationError):validate_manifest(manifest())

 def test_changed_preparation_hash_is_rejected_before_running_node(self):
  record=preparation(manifest());record['preparation']['manifest_draft']['package_version']='other'
  with patch('novo_empacotador.manifest_validation.subprocess.run') as run:
   with self.assertRaises(ConfigurationError):diagnose(record)
   run.assert_not_called()


class ManifestValidationWorkspaceTests(unittest.TestCase):
 setUp=fixture.CutTests.setUp
 tearDown=fixture.CutTests.tearDown
 def prepared(self):
  actions=self.w.prepare_actions(self.key);story=self.w.prepare_narrative(actions['key']);adaptation=self.w.prepare_adaptation(story['key'])
  return self.w.prepare_package(adaptation['key'],'synthetic-validator','1','interface_test')

 def test_real_workspace_and_http_are_read_only_and_reject_changed_preparation(self):
  preparation=self.prepared();before={str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')}
  direct=self.w.manifest_validation(preparation['key']);self.assertGreater(direct['diagnostic']['error_count'],1)
  server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/manifest-validation/{preparation["key"]}') as response:self.assertEqual(json.load(response),direct)
  finally:server.shutdown();server.server_close();thread.join()
  self.assertEqual(before,{str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')})
  self.assertEqual(preparation,self.w.package_preparation(preparation['key']))
  modified=copy.deepcopy(preparation);modified['preparation']['manifest_draft']['map_name']='Rehashed';modified['sha256']=digest(modified['preparation'])
  self.w._path('package_preparations',preparation['key']).write_text(json.dumps(modified),encoding='utf-8')
  with self.assertRaises(ConfigurationError):self.w.manifest_validation(preparation['key'])

if __name__=='__main__':unittest.main()
