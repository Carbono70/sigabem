import copy,sys,tempfile,unittest,json,io,zipfile
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from map_metadata import resolved,TEMPLATE
from server import Store,uid

class Metadata(unittest.TestCase):
    def state(self):return {'project':{'revision':2466},'entities':[{'id':'meta','kind':'source','rev':1,'data':{'type':'map_metadata','schema_version':1,'name':'Mapa','location':'Campus','description_mode':'template','description_template':TEMPLATE,'description':''}}]}
    def test_sao_paulo_date_and_snapshot_revision(self):
        d=resolved(self.state(),datetime(2026,11,15,1,tzinfo=timezone.utc))['data']
        self.assertEqual(d['date_ddmmaa'],'141126');self.assertIn('versão141126.2466',d['description'])
    def test_projection_does_not_mutate_authority(self):
        s=self.state();before=copy.deepcopy(s);resolved(s);self.assertEqual(s,before)
    def test_custom_text_is_literal(self):
        s=self.state();s['entities'][0]['data'].update(description_mode='custom',description='Minha descrição {map_revision}')
        self.assertEqual(resolved(s)['data']['description'],'Minha descrição {map_revision}')
    def test_absent_metadata_remains_absent(self):self.assertIsNone(resolved({'project':{'revision':1},'entities':[]}))
    def test_export_and_portable_resolve_without_new_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));d=self.state()['entities'][0]['data'];store.operate({'id':uid(),'changes':[{'id':'meta','kind':'source','expected_rev':0,'data':d}]})
            before=store.state();g=store.geojson();self.assertEqual(g['gragoata']['map_metadata']['data']['map_revision'],before['project']['revision'])
            raw=next(e for e in g['gragoata']['records'] if e['id']=='meta');self.assertEqual(raw['data']['description'],'')
            with zipfile.ZipFile(io.BytesIO(store.portable(False))) as z:
                m=json.loads(z.read('manifest.json'));self.assertEqual(m['map_metadata']['data']['map_revision'],m['project']['revision'])
            self.assertEqual(store.state()['project']['revision'],before['project']['revision'])

if __name__=='__main__':unittest.main()
