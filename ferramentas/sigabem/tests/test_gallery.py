from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,Problem
from media_repository import Repository
from gallery_service import Gallery
from gallery_classifier import detect,merge_references,catalogue,timed_mentions
from gallery_import import import_zip

class GalleryTest(unittest.TestCase):
    def test_word_timing_excludes_intro_and_keeps_repeated_mentions(self):
        segment={'start':0,'end':20,'words':[{'word':w,'start':i,'end':i+.5} for i,w in enumerate(['Estamos','no','Bloco','P','e','depois','Bloco','P'])]}
        self.assertEqual(timed_mentions(segment,'Bloco P'),[(2,3.5,'word'),(6,7.5,'word')])

    def test_generic_repeated_names_do_not_identify_every_map_object(self):
        state={'entities':[{'id':id,'kind':'feature','layer_id':'points','deleted':False,'data':{'type':'point','name':'Rampa','geometry':{'type':'Point','coordinates':[0,0]}}} for id in ('ramp-a','ramp-b')]}
        item={'id':'video','data':{'kind':'video','transcript':'Estou na rampa','transcription':{'transcript':'Estou na rampa','segments':[{'text':'Estou na rampa','start':1,'end':3}]}}}
        self.assertEqual(detect(item,state),[])
        state['entities'].append({'id':'gallery/classifier/audio-v1','kind':'source','deleted':False,'data':{'type':'gallery_classifier','enabled':True,'aliases':[{'target_id':'ramp-a','phrase':'rampa','enabled':True}],'feedback':{},'disabled_targets':[]}})
        refs=detect(item,state);self.assertEqual(len(refs),1);self.assertEqual(refs[0]['target_id'],'ramp-a');self.assertEqual(refs[0]['origin'],'learned')

    def test_gps_context_is_not_a_fabricated_audio_mention(self):
        with tempfile.TemporaryDirectory() as tmp:
            store,g=self.seed(tmp)
            item={'id':'gps-photo','data':{'kind':'photo','geometry':{'type':'Point','coordinates':[.5,.25]},'transcript':''}}
            refs=detect(item,store.state());ref=next(r for r in refs if r['target_id']=='building')
            self.assertEqual(ref['origin'],'georeference');self.assertIsNone(ref['start_s']);self.assertEqual(ref['distance_m'],0)

    def test_pause_and_cancel_do_not_erase_results_or_lose_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            store,g=self.seed(tmp)
            job={'id':'test','status':'running','action':'classify','done':0,'total':1,'message':'test','errors':[]}
            g.write_job(job);g.cancel({'id':'test'});g.write_job(job)
            self.assertTrue(g.cancelled(job))
            g.classifier({'expected_rev':0,'enabled':False})
            with self.assertRaises(Problem):g.start({'action':'classify'})

    def seed(self,tmp):
        store=Store(Path(tmp)/'editor');repo=Repository(store)
        store.operate({'id':'seed','changes':[{'id':'place','kind':'source','layer_id':None,'data':{'type':'test-place','name':'Bloco P'}}]})
        # Use a real feature as the map-derived target without requiring locality migration.
        store.operate({'id':'target','changes':[{'id':'building','kind':'feature','layer_id':'edificacoes-contornos','data':{'type':'polygon','name':'Bloco P','geometry':{'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,0]]]}}}]})
        (repo.root/'videos/entrada/test.mp4').write_bytes(b'example-video');repo.scan()
        return store,Gallery(store)

    def test_repeated_mentions_and_manual_learning(self):
        with tempfile.TemporaryDirectory() as tmp:
            store,g=self.seed(tmp);item=g.repository.list()['items'][0]
            result={'status':'transcribed','transcript':'Bloco P. Bloco P.','segments':[{'text':'Bloco P.','start':1,'end':3,'words':[{'word':'Bloco','start':1.2,'end':1.6},{'word':'P','start':1.6,'end':2}]},{'text':'Bloco P.','start':10,'end':12}]}
            g.repository.apply_transcription({'id':item['id'],'expected_rev':item['rev']},result);g.index_item(item['id'])
            item=g.repository.list()['items'][0];refs=item['data']['references'];self.assertEqual(len(refs),2);self.assertEqual(refs[0]['start_s'],1.2)
            g.reference({'media_id':item['id'],'expected_rev':item['rev'],'reference_id':refs[0]['id'],'action':'reject'})
            g.index_item(item['id']);item=g.repository.list()['items'][0];self.assertEqual(next(r for r in item['data']['references'] if r['id']==refs[0]['id'])['status'],'rejected')
            g.reference({'media_id':item['id'],'expected_rev':item['rev'],'target_id':'building','action':'save','start_s':20,'quote':'Estamos no prédio azul','learn_phrase':'prédio azul'})
            status=g.status();self.assertTrue(any(a['phrase']=='prédio azul' for a in status['classifier']['aliases']))
            item=g.repository.list()['items'][0];probe={'id':'new-video','data':{'transcript':'prédio azul','transcription':{'transcript':'prédio azul','segments':[{'text':'prédio azul','start':4,'end':7}]}}}
            self.assertEqual(detect(probe,store.state())[0]['target_id'],'building')
            with self.assertRaises(Problem):g.reference({'media_id':item['id'],'expected_rev':0,'target_id':'building','action':'save'})
            self.assertFalse(any(e['kind']=='photo' for e in store.state()['entities']))

    def test_zip_sorts_verifies_and_deletes_only_after_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);inbox=root/'fotos/entrada';inbox.mkdir(parents=True);z=inbox/'batch.zip'
            with zipfile.ZipFile(z,'w') as out:
                out.writestr('Fotos/a.jpg',b'photo');out.writestr('Videos/a.mp4',b'video');out.writestr('notas.txt',b'notes')
            report=import_zip(z,root);self.assertFalse(z.exists());self.assertEqual(len(report['files']),3)
            for item in report['files']:self.assertTrue(Path(item['path']).is_file())
            self.assertIn('/videos/entrada/',report['files'][1]['path'].replace('\\','/'))
            bad=inbox/'bad.zip'
            with zipfile.ZipFile(bad,'w') as out:out.writestr('../escape.jpg',b'bad')
            with self.assertRaises(ValueError):import_zip(bad,root)
            self.assertTrue(bad.exists());self.assertFalse((root.parent/'escape.jpg').exists())

if __name__=='__main__':unittest.main()
