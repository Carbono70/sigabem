import importlib.util,json,sys,tempfile,unittest
from pathlib import Path

BASE=Path(__file__).resolve().parent
EDITOR=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(EDITOR))
path=Path(sys.argv.pop(1)) if len(sys.argv)>1 and sys.argv[1].endswith('.py') else EDITOR/'server.py'
spec=importlib.util.spec_from_file_location('editor_state_under_test',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class MapStateLoading(unittest.TestCase):
    def test_map_load_excludes_only_repository_and_preserves_database_and_full_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=module.Store(Path(tmp))
            changes=[
                {'id':'repository-test','kind':'source','data':{'type':'media_repository','visual':{'large_details':'x'*1000000}}},
                {'id':'map-source','kind':'source','data':{'type':'field_route_report','text':'Orientação preservada'}},
                {'id':'map-photo','kind':'photo','layer_id':'poi-fotos','data':{'geometry':{'type':'Point','coordinates':[-43.13,-22.9]},'caption':'Foto do mapa preservada'}},
            ]
            store.operate({'id':'seed-memory-regression','changes':changes})
            full=store.state();before=module.dumps(full)
            compact=store.state(include_repository=False)
            self.assertNotIn('repository-test',{e['id'] for e in compact['entities']})
            self.assertTrue({'map-source','map-photo'} <= {e['id'] for e in compact['entities']})
            self.assertEqual(full['project'],compact['project'])
            self.assertLess(len(module.dumps(compact)),len(before)/10)
            self.assertEqual(module.dumps(store.state()),before)
            self.assertIn('repository-test',{e['id'] for e in store.state(True)['entities']})

    def test_trash_flag_remains_independent_of_repository_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=module.Store(Path(tmp))
            store.operate({'id':'seed-trash','changes':[{'id':'hidden','kind':'source','data':{},'deleted':True}]})
            self.assertNotIn('hidden',{e['id'] for e in store.state(include_repository=False)['entities']})
            self.assertIn('hidden',{e['id'] for e in store.state(True,include_repository=False)['entities']})

if __name__=='__main__':unittest.main()
