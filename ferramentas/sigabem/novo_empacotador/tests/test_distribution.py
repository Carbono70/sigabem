"""Operational facts remain exact when removing known duplicate audit payloads."""
import copy,json,sys,threading,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import digest,ConfigurationError
from novo_empacotador.distribution import project,plan,verify_projection
from test_manifest_validation import manifest,preparation


class DistributionTests(unittest.TestCase):
    def source(self):
        value=manifest();value['routes'][0].update(source_features={'evidence':['synthetic']*1000},
          oriented_path=[{'segment_id':'e','direction':'reverse'}])
        value['segments'][0].update(rua=False,piso_tatil=None,rampa=True,
          source_metadata={'editor_only':'synthetic '*1000},future_extension={'keep':True})
        value['pois'][0]['source_metadata']={'editor_only':'synthetic '*1000}
        value['segment_provenance']={'e':{'canonical_json':'exact source bytes','sha256':'a'*64}}
        return preparation(value)

    def test_only_declared_audit_fields_removed_and_input_unchanged(self):
        source=self.source();before=copy.deepcopy(source)
        projected,removed=project(source['preparation']['manifest_draft'])
        self.assertEqual(source,before);self.assertEqual(len(removed),3)
        self.assertTrue(verify_projection(source,projected))
        for collection in ('pois','segments','routes'):
            for original,actual in zip(before['preparation']['manifest_draft'][collection],projected[collection]):
                for key,value in original.items():
                    if key not in ('source_metadata','source_features'):self.assertEqual(actual[key],value)
        self.assertEqual(projected['segment_provenance'],before['preparation']['manifest_draft']['segment_provenance'])

    def test_unresolved_text_and_blockers_are_not_filled_or_approved(self):
        source=self.source();source['preparation']['manifest_draft']['instructions'][0]['text']=None
        source['preparation']['blockers']=[{'code':'real_field_review_pending'}]
        source['sha256']=digest(source['preparation']);result=plan(source)['distribution']
        self.assertIsNone(result['manifest']['instructions'][0]['text'])
        self.assertTrue(result['content_gaps']);self.assertEqual(result['preparation_blockers'],source['preparation']['blockers'])
        self.assertFalse(result['approval_granted']);self.assertFalse(result['archive_built'])
        self.assertFalse(result['recordings_processed']);self.assertFalse(result['operational_export_available'])
        self.assertGreater(result['sizes']['saved_bytes'],0)

    def test_changed_physical_fact_or_source_hash_is_rejected(self):
        source=self.source();projected,_=project(source['preparation']['manifest_draft'])
        projected['segments'][0]['piso_tatil']=True
        with self.assertRaises(ConfigurationError):verify_projection(source,projected)
        source['sha256']='0'*64
        with self.assertRaises(ConfigurationError):plan(source)

    def test_removed_fields_remain_traceable_by_exact_hash(self):
        source=self.source();original=source['preparation']['manifest_draft'];_,removed=project(original)
        for row in removed:
            self.assertEqual(row['sha256'],digest(original[row['collection']][row['index']][row['field']]))
        self.assertEqual(plan(source),plan(source))

    def test_malformed_collection_and_foreign_identity_fail(self):
        with self.assertRaises(ConfigurationError):project({'segments':[None]})
        source=self.source();source['preparation']['identity']['package_version']='other'
        source['sha256']=digest(source['preparation'])
        with self.assertRaises(ConfigurationError):plan(source)

    def test_actual_consumer_accepts_the_same_synthetic_contract_after_projection(self):
        from novo_empacotador.manifest_validation import validate_manifest
        source=self.source();original=source['preparation']['manifest_draft']
        projected,_=project(original)
        self.assertTrue(validate_manifest(original)['valid'])
        self.assertTrue(validate_manifest(projected)['valid'])

    def test_http_plan_is_read_only_and_does_not_make_an_archive(self):
        from unittest.mock import Mock
        from novo_empacotador.server import make_server
        from novo_empacotador.workspace import Workspace
        source=self.source();workspace=Mock()
        workspace.package_preparation.return_value=source
        workspace.distribution_plan.side_effect=lambda key:Workspace.distribution_plan(workspace,key)
        server=make_server(workspace,0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/distribution-plan/'+source['key']) as response:
                result=json.load(response)
            self.assertEqual(result,plan(source))
            workspace.package_preparation.assert_called_once_with(source['key'])
            workspace._write.assert_not_called()
            self.assertFalse(result['distribution']['archive_built'])
        finally:
            server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
