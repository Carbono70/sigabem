import copy,hashlib,io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import core,map_covers as covers,map_media

class CoverTests(unittest.TestCase):
    def fixture(self,root):
        output=io.BytesIO();Image.new('RGB',(80,40),'blue').save(output,'JPEG');raw=output.getvalue();h=hashlib.sha256(raw).hexdigest()
        row={'source_id':'cover1','source_revision':2,'media_hash':h,'name':'Capa sintética','caption':'Foto sintética para teste','credit':'Teste','license':'Teste','category':'capas','available':True,'media_url':'/media/'+h}
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as z:z.writestr('media/'+h,raw)
        payload=archive.getvalue();sha=hashlib.sha256(payload).hexdigest();(root/'sources').mkdir();(root/'sources'/(sha+'.source')).write_bytes(payload)
        p={'source':{'sha256':sha,'snapshot':{'project_id':'synthetic','cover_images':[row]}},'map_media_selection':{'photo':'previous-custom'}}
        return p,row,raw
    def test_offline_portable_cover_can_be_selected_without_changing_existing_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,row,raw=self.fixture(root);before=copy.deepcopy(p)
            with patch.object(covers,'request',side_effect=OSError('Editor indisponível')):
                self.assertTrue(covers.catalog(p,root)['items'][0]['available'])
                entry=covers.import_image(p,root,'cover1');self.assertEqual(p,before)
                again=covers.import_image(p,root,'cover1');self.assertEqual(entry,again)
            self.assertEqual(entry['source_cover']['media_hash'],row['media_hash']);self.assertEqual(entry['width'],1600)
            p['map_media_selection']={'photo':entry['id']};manifest={};files={};map_media.attach(p,manifest,files,root)
            self.assertEqual(manifest['map_media']['photo']['alt'],row['caption']);self.assertEqual(len(files),1)
            self.assertEqual((root/'map-cover-originals'/row['media_hash']).read_bytes(),raw)
    def test_live_catalog_refresh_is_scoped_to_matching_project_and_hash_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,row,raw=self.fixture(root);result={'contract_version':'sigabem.cover-images/1','project_id':'synthetic','items':[row]};calls=[]
            def request(path,body=None,token=None,**kwargs):
                calls.append((path,body,token))
                if path=='/api/state':return json.dumps({'project':{'id':'synthetic'},'token':'test'}).encode()
                if path.startswith('/media/'):self.assertEqual(path,'/media/'+row['media_hash']);return raw
                return json.dumps(result).encode()
            with patch.object(covers,'request',side_effect=request):
                covers.catalog(p,root,refresh=True);self.assertIn(('/api/media-repository/covers/scan',{'expected_project_id':'synthetic'},'test'),calls)
                row['media_url']='https://example.org/not-used';self.assertEqual(covers.image(p,root,'cover1')[1],raw)
    def test_wrong_project_never_scans_or_imports_live_cover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,row,_=self.fixture(root);p['source']['snapshot']['cover_images']=[]
            with patch.object(covers,'request',return_value=json.dumps({'contract_version':'sigabem.cover-images/1','project_id':'another','items':[row]}).encode()) as req:
                self.assertEqual(covers.catalog(p,root,refresh=True)['items'],[]);self.assertEqual(req.call_count,1)
                with self.assertRaises(ValueError):covers.import_image(p,root,'cover1')
    def test_corrupt_original_and_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,row,_=self.fixture(root);(root/'map-cover-originals').mkdir();(root/'map-cover-originals'/row['media_hash']).write_bytes(b'changed')
            with patch.object(covers,'request',side_effect=OSError('offline')):
                with self.assertRaisesRegex(ValueError,'corrompida'):covers.import_image(p,root,'cover1')
                p['source']['snapshot']['cover_images'][0]['media_hash']='../escape'
                self.assertEqual(covers.catalog(p,root)['items'],[])

if __name__=='__main__':unittest.main()
