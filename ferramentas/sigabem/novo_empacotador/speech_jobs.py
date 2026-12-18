"""Sequential, audited recording jobs with verified reuse and no approval."""
import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import uuid

from .config import ConfigurationError,canonical,digest
from .recording_identity import _sha256
from .recording_library import RecordingLibrary
from .speech_renderer import prepare_request,render,validate_settings

CONTRACT='sigabem.speech-job/1'
RUN_LOCK=threading.RLock()


def _write_new(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.tmp',delete=False) as stream:
            temporary=Path(stream.name);stream.write(canonical(value).encode('utf-8'));stream.flush();os.fsync(stream.fileno())
        os.link(temporary,path)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


class SpeechJobs:
    def __init__(self,library_root,jobs_root,model_root,expected_inventory,*,runtime_factory=None):
        self.library=RecordingLibrary(library_root)
        self.jobs_root=Path(jobs_root).resolve();self.model_root=Path(model_root).resolve()
        if self.jobs_root.is_relative_to(self.model_root) or self.library.root.is_relative_to(self.model_root):
            raise ConfigurationError('Jobs/library cannot be inside the model directory')
        self.expected_inventory=copy.deepcopy(expected_inventory)
        self.runtime_factory=runtime_factory

    def run(self,requests,audio):
        audio=validate_settings(audio)
        policy=audio.get('regeneration')
        if policy not in ('changed_only','always'):raise ConfigurationError('Explicit regeneration policy required')
        if not isinstance(requests,list) or not 1<=len(requests)<=1000:raise ConfigurationError('Submit between 1 and 1000 recording requests per job')
        requests=copy.deepcopy(requests);seen=set()
        for item in requests:
            if not isinstance(item,dict) or not {'id','text'}<=set(item) or set(item)-{'id','text','record_key'}:
                raise ConfigurationError('Recording request requires id/text and optional record_key')
            if not isinstance(item['id'],str) or not item['id'].strip() or item['id'] in seen:raise ConfigurationError('Request IDs must be explicit and unique')
            if not isinstance(item['text'],str) or not item['text'].strip() or len(item['text'])>12000:raise ConfigurationError('Request text must have 1 to 12000 characters')
            if 'record_key' in item:
                _sha256(item['record_key'],'record_key')
                if policy=='always':raise ConfigurationError('An exact reuse selection conflicts with regeneration=always')
            seen.add(item['id'])
        with RUN_LOCK:
            identifier=uuid.uuid4().hex
            folder=(self.jobs_root/identifier).resolve()
            if not folder.is_relative_to(self.jobs_root):raise ConfigurationError('Job outside local root')
            folder.mkdir(parents=True,exist_ok=False)
            manifest={'format':CONTRACT,'id':identifier,'requests':requests,'audio':audio,
                      'expected_inventory':self.expected_inventory,'approval_granted':False}
            _write_new(folder/'request.json',{'key':digest(manifest),**manifest})
            receipts=[];resolved={};failure=None
            for index,item in enumerate(requests):
                try:
                    prepared=prepare_request(item['text'],audio,self.model_root,self.expected_inventory,runtime_factory=self.runtime_factory)
                    identity=prepared['identity'];selection=item.get('record_key');group=(identity['key'],selection)
                    source='generated';render_path=None
                    if group in resolved:
                        record=self.library.get(identity,resolved[group]);source='same_job'
                    elif policy=='changed_only':
                        record=self.library.get(identity,selection);source='reused' if record else 'generated'
                    else:record=None
                    if record is None:
                        render_path='renders/'+str(index).zfill(6)
                        generated=render(item['text'],audio,self.model_root,self.expected_inventory,folder/render_path,runtime_factory=self.runtime_factory)
                        if generated['identity']!=identity:raise ConfigurationError('Effective inputs changed between preparation and generation')
                        record=self.library.store(identity,folder/render_path/'original.wav')
                        if record['file_sha256']!=generated['file_sha256']:raise ConfigurationError('Stored bytes differ from generation receipt')
                    record=self.library.get(identity,record['key'])
                    resolved[group]=record['key']
                    receipt={'request_id':item['id'],'status':'ready','source':source,
                        'identity_key':identity['key'],'record_key':record['key'],
                        'file_sha256':record['file_sha256'],'duration_seconds':record['wave']['duration_seconds'],
                        'prepared_text':prepared['prepared_text'],'render_directory':render_path,
                        'reviewed':False,'approval_granted':False}
                except Exception as error:
                    failure={'request_id':item['id'],'error_type':type(error).__name__,'message':str(error)}
                    receipt={'request_id':item['id'],'status':'failed','failure':failure,'approval_granted':False}
                _write_new(folder/('request-'+str(index).zfill(6)+'.json'),{'key':digest(receipt),**receipt})
                receipts.append(receipt)
                if failure:break
            report={'format':CONTRACT,'id':identifier,'status':'failed' if failure else 'completed',
                'request_key':digest(manifest),'receipts':receipts,
                'pending_request_ids':[item['id'] for item in requests[len(receipts):]],
                'generated_count':sum(r.get('source')=='generated' for r in receipts),
                'reused_count':sum(r.get('source') in ('reused','same_job') for r in receipts),
                'failure':failure,'approval_granted':False,'package_generated':False}
            _write_new(folder/'result.json',{'key':digest(report),**report})
            return report
