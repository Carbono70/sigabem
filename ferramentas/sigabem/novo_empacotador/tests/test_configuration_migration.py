"""Explicit, lossless configuration conversion; no legacy runtime imports."""
import copy,json,tempfile,threading,tomllib,unittest,urllib.request
from pathlib import Path
from test_routes import PEN
from novo_empacotador.configuration_migration import proposal,serialize,MAX_SOURCE
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.workspace import Workspace,Conflict
from novo_empacotador.server import make_server


def source(limit=2):
    return '# Configuração inteiramente fictícia; comentário preservado.\r\n'+'''schema_version = 1
id = "synthetic-legacy-config"
project_id = "synthetic"
revision = 7
support_profile = "visual"
name = "Configuração sintética"
[routes]
alternatives_per_pair = '''+str(limit)+'''
allow_metric_guidance = false
prefer_continuous_tactile = false
long_gap_threshold_m = 5.0
tie_breaker = "fewer_decisions"
[routes.penalties]
'''+''.join(k+' = '+str(v)+'\n' for k,v in PEN.items())+'''[custom_metadata]
note = "Metadado preservado; não certificado como comportamento."
'''


class ConfigurationMigrationTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.w=Workspace(self.temp.name)
    def tearDown(self):self.w.consumer_tests.close();self.temp.cleanup()

    def test_preview_preserves_raw_source_comments_and_old_values(self):
        text=source();before=text;result=proposal(text);self.assertEqual(result['status'],'ready_for_review')
        converted=tomllib.loads(result['converted_toml']);self.assertEqual(converted['migration']['source_toml'],text);self.assertEqual(converted['migration']['legacy_document'],tomllib.loads(text))
        self.assertEqual(converted['distribution']['max_routes_per_pair'],2);self.assertFalse(converted['preparation']['allow_metric_guidance']);self.assertFalse(converted['recommendation']['prefer_continuous_tactile']);self.assertEqual(converted['recommendation']['penalties'],PEN)
        self.assertEqual(text,before);self.assertFalse(result['original_modified']);self.assertFalse(result['approval_granted'])

    def test_introduced_settings_and_mappings_are_explicit(self):
        result=proposal(source());mappings={r['source']:r['destination'] for r in result['mappings']}
        self.assertEqual(mappings['routes.alternatives_per_pair'],'distribution.max_routes_per_pair');self.assertEqual(mappings['routes.allow_metric_guidance'],'preparation.allow_metric_guidance')
        self.assertIn('alternative_search.max_expansions_per_pair',[r['path'] for r in result['introduced_values']]);self.assertIn('custom_metadata',result['preserved_sections'])

    def test_identity_changes_are_reported_without_changing_archived_identity(self):
        result=proposal(source(),target_id='synthetic-new-config',target_revision=1);doc=tomllib.loads(result['converted_toml'])
        self.assertEqual(len(result['identity_changes']),2);self.assertEqual(doc['id'],'synthetic-new-config');self.assertEqual(doc['migration']['legacy_document']['id'],'synthetic-legacy-config');self.assertEqual(doc['migration']['legacy_document']['revision'],7)

    def test_limit_above_four_is_blocked_without_truncation(self):
        result=proposal(source(9));self.assertEqual(result['status'],'blocked');self.assertIsNone(result['converted_toml']);self.assertEqual(next(r['value'] for r in result['mappings'] if r['source']=='routes.alternatives_per_pair'),9)

    def test_mixed_schema_cannot_overwrite_preexisting_new_sections(self):
        result=proposal(source()+'\n[distribution]\nmax_routes_per_pair=3\n');self.assertEqual(result['status'],'blocked');self.assertIn('mistura',result['issues'][0]['detail'])

    def test_schema_two_uses_normal_import_not_this_conversion(self):
        first=proposal(source());result=proposal(first['converted_toml']);self.assertEqual(result['status'],'blocked');self.assertIn('importação normal',result['issues'][0]['detail'])

    def test_malformed_input_produces_diagnostic_without_output(self):
        result=proposal('schema_version = [');self.assertEqual(result['status'],'blocked');self.assertIsNone(result['converted_toml']);self.assertTrue(result['issues'])

    def test_unhandled_date_metadata_is_not_silently_stringified(self):
        result=proposal(source()+'\n[dated]\nvalue=2026-11-21\n');self.assertEqual(result['status'],'blocked');self.assertEqual(result['source_toml'],source()+'\n[dated]\nvalue=2026-11-21\n')

    def test_unicode_quotes_backslash_and_newlines_roundtrip(self):
        original={'name':'Mapa ç "teste" \\','nested.key':{'content':'primeira\r\nsegunda','values':[{'id':'x','active':False},1,2.5]}}
        self.assertEqual(tomllib.loads(serialize(original)),original)

    def test_bom_source_is_accepted_and_preserved(self):
        result=proposal('\ufeff'+source());self.assertEqual(result['status'],'ready_for_review');self.assertEqual(tomllib.loads(result['converted_toml'])['migration']['source_toml'],'\ufeff'+source())

    def test_limits_and_invalid_target_values_are_rejected(self):
        with self.assertRaises(ConfigurationError):proposal('x'*(MAX_SOURCE+1))
        for values in ({'target_revision':True},{'target_revision':0},{'target_id':''}):self.assertEqual(proposal(source(),**values)['status'],'blocked')

    def test_include_requires_provided_adjustments_without_reading_paths(self):
        text=source()+'\n[adjustments]\nfile="adjustments.toml"\nrevision=1\n';self.assertEqual(proposal(text)['status'],'blocked')
        adjustments='schema_version=1\nid="synthetic-adjustments"\nrevision=1\nentries=[]\n';self.assertEqual(proposal(text,adjustments)['status'],'ready_for_review')

    def test_preview_and_accept_are_idempotent_and_web_editing_still_works(self):
        first=self.w.prepare_configuration_migration(source());self.assertEqual(self.w.prepare_configuration_migration(source()),first);self.assertEqual(self.w.catalogue()['configurations'],[])
        accepted=self.w.accept_configuration_migration(first['key']);self.assertEqual(self.w.accept_configuration_migration(first['key']),accepted)
        changed=self.w.revise_configuration(accepted['configuration']['key'],{'recommendation.tie_breaker':'real_length'},'Revisão sintética')
        self.assertEqual(changed['revision'],8);self.assertEqual(changed['document']['migration']['source_toml'],source());self.assertEqual(self.w.configuration_migration(first['key']),first)

    def test_conflicting_library_revision_is_not_overwritten(self):
        proposed=self.w.prepare_configuration_migration(source());plain=tomllib.loads(proposed['proposal']['converted_toml']);plain.pop('migration');old=self.w.import_configuration(serialize(plain))
        with self.assertRaises(Conflict):self.w.accept_configuration_migration(proposed['key'])
        self.assertEqual(self.w.configuration(old['key'])[0]['toml'],old['toml'])
        next_proposal=self.w.prepare_configuration_migration(source(),target_revision=8);self.assertEqual(self.w.accept_configuration_migration(next_proposal['key'])['configuration']['revision'],8)

    def test_rehashed_modified_output_is_rejected_and_blocked_proposal_cannot_import(self):
        record=self.w.prepare_configuration_migration(source());changed=copy.deepcopy(record);changed['proposal']['converted_toml']+='\n# alteração\n';changed['key']=digest(changed['proposal']);changed['sha256']=changed['key'];self.w._write('configuration_migrations',changed['key'],changed)
        with self.assertRaises(ConfigurationError):self.w.configuration_migration(changed['key'])
        blocked=self.w.prepare_configuration_migration(source(9))
        with self.assertRaises(ConfigurationError):self.w.accept_configuration_migration(blocked['key'])

    def test_http_prepare_read_and_accept(self):
        server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        def post(path,data):
            request=urllib.request.Request(base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:return json.load(response)
        try:
            record=post('/api/configuration-migrations/prepare',{'source_toml':source()})
            with urllib.request.urlopen(base+'/api/configuration-migrations/'+record['key']) as response:self.assertEqual(json.load(response),record)
            result=post('/api/configuration-migrations/accept',{'migration_key':record['key']});self.assertEqual(result['configuration']['sha256'],record['proposal']['configuration_sha256']);self.assertFalse(result['approval_granted'])
        finally:server.shutdown();server.server_close();thread.join()
