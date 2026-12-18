import copy,json,tempfile,threading,unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import server as preparador
import test_preparation_flow as fixtures

class PreparationHTTPTests(unittest.TestCase):
    def test_locality_selection_api_backup_and_read_only_diagnostics(self):
        import test_locality_units as unit_fixtures
        fixture=unit_fixtures.UnitTests();fixture.setUp();fixture.curated();p=fixture.p;p['source']['importer_version']=4
        with tempfile.TemporaryDirectory() as tmp:
            workspace=preparador.Workspace(Path(tmp));workspace.write(p)
            http=ThreadingHTTPServer(('127.0.0.1',0),preparador.handler(workspace));thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(http.server_port)
            def call(path,body=None):
                with urlopen(Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'}),timeout=10) as response:return json.load(response)
            try:
                current=call('/api/project/'+p['id']);old=copy.deepcopy(current['locality_configuration'])
                current=call('/api/localities/select',{'id':p['id'],'revision':current['revision'],'selected_locality_ids':['sigabem:locality:ru']})
                self.assertEqual(current['selected_locality_ids'],['sigabem:locality:ru']);self.assertEqual(current['locality_configuration'],old)
                self.assertEqual(len(current['locality_selection']['effective_locality_ids']),2)
                self.assertTrue(list((Path(tmp)/'backups').glob('*before-locality-selection*')))
                with urlopen(base+'/locality-selection.js',timeout=10) as response:self.assertEqual(response.status,200)
            finally:http.shutdown();http.server_close();thread.join(timeout=3)
    def test_revision_guards_native_preview_and_draft_operations(self):
        fixture=fixtures.NativeLocalitiesTests();fixture.setUp();p=fixture.p;p['source']['importer_version']=4
        with tempfile.TemporaryDirectory() as tmp:
            workspace=preparador.Workspace(Path(tmp));workspace.write(p);original=copy.deepcopy(p['routes'])
            http=ThreadingHTTPServer(('127.0.0.1',0),preparador.handler(workspace));thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(http.server_port)
            def call(path,body=None):
                request=Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
                with urlopen(request,timeout=10) as response:return json.load(response)
            try:
                current=call('/api/project/'+p['id']);revision=current['revision']
                result=call('/api/localities/native-proposal',{'id':p['id'],'revision':revision})
                self.assertEqual(len(result['configuration']['localities']),2)
                self.assertEqual(call('/api/project/'+p['id'])['revision'],revision)
                guidance=call('/api/guidance/preview',{'id':p['id'],'revision':revision})
                self.assertFalse(guidance['creates_graph_connections'])
                self.assertEqual(call('/api/project/'+p['id'])['revision'],revision)
                current=call('/api/guidance/settings',{'id':p['id'],'revision':revision,'settings':{'allow_metric_guidance':False}})
                revision=current['revision'];self.assertFalse(current['guidance_configuration']['allow_metric_guidance'])
                guidance=call('/api/guidance/preview',{'id':p['id'],'revision':revision})
                current=call('/api/guidance/save-drafts',{'id':p['id'],'revision':revision,'preview':guidance})
                revision=current['revision'];self.assertEqual(current['routes'],original)
                self.assertTrue(list((Path(tmp)/'backups').glob('*before-guidance*')))
                current=call('/api/navigation-texts/propose-route',{'id':p['id'],'revision':revision,'route_id':p['routes'][0]['id']})
                self.assertEqual(current['routes'],original);self.assertTrue(all(e['review_status']=='draft' for e in current['navigation_texts']['entries']))
                with self.assertRaises(HTTPError):call('/api/partition/preview',{'id':p['id'],'revision':revision})
                revision=current['revision'];plan=call('/api/partition/preview',{'id':p['id'],'revision':revision})
                self.assertEqual(call('/api/project/'+p['id'])['revision'],revision)
                current=call('/api/partition/apply',{'id':p['id'],'revision':revision,'plan':plan})
                self.assertEqual(current['section_partition']['status'],'approved');self.assertEqual(current['routes'],original)
                self.assertTrue(list((Path(tmp)/'backups').glob('*before-section-partition*')))
                with urlopen(base+'/section-partition.js',timeout=10) as response:self.assertEqual(response.status,200)
            finally:http.shutdown();http.server_close();thread.join(timeout=3)

if __name__=='__main__':unittest.main()
