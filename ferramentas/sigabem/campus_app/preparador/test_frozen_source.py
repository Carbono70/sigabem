import json,unittest,zipfile,io
from frozen_source import portable

class FrozenSourceTests(unittest.TestCase):
    def test_envelope_preserves_records_and_feature_attributes(self):
        record={'id':'source-one','kind':'source','data':{'value':'retained'}}
        feature={'id':'point-one','geometry':{'type':'Point','coordinates':[0,0]},'properties':{'name':'Test','_gragoata':{'kind':'feature','rev':3}}}
        original={'type':'FeatureCollection','gragoata':{'project':{'id':'p','revision':7},'records':[record],'layers':[{'id':'one'}],'cover_images':[]},'features':[feature]}
        with zipfile.ZipFile(io.BytesIO(portable(json.dumps(original).encode()))) as z:
            records=json.loads(z.read('records.json'));manifest=json.loads(z.read('manifest.json'))
            self.assertEqual(records[0],record)
            self.assertEqual(records[1],{'id':'point-one','kind':'feature','rev':3,'data':{'name':'Test','geometry':feature['geometry']}})
            self.assertEqual(manifest['project']['revision'],7)
            ext=json.loads(z.read('geojson-extension.json'))
            self.assertEqual(ext['layers'],original['gragoata']['layers'])
            self.assertNotIn('records',ext)
    def test_rejects_non_editor_input(self):
        with self.assertRaises(ValueError):portable(b'{}')
