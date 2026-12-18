import sys,threading,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.release_testing import ReleaseTests
from novo_empacotador.config import ConfigurationError

class FakeWorkspace:
 def __init__(self):self.started=threading.Event();self.finish=threading.Event()
 def release_candidate(self,key):return {'key':key}
 def check_release_candidate(self,key,consumer_target,cancel_event):
  self.started.set()
  while not self.finish.wait(.01):
   if cancel_event.is_set():raise ConfigurationError('Cancelado no cenário fictício')
  return {'key':'b'*64}

class ReleaseTestingTests(unittest.TestCase):
 def setUp(self):self.w=FakeWorkspace();self.runner=ReleaseTests(self.w)
 def tearDown(self):self.runner.close()
 def terminal(self,key):
  deadline=time.monotonic()+3
  while time.monotonic()<deadline:
   value=self.runner.job(key)
   if value['status'] not in ('queued','running'):return value
   time.sleep(.01)
  self.fail('Execução fictícia não terminou')
 def test_start_returns_before_work_and_result_is_pinned_to_release_and_target(self):
  job=self.runner.start('a'*64,'production_reference');self.assertTrue(self.w.started.wait(1))
  with self.assertRaises(ConfigurationError):self.runner.start('c'*64,'homologation')
  self.w.finish.set();done=self.terminal(job['key'])
  self.assertEqual(done['release_key'],'a'*64);self.assertEqual(done['consumer_target'],'production_reference');self.assertEqual(done['check_key'],'b'*64)
 def test_cancellation_never_yields_a_check_or_an_approval(self):
  job=self.runner.start('a'*64,'homologation');self.assertTrue(self.w.started.wait(1));self.runner.cancel(job['key']);done=self.terminal(job['key'])
  self.assertEqual(done['status'],'cancelled');self.assertIsNone(done['check_key'])
 def test_unknown_target_and_job_are_rejected(self):
  with self.assertRaises(ConfigurationError):self.runner.start('a'*64,'online_production')
  with self.assertRaises(ConfigurationError):self.runner.job('unavailable')

if __name__=='__main__':unittest.main()
