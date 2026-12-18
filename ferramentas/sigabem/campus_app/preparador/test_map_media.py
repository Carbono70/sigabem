import copy,io,json,tempfile,unittest,zipfile
from pathlib import Path
from PIL import Image
import map_media,core
import test_preparador

class MediaTests(unittest.TestCase):
    def raw(self):
        out=io.BytesIO();Image.new('RGB',(60,20),'blue').save(out,'JPEG',exif=Image.Exif());return out.getvalue()
    def test_normalization_repeat_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);entries={}
            for kind in ['icon','photo']:
                e=map_media.add(root,kind,self.raw(),{'alt':'Teste','credit':'Sintético'})
                self.assertEqual(e,map_media.add(root,kind,self.raw(),{'alt':'Teste','credit':'Sintético'}));entries[kind]=e['id']
                with Image.open(root/'map-media'/e['filename']) as im:self.assertFalse(im.getexif());self.assertEqual(im.size,map_media.SPECS[kind][:2])
            p={'map_media_selection':entries};before=copy.deepcopy(p);m={};files={};map_media.attach(p,m,files,root)
            self.assertEqual(p,before);self.assertEqual(len(files),2);self.assertEqual(m['map_media']['schema_version'],1)
            e=map_media.get(root,entries['photo']);(root/'map-media'/e['filename']).write_bytes(b'changed')
            with self.assertRaises(ValueError):map_media.attach(p,{}, {},root)
    def test_invalid_inputs_and_optional(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m={};files={};map_media.attach({},m,files,root);self.assertEqual(m,{})
            for kind,data,meta in [('icon',self.raw(),{}),('bad',self.raw(),{'alt':'x'}),('photo',b'x'*(10*1024*1024+1),{'alt':'x'})]:
                with self.assertRaises(ValueError):map_media.add(root,kind,data,meta)
            with self.assertRaises(ValueError):map_media.get(root,'../escape')
    def test_export_real_importer_with_synthetic_audio(self):
        fixture=test_preparador.PreparationTests();fixture.setUp()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture.complete(root)
            icon=map_media.add(root,'icon',self.raw(),{'alt':'Ícone sintético'})
            photo=map_media.add(root,'photo',self.raw(),{'alt':'Foto sintética'})
            fixture.p['map_media_selection']={'icon':icon['id'],'photo':photo['id']}
            result=core.export_package(fixture.p,root,fixture.model)
            self.assertTrue(result['app_validation']['ok'])
            with zipfile.ZipFile(root/'exports'/result['filename']) as z:
                m=json.loads(z.read('manifest.json'));self.assertEqual(m['map_media']['photo']['width'],1600)
                for kind in ['icon','photo']:
                    item=m['map_media'][kind];self.assertEqual(core.digest(z.read(item['path'])),item['sha256'])

if __name__=='__main__':unittest.main()
