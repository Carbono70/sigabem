import copy,json,unittest
from urllib.error import HTTPError
import test_project_workflow_http as http_base
from test_project_workflow import project

class WorkspaceHTTPTests(unittest.TestCase):
    setUp=http_base.WorkflowHTTPTests.setUp
    tearDown=http_base.WorkflowHTTPTests.tearDown
    call=http_base.WorkflowHTTPTests.call
    def test_versions_profiles_and_copy_do_not_modify_original(self):
        p=project();self.workspace.write(p);file=self.root/'projects'/(p['id']+'.json');original=file.read_bytes()
        version=self.call('/api/workspace/checkpoint',{'id':p['id'],'revision':p['revision'],'label':'Primeira versão'})
        profile=self.call('/api/workspace/profile',{'id':p['id'],'revision':p['revision'],'label':'Padrão visual'})
        clone=self.call('/api/workspace/create',{'project_id':'gragoata-uff','version_id':version['id']})
        self.assertNotEqual(clone['id'],p['id']);self.assertEqual(file.read_bytes(),original)
        self.assertEqual(len(self.call('/api/workspace')['versions']),1)
        fresh=self.call('/api/workspace/create',{'project_id':'gragoata-uff','profile_id':profile['id']});self.assertIsNone(fresh['source'])
    def test_reuse_compares_and_checkpoints_before_changing_component(self):
        p=project();p['editorial_profile']={'close_decisions_m':2};self.workspace.write(p)
        version=self.call('/api/workspace/checkpoint',{'id':p['id'],'revision':p['revision']})
        target=project();target['id']='abcdef0123456789';self.workspace.write(target)
        report=self.call('/api/workspace/compare',{'id':target['id'],'revision':target['revision'],'version_id':version['id']});self.assertEqual(report['rules']['status'],'compatible')
        result=self.call('/api/workspace/reuse',{'id':target['id'],'revision':target['revision'],'version_id':version['id'],'components':['rules']})
        self.assertEqual(result['editorial_profile']['close_decisions_m'],2);self.assertEqual(len(self.call('/api/workspace')['versions']),2)
        with self.assertRaises(HTTPError):self.call('/api/workspace/reuse',{'id':target['id'],'revision':target['revision'],'version_id':version['id'],'components':['rules']})
    def test_settings_rules_and_archive_preserve_source_and_require_valid_input(self):
        p=project();self.workspace.write(p);source=copy.deepcopy(p['source'])
        p=self.call('/api/workspace/settings',{'id':p['id'],'revision':p['revision'],'partition':{'reuse_level':80,'min_section_m':6,'max_section_m':70}})
        self.assertEqual(p['preferred_partition_settings']['reuse_level'],80);self.assertEqual(p['source'],source)
        p=self.call('/api/preparation-rules',{'id':p['id'],'revision':p['revision'],'rules':[{'id':'rule1','name':'Aviso','condition':'always','target':'overview','text':'Texto adicional.','priority':50,'enabled':False}]})
        self.assertEqual(len(p['preparation_rules']),1);before=(self.root/'projects'/(p['id']+'.json')).read_bytes()
        self.call('/api/workspace/archive',{'id':p['id'],'revision':p['revision'],'archived':True});self.assertEqual((self.root/'projects'/(p['id']+'.json')).read_bytes(),before)
        self.assertTrue(self.call('/api/workspace')['preparations'][0]['archived'])
    def test_top_level_project_identity_is_separate_from_map_presentation(self):
        p=project();self.workspace.write(p);before=(self.root/'projects'/(p['id']+'.json')).read_bytes()
        row=self.call('/api/workspace/project',{'project_id':'gragoata-uff','name':'Gragoatá - UFF','location':'Campus do Gragoatá'})
        self.assertEqual(row['location'],'Campus do Gragoatá');self.assertEqual((self.root/'projects'/(p['id']+'.json')).read_bytes(),before)

if __name__=='__main__':unittest.main()
