"""Explicit adapter execution using a fake engine and real numeric arrays."""
import copy,hashlib,json,sys,tempfile,unittest,wave
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.model_inventory import inventory_files
from novo_empacotador.recording_library import RecordingLibrary
from novo_empacotador.speech_renderer import MODEL_FILES,REVISION,render,validate_settings

class RendererTests(unittest.TestCase):
 def setUp(self):
  import numpy as np
  self.np=np
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.model=self.root/'model'
  for name in MODEL_FILES:
   path=self.model/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'synthetic model fixture')
  (self.model/'onnx/tts.json').write_text(json.dumps({'ae':{'sample_rate':24000}}),encoding='utf-8')
  self.expected=inventory_files(self.model,list(MODEL_FILES))
  self.audio=dict(engine='supertonic-2',voice='ana',provider_voice_id='F3',model_revision=REVISION,speed=1.15,steps=10,seed=42,dictionary=[dict(written='Y',spoken='ipsulon',approved=True)],numbers_to_words=False,audio_profile='A3',concatenate_sentences=True,regeneration='changed_only')
  self.calls=[];owner=self
  class Engine:
   sample_rate=24000
   def __init__(self,**kw):owner.calls.append(('load',kw))
   def get_voice_style(self,**kw):owner.calls.append(('style',kw));return 'fixture-style'
   def synthesize(self,text,**kw):
    owner.calls.append(('synthesize',text,kw))
    return owner.np.full((1,240),.1,dtype=owner.np.float32),owner.np.array([.01])
  self.engine=Engine
 def runtime(self):return self.np,self.engine,{'runtime':'synthetic','adapter':'fixture'}
 def run_render(self,name='render'):
  return render('Y: siga 20 metros.',self.audio,self.model,self.expected,self.root/name,runtime_factory=self.runtime)
 def test_effective_arguments_and_original_text_are_preserved(self):
  before=copy.deepcopy(self.audio);result=self.run_render()
  self.assertEqual(self.audio,before);self.assertEqual(result['prepared_text']['display_text'],'Y: siga 20 metros.')
  self.assertEqual(self.calls[0][1]['model'],'supertonic-2');self.assertIs(self.calls[0][1]['auto_download'],False)
  self.assertEqual(self.calls[1],('style',{'voice_name':'F3'}))
  call=self.calls[2];self.assertEqual(call[1],'ipsulon: siga 20 metros.');self.assertEqual(call[2]['speed'],1.15);self.assertEqual(call[2]['total_steps'],10);self.assertEqual(call[2]['lang'],'pt')
  self.assertFalse(result['reviewed']);self.assertFalse(result['approval_granted'])
  library=RecordingLibrary(self.root/'library');record=library.store(result['identity'],self.root/'render/original.wav')
  self.assertEqual(record['file_sha256'],result['file_sha256']);self.assertEqual(record['wave']['frames'],240)
 def test_numpy_random_state_is_restored(self):
  self.np.random.seed(91);before=self.np.random.get_state();self.run_render();after=self.np.random.get_state()
  self.assertEqual(before[0],after[0]);self.np.testing.assert_array_equal(before[1],after[1]);self.assertEqual(before[2:],after[2:])
 def test_changed_model_or_incomplete_inventory_prevents_loading(self):
  (self.model/'onnx/vocoder.onnx').write_bytes(b'changed')
  with self.assertRaises(ConfigurationError):self.run_render()
  self.assertEqual(self.calls,[])
  expected=dict(self.expected);expected.pop('LICENSE')
  with self.assertRaises(ConfigurationError):render('Texto.',self.audio,self.model,expected,self.root/'other',runtime_factory=self.runtime)
 def test_unsupported_settings_never_fall_back(self):
  for field,value in [('voice','other'),('engine','supertonic-3'),('provider_voice_id','F4'),('model_revision','other'),('speed',True),('speed',2),('steps',8),('seed',-1),('numbers_to_words',True)]:
   audio=dict(self.audio);audio[field]=value
   with self.subTest(field=field),self.assertRaises(ConfigurationError):validate_settings(audio)
  self.assertEqual(self.calls,[])
 def test_existing_output_is_not_overwritten(self):
  first=self.run_render();original=(self.root/'render/original.wav').read_bytes()
  with self.assertRaises(ConfigurationError):self.run_render()
  self.assertEqual((self.root/'render/original.wav').read_bytes(),original)
 def test_nonfinite_or_silent_samples_are_rejected(self):
  owner=self
  for value in (0,float('nan'),float('inf')):
   class Bad(self.engine):
    def synthesize(self,*args,**kw):return owner.np.array([[value]]),None
   with self.subTest(value=value),self.assertRaises(ConfigurationError):render('Texto.',self.audio,self.model,self.expected,self.root/'invalid',runtime_factory=lambda:(self.np,Bad,{'fixture':1}))
   self.assertFalse((self.root/'invalid').exists())
 def test_model_changed_during_synthesis_is_rejected(self):
  owner=self
  class Changing(self.engine):
   def synthesize(self,*args,**kw):
    (owner.model/'onnx/vocoder.onnx').write_bytes(b'changed during generation')
    return super().synthesize(*args,**kw)
  with self.assertRaises(ConfigurationError):render('Texto.',self.audio,self.model,self.expected,self.root/'invalid',runtime_factory=lambda:(self.np,Changing,{'fixture':1}))
  self.assertFalse((self.root/'invalid').exists())
 def test_output_cannot_modify_model_directory(self):
  with self.assertRaises(ConfigurationError):render('Texto.',self.audio,self.model,self.expected,self.model/'output',runtime_factory=self.runtime)
  self.assertEqual(self.calls,[])

if __name__=='__main__':unittest.main()
