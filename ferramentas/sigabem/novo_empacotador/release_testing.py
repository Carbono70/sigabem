"""Background final-archive tests, bounded cancellation and source-pinned results."""
import copy,threading,uuid
from .config import ConfigurationError
from .consumer_targets import target

class ReleaseTests:
    def __init__(self,workspace):self.workspace=workspace;self.lock=threading.RLock();self.jobs={};self.active=None;self.stop=None;self.thread=None
    def start(self,key,consumer_target):
        target(consumer_target);self.workspace.release_candidate(key)
        with self.lock:
            if self.active and self.jobs[self.active]['status'] in ('queued','running'):raise ConfigurationError('Um teste final já está em execução nesta instância')
            token=uuid.uuid4().hex;self.stop=threading.Event();self.active=token
            job={'key':token,'release_key':key,'consumer_target':consumer_target,'status':'queued','check_key':None,'error':None};self.jobs[token]=job
            self.thread=threading.Thread(target=self._run,args=(token,self.stop),daemon=True);self.thread.start();return copy.deepcopy(job)
    def _run(self,token,stop):
        with self.lock:self.jobs[token]['status']='running';job=copy.deepcopy(self.jobs[token])
        try:
            result=self.workspace.check_release_candidate(job['release_key'],consumer_target=job['consumer_target'],cancel_event=stop)
            with self.lock:self.jobs[token].update(status='completed',check_key=result['key'])
        except Exception as error:
            with self.lock:self.jobs[token].update(status='cancelled' if stop.is_set() else 'failed',error=str(error)[:2000])
    def job(self,key):
        with self.lock:
            if key not in self.jobs:raise ConfigurationError('Execução final não encontrada nesta instância')
            return copy.deepcopy(self.jobs[key])
    def cancel(self,key):
        with self.lock:
            if key!=self.active or self.jobs[key]['status'] not in ('queued','running'):raise ConfigurationError('Esta execução já terminou')
            self.stop.set();return copy.deepcopy(self.jobs[key])
    def close(self):
        with self.lock:
            if self.stop:self.stop.set()
        if self.thread:self.thread.join(timeout=25)
