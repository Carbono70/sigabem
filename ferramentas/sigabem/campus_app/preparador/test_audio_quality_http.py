import json,shutil,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import audio_quality as aq,audio_quality_jobs as jobs
import test_audio_reuse as reuse_fixtures
import test_project_workflow_http as http_fixtures

class AudioQualityHTTPTests(unittest.TestCase):
    setUp=http_fixtures.WorkflowHTTPTests.setUp
    tearDown=http_fixtures.WorkflowHTTPTests.tearDown
    call=http_fixtures.WorkflowHTTPTests.call
    def fixture(self):
        p,r,raw=reuse_fixtures.AudioReuseTests().fixture();(self.root/'audio').mkdir()
        for key in p['audio_clips']:(self.root/'audio'/(key+'.wav')).write_bytes(raw)
        self.workspace.write(p);self.project=p
        self.original=(self.root/'projects'/(p['id']+'.json')).read_bytes();return p,r
    def wait(self,id):
        for _ in range(200):
            row=self.call('/api/job/'+id)
            if row['state'] in ('done','error','cancelled'):return row
            time.sleep(.01)
        self.fail('Job did not finish')
    def fake_worker(self,command,**kwargs):
        directory=Path(command[command.index('--output')+1]);manifest=json.loads((directory/'manifest.json').read_text())
        cases=[]
        for c in manifest['cases']:
            record={'transcript':c['expected'],'token_times':[],'duration_seconds':.1,'transcription_seconds':0,'cache_hit':False}
            cases.append(aq.evaluate(c,record))
        aq.save(directory/'report.json',{'contract':aq.VERSION,'cases':cases,'summary':{'total':len(cases),'needs_review':0,'failed':0,'cache_hits':0}})
        class Process:
            returncode=0
            def poll(self):return 0
        return Process()
    def test_async_run_reports_and_recordings_preserve_project_and_review(self):
        p,r=self.fixture()
        with patch.object(jobs,'readiness',return_value={'ready':True,'message':'test fixture'}),patch.object(jobs.subprocess,'Popen',side_effect=self.fake_worker) as process:
            start=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'route','route_id':r['id'],'limit':1})
            done=self.wait(start['id']);self.assertEqual(done['state'],'done',done)
            self.assertIn('--deny-network',process.call_args.args[0]);self.assertIn('--no-html',process.call_args.args[0])
        report=self.call('/api/audio-quality/report?id='+p['id']+'&run='+start['id']+'&filter=all')
        self.assertEqual(len(report['cases']),1);self.assertNotIn('file',report['cases'][0]);self.assertFalse(report['cases'][0]['listening_approved'])
        self.assertTrue(report['run']['selection']['truncated'])
        self.assertEqual((self.root/'projects'/(p['id']+'.json')).read_bytes(),self.original)
        self.assertEqual(len(self.call('/api/audio-quality/history?id='+p['id'])['runs']),1)
        raw=jobs.recording(self.root,p['id'],start['id'],report['cases'][0]['id']);self.assertEqual(raw[:4],b'RIFF')
        with self.assertRaises(ValueError):jobs.recording(self.root,p['id'],start['id'],'../secret')
        for url in ['/api/audio-quality/history?id=..','/api/audio-quality/report?id='+p['id']+'&run=../secret','/api/audio-quality/report?id='+p['id']+'&run='+start['id']+'&limit=1000']:
            with self.assertRaises(HTTPError):self.call(url)
    def test_runs_are_separate_and_bad_selection_never_starts_worker(self):
        p,r=self.fixture()
        with patch.object(jobs,'readiness',return_value={'ready':True,'message':'test fixture'}),patch.object(jobs.subprocess,'Popen',side_effect=self.fake_worker) as process:
            first=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'all','limit':1});self.wait(first['id'])
            before=(jobs.folder(self.root,p['id'],first['id'])/'report.json').read_bytes()
            second=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'all','limit':1});self.wait(second['id'])
            self.assertNotEqual(first['id'],second['id']);self.assertEqual((jobs.folder(self.root,p['id'],first['id'])/'report.json').read_bytes(),before)
            bad=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'selected','ids':['../../secret']});self.assertEqual(self.wait(bad['id'])['state'],'error')
            self.assertIn('Selecione',jobs.diagnostic(self.root,p['id'],bad['id']).decode())
            self.assertEqual(process.call_count,2)
        self.assertEqual((self.root/'projects'/(p['id']+'.json')).read_bytes(),self.original)
    def test_busy_guard_and_cancellation_work_after_revision_changes(self):
        p,r=self.fixture();started=threading.Event();processes=[]
        class Process:
            returncode=None
            def poll(self):return self.returncode
            def terminate(self):self.returncode=-1
            def wait(self,timeout=None):return self.returncode
            def kill(self):self.returncode=-1
        def spawn(*args,**kwargs):
            obj=Process();processes.append(obj);started.set();return obj
        with patch.object(jobs,'readiness',return_value={'ready':True,'message':'test fixture'}),patch.object(jobs.subprocess,'Popen',side_effect=spawn):
            job=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'all','limit':1});self.assertTrue(started.wait(2))
            with self.assertRaises(HTTPError):self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'all','limit':1})
            self.workspace.write(p)
            self.call('/api/audio-quality/cancel',{'id':p['id'],'revision':0,'run':job['id']})
            self.assertEqual(self.wait(job['id'])['state'],'cancelled')
            self.assertEqual(processes[0].returncode,-1)
    def test_changed_clip_is_rejected_by_preview(self):
        p,r=self.fixture()
        with patch.object(jobs,'readiness',return_value={'ready':True,'message':'test fixture'}),patch.object(jobs.subprocess,'Popen',side_effect=self.fake_worker):
            job=self.call('/api/audio-quality/start',{'id':p['id'],'revision':p['revision'],'scope':'all','limit':1});self.wait(job['id'])
        manifest=json.loads((jobs.folder(self.root,p['id'],job['id'])/'manifest.json').read_text())
        case=manifest['cases'][0];Path(case['file']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'mudou'):jobs.recording(self.root,p['id'],job['id'],case['id'])

if __name__=='__main__':unittest.main()
