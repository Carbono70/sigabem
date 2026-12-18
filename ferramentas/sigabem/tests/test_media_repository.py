import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, Problem
from media_repository import Repository

class RepositoryTest(unittest.TestCase):
    def test_membership_preservation_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'editor'); repo = Repository(store)
            media = store.save_media(b'example-photo', 'campo.jpg', 'image/jpeg')
            data = {'geometry': {'type':'Point','coordinates':[-43.13,-22.89]}, 'media_hash': media['hash'], 'direction_deg': 42, 'caption':'Original'}
            store.operate({'id':'seed', 'changes':[{'id':'original','kind':'photo','layer_id':'fotos-campo','data':data}]})
            before = copy.deepcopy(next(e for e in store.state()['entities'] if e['id']=='original'))
            result = repo.scan()
            self.assertEqual(next(e for e in store.state()['entities'] if e['id']=='original'), before)
            self.assertTrue(result['items'][0]['map'])
            self.assertEqual(repo.scan()['imported'], 0)
            item = result['items'][0]
            removed = repo.save({'id':item['id'], 'expected_rev':item['rev'], 'map':False})['items'][0]
            self.assertFalse(removed['map']); self.assertTrue((store.media / media['hash']).exists())
            restored = repo.save({'id':item['id'], 'expected_rev':removed['rev'], 'map':True})['items'][0]
            self.assertTrue(restored['map'])
            self.assertEqual(restored['photo_ids'], ['original'])
            with self.assertRaises(Problem): repo.save({'id':item['id'], 'expected_rev':item['rev'], 'map':False})

    def test_new_media_default_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repository(Store(Path(tmp) / 'editor'))
            (repo.root/'fotos/mapa/new.jpg').write_bytes(b'photo')
            (repo.root/'videos/entrada/filme.mp4').write_bytes(b'video')
            (repo.root/'videos/entrada/filme.mp4.txt').write_text('Estamos no Bloco A', encoding='utf-8')
            repo.store.operate({'id':'place', 'changes':[{'id':'area','kind':'feature','layer_id':'edificacoes-contornos','data':{'name':'Bloco A','type':'polygon','geometry':{'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,0]]]}}}]})
            result = repo.scan(); self.assertEqual(result['imported'], 2)
            self.assertTrue(all(not e['map'] for e in result['items']))
            video = next(e for e in result['items'] if e['data']['kind']=='video')
            self.assertIn('áudio', video['data']['suggestions'][0]['evidence'])
            photo = next(e for e in result['items'] if e['data']['kind']=='photo')
            with self.assertRaises(Problem): repo.save({'id':photo['id'],'expected_rev':photo['rev'],'map':True})
            saved = repo.save({'id':photo['id'],'expected_rev':photo['rev'],'map':True,'data':{'geometry':{'type':'Point','coordinates':[0,0]},'direction_deg':0}})
            self.assertTrue(next(e for e in saved['items'] if e['id']==photo['id'])['map'])
            with self.assertRaises(Problem): repo.save({'id':video['id'],'expected_rev':video['rev'],'map':True})

    def test_covers_without_georeference_are_exported_and_not_map_photos(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'editor');repo=Repository(store)
            (repo.root/'fotos/capas/capa.png').write_bytes(b'cover-test')
            (repo.root/'fotos/entrada/outside.jpg').write_bytes(b'outside-test')
            result=repo.scan(covers_only=True);self.assertEqual(result['imported'],1)
            self.assertFalse(result['items'][0]['map']);self.assertEqual(result['items'][0]['data']['categories'],['capas'])
            self.assertEqual(len(repo.covers()['items']),1);self.assertTrue(repo.covers()['items'][0]['available'])
            self.assertEqual(len(store.geojson()['gragoata']['cover_images']),1)
            self.assertFalse(any(e['kind']=='photo' for e in store.state()['entities']))
            rev=store.state()['project']['revision'];repo.covers();repo.scan(covers_only=True);self.assertEqual(store.state()['project']['revision'],rev)

    def test_copying_existing_media_to_covers_adds_category_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Repository(Store(Path(tmp)/'editor'))
            (repo.root/'fotos/entrada/ordinary.jpg').write_bytes(b'one-file');repo.scan()
            (repo.root/'fotos/capas/cover.jpg').write_bytes(b'one-file');repo.scan(covers_only=True)
            self.assertEqual(len(repo.list()['items']),1);self.assertEqual(len(repo.covers()['items']),1)
            item=repo.list()['items'][0]
            with self.assertRaises(Problem):repo.save({'id':item['id'],'expected_rev':item['rev'],'data':{'categories':['invalid']}})

    def test_covers_scan_rejects_other_map_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=Repository(Store(Path(tmp)/'editor'));(repo.root/'fotos/capas/a.jpg').write_bytes(b'cover')
            rev=repo.store.state()['project']['revision']
            with self.assertRaises(Problem):repo.scan(covers_only=True,expected_project_id='other-map')
            self.assertEqual(repo.store.state()['project']['revision'],rev);self.assertEqual(repo.covers()['items'],[])

if __name__ == '__main__': unittest.main()
