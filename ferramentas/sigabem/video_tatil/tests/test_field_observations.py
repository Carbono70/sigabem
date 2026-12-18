import copy
import tempfile
import unittest
from pathlib import Path
from mission_exchange import pack,encode,unpack,decode
from tatil.missions import MissionStore
from tests.test_missions import seed_map,prepare,evidence,photo


class FieldObservationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.store=MissionStore(root/'missions');_,self.m,_=prepare(self.store,seed_map(root/'map').geojson())
        self.e=evidence(self.m)
        self.e['answers'].update(colour='preto',cleanliness='partly_dirty',joints='irregular',interruptions='yes',tile_size_cm='30',tile_size_source='measured')
        self.e['media'].append(dict(id='video-demo',kind='video',file='media/demo.webm'))
        self.e['occurrences']=[dict(description='Tampa ao lado da faixa',category='utility_cover',media_id='video-demo',seconds=1.25,photo_ids=['photo-start','photo-end'])]
    def package(self,e):
        return pack(self.m['project_id'],'results','tactile',{'results.json':encode({'executions':[e]}),'media/inicio.png':photo(),'media/fim.png':photo(),'media/demo.webm':b'SYNTHETIC TRANSPORT FIXTURE'},module_version=2)
    def test_optional_observations_preserved_without_changing_mission(self):
        raw=self.package(self.e);before=self.store.detail('mission',self.m['id'])
        self.assertEqual(self.store.receive(raw,False)['new'],1)
        got=self.store.detail('execution',self.e['id'])
        self.assertEqual(got['evidence']['answers'],self.e['answers']);self.assertEqual(got['evidence']['occurrences'],self.e['occurrences'])
        self.assertEqual(self.store.receive(raw,False)['duplicates'],1)
        self.assertEqual(self.store.detail('mission',self.m['id']),before)
        self.assertEqual(self.m['tile_cm'],25)
    def test_photo_links_must_resolve_to_distinct_photos(self):
        for links in [['missing'],['video-demo'],['photo-start','photo-start'],'photo-start',[{}],['photo-start']*31]:
            e=copy.deepcopy(self.e);e['occurrences'][0]['photo_ids']=links
            with self.subTest(links=links),self.assertRaisesRegex(ValueError,'Fotos relacionadas'):self.store.receive(self.package(e),False)
        self.assertEqual(self.store.summary()['executions'],[])
    def test_excluded_clip_requires_removing_its_reference(self):
        e=copy.deepcopy(self.e);e['media']=[m for m in e['media'] if m['kind']!='video']
        _,files=unpack(self.package(e));files.pop('media/demo.webm')
        raw=lambda:pack(self.m['project_id'],'results','tactile',{**files,'results.json':encode({'executions':[e]})},module_version=2)
        with self.assertRaisesRegex(ValueError,'mídia inexistente'):self.store.receive(raw(),False)
        e['occurrences'][0].pop('media_id');e['occurrences'][0].pop('seconds');e['occurrences'][0]['description']+='; clipe excluído da remessa por interrupção.'
        self.assertEqual(self.store.receive(raw(),False)['new'],1)
    def test_legacy_occurrence_without_photo_links_still_valid(self):
        e=copy.deepcopy(self.e);e['occurrences'][0].pop('photo_ids');e['answers']=dict(wetness='dry')
        self.assertEqual(self.store.receive(self.package(e),False)['new'],1)

if __name__=='__main__':unittest.main()
