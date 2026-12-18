import copy,unittest
import core,navigation_texts as nt,editorial
from test_navigation_texts import NavigationTextsTests as Fixture
class TraversalTests(unittest.TestCase):
 def test_count_and_legacy(self):
  f=Fixture();f.setUp();p,r=f.p,f.r;e=f.composed();r['sections']=[{},{}]
  self.assertEqual(nt.effective_text(p,e),e['text'])
  e['include_section_count']=True;r['include_section_count']=True;before=copy.deepcopy(e)
  exported=nt.export_entry(p,e)
  self.assertTrue(exported['text'].startswith('Este trajeto tem 2 trechos. '))
  self.assertEqual(exported['text_hash'],nt.hash_text(exported['text']))
  self.assertEqual(nt.texts(p)[0]['text'],exported['text'])
  self.assertEqual(e,before)
  r['sections']=[{}]
  self.assertTrue(nt.effective_text(p,e).startswith('Este trajeto tem 1 trecho. '))
  self.assertNotEqual(nt.export_entry(p,e)['text_hash'],exported['text_hash'])
  self.assertTrue(core.route_overview(r).startswith('Este trajeto tem 1 trecho. '))
  r['sections']=[]
  self.assertEqual(nt.effective_text(p,e),e['text'])
  self.assertEqual(core.route_overview(r),r['overview'])
 def test_checkpoint_preserved_without_redundant_prompt(self):
  f=Fixture();f.setUp();p,r=f.p,f.r;editorial.suggest(p,r,replace=True)
  for text in [s['text'] for s in r['sections']]+[i['text'] for i in r['instructions'].values()]:
   for phrase in editorial.DEFAULT['confirmations']+[editorial.DEFAULT['arrival']]:self.assertNotIn(phrase,text)
  self.assertTrue(any(i['confirmable'] for i in r['instructions'].values()))
