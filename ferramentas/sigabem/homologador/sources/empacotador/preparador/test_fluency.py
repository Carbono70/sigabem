import copy,json,unittest
import test_preparador
import fluency,editorial
class FluencyTests(unittest.TestCase):
 def setUp(self):
  fixture=test_preparador.PreparationTests();fixture.setUp();self.p=fixture.p;self.r=fixture.r
 def response(self):
  return {'route_id':self.r['id'],'base_hash':fluency.fingerprint(self.r),'sections':[{'id':s['id'],'text':s['text']} for s in self.r['sections']]}
 def test_import_stale_reordered_and_missing_reference(self):
  d=self.response();d['base_hash']='old'
  with self.assertRaises(ValueError):fluency.import_ai(self.r,json.dumps(d))
  d=self.response();d['sections'].reverse()
  with self.assertRaises(ValueError):fluency.import_ai(self.r,json.dumps(d))
  d=self.response();d['sections'][0]['text']='Siga.'
  with self.assertRaises(ValueError):fluency.import_ai(self.r,json.dumps(d))
 def test_apply_archives_and_invalidates_only_changed_audio(self):
  d=self.response();s=self.r['sections'][0];d['sections'][0]['text']='Orientação: '+s['text']
  self.p['audio']={x['id']:{'reviewed':True} for x in self.r['sections']}
  proposal=fluency.import_ai(self.r,json.dumps(d));before=copy.deepcopy(self.p)
  with self.assertRaises(ValueError):fluency.apply(self.p,self.r,proposal)
  self.assertEqual(before,self.p)
  fluency.apply(self.p,self.r,proposal,True)
  self.assertFalse(self.p['audio'][s['id']]['reviewed'])
  self.assertTrue(all(a['reviewed'] for k,a in self.p['audio'].items() if k!=s['id']))
  self.assertFalse(self.r['ready']);self.assertEqual(self.p['editorial_archive'][-1]['status'],'before_fluency')
 def test_events_preserve_custom_and_segment_partition(self):
  self.r['sections'][0]['text']='Meu texto personalizado.'
  proposal=fluency.local(self.p,self.r)
  self.assertIn(self.r['sections'][0]['id'],proposal['preserved'])
  self.assertTrue(all(s.get('events') for s in self.r['sections']))
  self.assertEqual([i for s in self.r['sections'] for i in s['segment_ids']],self.r['segment_ids'])
  self.assertTrue(all('Continue em frente. Continue em frente.' not in s['text'] for s in self.r['sections']))
