import copy,json,sqlite3,sys,tempfile,unittest
from contextlib import closing
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,validate,ROOT

class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'audit')
        self.path=Path(self.temp.name)/'test.sqlite3'
        self.store=Store(self.path,ROOT/'data/initial.json')
        self.initial=self.store.read()
    def tearDown(self):
        assert Path(self.temp.name).resolve().is_relative_to((ROOT/'audit').resolve())
        self.temp.cleanup()
    def test_seed_is_valid_and_identifiers_unique(self):
        d=self.initial['document'];self.assertEqual(len(d['features']),511)
        self.assertEqual(len({f['id'] for f in d['features']}),511)
        self.assertEqual(len(d['references']),3)
    def test_save_survives_reopen(self):
        d=copy.deepcopy(self.initial['document']);d['features'][0]['name']='Teste independente'
        self.store.save(d,1,'Renomear','operation-1')
        reopened=Store(self.path,ROOT/'data/initial.json');self.assertEqual(reopened.read()['document']['features'][0]['name'],'Teste independente')
        self.assertEqual(reopened.read(1)['document'],self.initial['document'])
    def test_stale_write_cannot_replace_saved_edit(self):
        d=copy.deepcopy(self.initial['document']);d['name']='Janela A';self.store.save(d,1,'A','a')
        d['name']='Janela B'
        with self.assertRaises(RuntimeError):self.store.save(d,1,'B','b')
        self.assertEqual(self.store.read()['document']['name'],'Janela A')
    def test_retry_is_idempotent(self):
        d=self.initial['document'];self.assertEqual(self.store.save(d,1,'Edição','retry')['revision'],2)
        self.assertEqual(self.store.save(d,1,'Edição','retry')['revision'],2)
        self.assertEqual(len(self.store.history()),2)
    def test_invalid_import_is_atomic(self):
        d=copy.deepcopy(self.initial['document']);d['features'][1]['id']=d['features'][0]['id']
        with self.assertRaises(ValueError):self.store.save(d,1,'Importar','bad')
        self.assertEqual(self.store.read(),self.initial)
    def test_layer_cycle_rejected(self):
        d=copy.deepcopy(self.initial['document']);d['layers'][0]['parent']=d['layers'][0]['id']
        with self.assertRaises(ValueError):validate(d)
    def test_wrong_projection_rejected(self):
        d=copy.deepcopy(self.initial['document']);d['georef']['zoom']=18
        with self.assertRaises(ValueError):validate(d)
    def test_external_reference_rejected(self):
        d=copy.deepcopy(self.initial['document']);d['references'][0]['url']='file:///external/database'
        with self.assertRaises(ValueError):validate(d)
    def test_deletion_and_restore_preserve_id(self):
        d=copy.deepcopy(self.initial['document']);f=d['features'].pop();d['trash']=[f]
        self.store.save(d,1,'Remover','delete');d['features'].append(d['trash'].pop())
        self.store.save(d,2,'Recuperar','restore');self.assertEqual(self.store.read()['document']['features'][-1]['id'],f['id'])
        self.assertEqual(self.store.read(2)['document']['trash'][0]['id'],f['id'])
    def test_database_integrity(self):
        with closing(sqlite3.connect(self.path)) as c:self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
    def test_backup_contains_verified_full_history(self):
        d=copy.deepcopy(self.initial['document']);d['name']='Versão posterior';self.store.save(d,1,'Editar','backup-test')
        path=self.store.backup()
        self.assertTrue(path.resolve().is_relative_to(self.path.parent.resolve()))
        with closing(sqlite3.connect(path)) as c:
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('SELECT COUNT(*) FROM versions').fetchone()[0],2)

if __name__=='__main__':unittest.main(verbosity=2)
