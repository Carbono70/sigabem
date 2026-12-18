"""Background orchestration, persistent downloads and protected local HTTP."""
import copy,json,sys,time,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import test_recorded_archive as archive_fixture
from novo_empacotador.audio_builds import AudioBuilds,build,save
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.server import make_server

class AudioBuildTests(unittest.TestCase):
    setUp=archive_fixture.RecordedArchiveTests.setUp
    runtime=archive_fixture.RecordedArchiveTests.runtime
    jobs=archive_fixture.RecordedArchiveTests.jobs
    encoder=archive_fixture.RecordedArchiveTests.encoder
    sources=archive_fixture.RecordedArchiveTests.sources

    def workspace(self,missing=False):
        preparation,candidate=self.sources();preparation['preparation']['candidate_key']='synthetic-candidate'
        if missing:preparation['preparation']['manifest_draft']['instructions'][0]['text']=None
        preparation['sha256']=digest(preparation['preparation'])
        w=Mock();w.root=self.root/'workspace';w.root.mkdir(exist_ok=True);(w.root/'package_preparations').mkdir(exist_ok=True)
        w._path.side_effect=lambda kind,key:w.root/kind/(key+'.json')
        (w.root/'package_preparations'/(preparation['key']+'.json')).write_text('{}',encoding='utf-8')
        w.package_preparation.return_value=preparation;w.candidate.return_value=candidate
        return w,preparation

    def manager(self,w):
        self.encoding_calls=0
        def execute(identifier):build(w,identifier,jobs=self.jobs(),encoder=self.encoder(),model=self.model,inventory=self.expected)
        manager=AudioBuilds(w,executor=execute)
        self.addCleanup(lambda:[manager.wait(identifier,60) for identifier in list(manager.threads)])
        return manager

    def finished(self,manager,identifier):
        for _ in range(1000):
            status=manager.get(identifier)
            if status['status'] not in ('queued','running'):
                manager.wait(identifier); return status
            time.sleep(.01)
        self.fail('Background generation did not finish')

    def test_complete_background_pipeline_and_persistent_download(self):
        w,preparation=self.workspace();manager=self.manager(w);queued=manager.start(preparation['key'])
        status=self.finished(manager,queued['id']);self.assertEqual(status['status'],'completed',status)
        data=manager.archive(queued['id']);self.assertTrue(data.startswith(b'PK'))
        import io,zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as archive:manifest=json.loads(archive.read('manifest.json'))
        self.assertEqual(manifest['publication_status'],'interface_test')
        self.assertEqual(len(manifest['audio_playlists']['entries']),2)
        self.assertTrue(all(r['interface_test'] and r['status']=='draft' and r['eligible'] is False for r in manifest['routes']))
        self.assertEqual(AudioBuilds(w).archive(queued['id']),data)
        self.assertFalse(status['approval_granted']);self.assertEqual(status['result']['audio_verified_count'],2)

    def test_missing_text_stops_before_synthesis(self):
        w,preparation=self.workspace(missing=True);manager=self.manager(w);job=manager.start(preparation['key'])
        status=self.finished(manager,job['id']);self.assertEqual(status['status'],'needs_review',status)
        self.assertGreater(status['gap_count'],0);self.assertEqual(self.calls,[])
        with self.assertRaises(ConfigurationError):manager.archive(job['id'])

    def test_corrupted_zip_cannot_be_downloaded(self):
        w,preparation=self.workspace();manager=self.manager(w);job=manager.start(preparation['key']);self.finished(manager,job['id'])
        (manager.folder(job['id'])/'candidate.zip').write_bytes(b'changed')
        with self.assertRaises(ConfigurationError):manager.archive(job['id'])

    def test_changed_sources_fail_with_diagnostic(self):
        w,preparation=self.workspace();w.package_preparation.side_effect=ConfigurationError('Source changed')
        manager=self.manager(w);job=manager.start(preparation['key']);status=self.finished(manager,job['id'])
        self.assertEqual(status['status'],'failed');self.assertIn('Source changed',status['error'])
        self.assertFalse((manager.folder(job['id'])/'candidate.zip').exists())

    def test_two_managers_cannot_run_simultaneously_in_one_workspace(self):
        w,preparation=self.workspace();release=threading.Event();ended=threading.Event()
        def execute(identifier):
            release.wait(5);save(manager.folder(identifier)/'status.json',{'id':identifier,'status':'needs_review','phase':'texts','preparation_key':preparation['key']});ended.set()
        manager=AudioBuilds(w,executor=execute);job=manager.start(preparation['key'])
        try:
            with self.assertRaises(ConfigurationError):AudioBuilds(w,executor=execute).start(preparation['key'])
        finally:release.set();ended.wait(5)
        self.finished(manager,job['id'])

    def test_executor_failure_is_recorded_and_lock_released(self):
        w,preparation=self.workspace()
        def crash(_):raise RuntimeError('Synthetic worker failure')
        manager=AudioBuilds(w,executor=crash);job=manager.start(preparation['key']);status=self.finished(manager,job['id'])
        self.assertEqual(status['status'],'failed');self.assertIn('worker failure',status['error'])
        for _ in range(100):
            if not (manager.root/'active.lock').exists():break
            time.sleep(.01)
        self.assertFalse((manager.root/'active.lock').exists())

    def test_invalid_ids_and_missing_preparation_never_create_generation(self):
        w,preparation=self.workspace();manager=AudioBuilds(w)
        for identifier in ('../outside','z'*32,'a'*64):
            with self.assertRaises(ConfigurationError):manager.get(identifier)
        with self.assertRaises(ConfigurationError):manager.start('0'*64)
        self.assertFalse(manager.root.exists())

    def test_http_page_post_guard_polling_and_download(self):
        w,preparation=self.workspace();manager=self.manager(w);server=make_server(w,0,audio_builds=manager)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(server.server_port)
        try:
            with urllib.request.urlopen(base+'/gerar-audios') as response:
                page=response.read().decode();self.assertIn('buildForm',page);self.assertIn('/audio-builds.js',page);self.assertIn("script-src 'self'",response.headers['Content-Security-Policy'])
            data=json.dumps({'preparation_key':preparation['key']}).encode()
            bad=urllib.request.Request(base+'/api/audio-builds',data=data,headers={'Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(bad)
            self.assertEqual(error.exception.code,403)
            request=urllib.request.Request(base+'/api/audio-builds',data=data,headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:self.assertEqual(response.status,202);job=json.load(response)
            status=self.finished(manager,job['id']);self.assertEqual(status['status'],'completed',status)
            with urllib.request.urlopen(base+'/api/audio-builds/'+job['id']) as response:self.assertEqual(json.load(response),status)
            with urllib.request.urlopen(base+'/api/audio-builds/'+job['id']+'/archive') as response:self.assertEqual(response.read(),manager.archive(job['id']))
            with urllib.request.urlopen(base+'/api/audio-builds/'+job['id']+'/report') as response:self.assertEqual(json.load(response)['audio_verified_count'],2)
        finally:server.shutdown();server.server_close();thread.join()

    def test_diagnostic_report_contains_full_plan(self):
        w,preparation=self.workspace(missing=True);manager=self.manager(w);job=manager.start(preparation['key'])
        status=self.finished(manager,job['id']);report=manager.report(job['id'])
        self.assertEqual(report['preparation_key'],preparation['key']);self.assertEqual(len(report['gaps']),status['gap_count'])

    def test_orphaned_lock_is_not_removed_automatically(self):
        w,preparation=self.workspace();manager=AudioBuilds(w);manager.root.mkdir()
        (manager.root/'active.lock').write_text('0'*32,encoding='utf-8')
        with self.assertRaises(ConfigurationError):manager.start(preparation['key'])
        self.assertEqual((manager.root/'active.lock').read_text(encoding='utf-8'),'0'*32)

    @unittest.skipUnless(__import__('os').name=='nt','Windows sharing violation')
    def test_transient_status_read_denial_is_retried(self):
        w,preparation=self.workspace();manager=AudioBuilds(w);identifier='1'*32;folder=manager.folder(identifier);folder.mkdir(parents=True)
        expected={'id':identifier,'status':'queued'};save(folder/'status.json',expected)
        original=Path.open;attempts=[]
        def read(path,*args,**kwargs):
            if path.name=='status.json' and args and args[0]=='rb' and not attempts:
                attempts.append(True);raise PermissionError(13,'Synthetic sharing conflict')
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',new=read):self.assertEqual(manager.get(identifier),expected)
        self.assertEqual(len(attempts),1)

    @unittest.skipUnless(__import__('os').name=='nt','Windows sharing violation')
    def test_transient_atomic_replace_denial_is_retried(self):
        from novo_empacotador import audio_builds
        path=self.root/'status.json';original=audio_builds.os.replace;attempts=[]
        def replace(source,destination):
            attempts.append(True)
            if len(attempts)==1:raise PermissionError(13,'Synthetic sharing conflict')
            return original(source,destination)
        with patch.object(audio_builds.os,'replace',side_effect=replace):save(path,{'status':'completed'})
        self.assertEqual(json.loads(path.read_text()),{'status':'completed'});self.assertEqual(len(attempts),2)

if __name__=='__main__':unittest.main()
