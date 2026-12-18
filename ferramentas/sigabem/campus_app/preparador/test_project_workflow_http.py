import copy,json,tempfile,threading,time,unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import server,project_model as pm
from test_project_workflow import project

class WorkflowHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.workspace=server.Workspace(self.root)
        self.http=ThreadingHTTPServer(('127.0.0.1',0),server.handler(self.workspace));self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.http.server_port)
    def tearDown(self):self.http.shutdown();self.http.server_close();self.thread.join(timeout=3);self.tmp.cleanup()
    def call(self,path,body=None):
        with urlopen(Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'}),timeout=10) as r:return json.load(r)
    def test_new_projects_are_canonical_containers_and_future_modules_stay_reserved(self):
        p=self.call('/api/new',{'name':'Synthetic new project'});self.assertTrue(pm.structured(p))
        raw=json.loads((self.root/'projects'/(p['id']+'.json')).read_text());self.assertNotIn('routes',raw)
        self.assertEqual(raw['preparation']['modules']['photos']['kind'],'resource')
        p=self.call('/api/project/'+p['id']);self.assertEqual(p['workflow_status']['next_step'],'map')
        with self.assertRaises(HTTPError):self.call('/api/workflow/approve',{'id':p['id'],'revision':p['revision'],'step':'scripts','reviewed_by':'Synthetic'})
    def test_upgrade_creates_lossless_copy_and_keeps_original_bytes(self):
        p=project();p.pop('preparation');p.pop('visual_workflow');p['audio']={'keep':{'reviewed':True}};p['custom']={'value':42};self.workspace.write(p)
        old=self.root/'projects'/(p['id']+'.json');before=old.read_bytes()
        new=self.call('/api/project/upgrade-copy',{'id':p['id'],'revision':p['revision']})
        self.assertNotEqual(new['id'],p['id']);self.assertEqual(new['audio'],p['audio']);self.assertEqual(new['custom'],p['custom'])
        self.assertEqual(old.read_bytes(),before);self.assertTrue(list((self.root/'backups').glob('*before-project-v2*')))
        restored=self.call('/api/project/'+new['id']);self.assertEqual(restored['preparation']['origin']['project_id'],p['id'])
    def test_locality_screen_test_can_be_used_by_workflow_after_editorial_reviews(self):
        p=project();self.workspace.write(p)
        job=self.call('/api/interconnection',{'id':p['id'],'revision':p['revision']})
        for _ in range(100):
            job=self.call('/api/job/'+job['id'])
            if job['state'] in ('done','error'):break
            time.sleep(.01)
        self.assertEqual(job['state'],'done',job)
        for step in ('map','selection','connections'):
            p=self.call('/api/workflow/approve',{'id':p['id'],'revision':p['revision'],'step':step,'reviewed_by':'Synthetic reviewer'})
        self.assertEqual(p['workflow_status']['next_step'],'routes')
        p=self.call('/api/localities/select',{'id':p['id'],'revision':p['revision'],'selected_locality_ids':[]})
        self.assertEqual(p['workflow_status']['next_step'],'selection')
    def test_shared_access_test_creates_blank_internal_placeholders_without_routes(self):
        p=project();pois=p['source']['snapshot']['pois'];pois[1]['source_node_id']=pois[0]['source_node_id'];self.workspace.write(p)
        job=self.call('/api/interconnection',{'id':p['id'],'revision':p['revision']})
        for _ in range(100):
            job=self.call('/api/job/'+job['id'])
            if job['state'] in ('done','error'):break
            time.sleep(.01)
        self.assertTrue(job['report']['all_pairs_have_route'])
        p=self.call('/api/localities/internal-texts/prepare',{'id':p['id'],'revision':p['revision'],'job_id':job['id']})
        self.assertEqual(len(p['internal_locality_texts']['entries']),2)
        self.assertTrue(all(e['arrival_text']==e['departure_text']=='' for e in p['internal_locality_texts']['entries']))
        self.assertEqual(p['routes'],[]);self.assertEqual(p['audio'],{})
        self.assertEqual(p['visual_workflow']['approvals'],{})
    def test_http_pipeline_stops_generation_until_reviews_and_defers_scripts(self):
        p=project();self.workspace.write(p)
        def action(op,**kwargs):
            nonlocal p
            p=self.call('/api/workflow/'+op,{'id':p['id'],'revision':p['revision'],**kwargs});return p
        with self.assertRaises(HTTPError):self.call('/api/all-routes',{'id':p['id'],'revision':p['revision']})
        for step in ('map','selection'):action('approve',step=step,reviewed_by='Synthetic')
        action('connections');action('approve',step='connections',reviewed_by='Synthetic')
        job=self.call('/api/all-routes',{'id':p['id'],'revision':p['revision']})
        for _ in range(100):
            job=self.call('/api/job/'+job['id'])
            if job['state'] in ('done','error'):break
            time.sleep(.01)
        self.assertEqual(job['state'],'done',job);p=self.call('/api/project/'+p['id'])
        self.assertTrue(all(not r['sections'] for r in p['routes']))
        action('approve',step='routes',reviewed_by='Synthetic');action('approve',step='descriptions',reviewed_by='Synthetic',facts_confirmed=True)
        action('partition-preview');candidate=p['visual_workflow']['partition_preview']
        action('partition-review',candidate_id=candidate['workflow_candidate_id'],routes=[{'route_id':r['route_id'],'sections':r['sections']} for r in candidate['routes']],reviewed_by='Synthetic',facts_confirmed=True)
        action('approve',step='partition',reviewed_by='Synthetic');action('generate-scripts')
        self.assertTrue(all(r['sections'] for r in p['routes']))
        self.assertTrue(all(r['section_roles'][0]['role']=='single' for r in p['routes']))
        raw=json.loads((self.root/'projects'/(p['id']+'.json')).read_text());self.assertNotIn('routes',raw)
        with self.assertRaises(HTTPError):self.call('/api/export',{'id':p['id'],'revision':p['revision']})

if __name__=='__main__':unittest.main()
