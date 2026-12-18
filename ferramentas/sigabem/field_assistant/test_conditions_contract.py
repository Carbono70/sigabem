"""Optional collection supplement: real receiver, temporary stores only."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'video_tatil'))
from mission_exchange import pack,unpack,encode,decode,uid
from tatil.missions import MissionStore

class ConditionsContract(unittest.TestCase):
    def test_invalid_photo_references_preserve_valid_return(self):
        folder=ROOT/'field_assistant'
        raw=(folder/'results-20261106/result-01.zip').read_bytes()
        manifest,files=unpack(raw)
        original=decode(files['results.json'])
        e=original['executions'][0]
        photo=e['occurrences'][0]['photo_ids'][0]
        video=e['occurrences'][0]['media_id']
        with tempfile.TemporaryDirectory() as temp:
            store=MissionStore(Path(temp))
            store.import_bundle((folder/'fixtures-20261106/missions-20-v2.zip').read_bytes(),False)
            self.assertEqual(store.receive(raw,False)['new'],1)
            for refs in ([photo,photo],['nonexistent'],[video],list(range(31))):
                with self.subTest(refs=refs):
                    data=copy.deepcopy(original)
                    data['executions'][0]['occurrences'][0]['photo_ids']=refs
                    bad=pack(manifest['project_id'],'results','tactile',{**files,'results.json':encode(data)},module_version=2)
                    with self.assertRaises(ValueError):store.receive(bad,False)
                    self.assertEqual(store.receive(raw,False)['duplicates'],1)
            saved=store.detail('execution',e['id'])['evidence']
            self.assertEqual(saved['answers']['tile_size_source'],'reported')
            self.assertEqual(saved['occurrences'],e['occurrences'])

if __name__=='__main__':unittest.main(verbosity=2)
