import copy,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import audio_queue,core
class QueueTests(unittest.TestCase):
 def test_deduplicates_and_preserves_review(self):
  p=core.new_project();p['routes']=[]
  model={'fingerprint':'test'};spec=core.audio_spec(p,'Texto',model);key=core.digest(core.encoded(spec))
  record={'key':key,'sha256':'hash','spec':spec,'reviewed':False}
  p['audio']['one']={**record,'reviewed':True}
  class Workspace:
   lock=threading.RLock();writes=0
   def read(self,pid):return p
   def write(self,value):self.writes+=1
  with tempfile.TemporaryDirectory() as d:
   w=Workspace();w.root=Path(d);job={'done':0,'results':[]}
   with patch('core.texts',return_value=[{'id':'one','text':'Texto'},{'id':'two','text':'Texto'}]),patch('voice.model_info',return_value=model),patch('voice.generate',return_value=record) as synth:
    audio_queue.run(w,copy.deepcopy(p),{'all_pending':True},job)
   self.assertEqual(synth.call_count,1);self.assertEqual(w.writes,1)
   self.assertTrue(p['audio']['one']['reviewed']);self.assertFalse(p['audio']['two']['reviewed'])
   self.assertEqual(job['saved'],2)
