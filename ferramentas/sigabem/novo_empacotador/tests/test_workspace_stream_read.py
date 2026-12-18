import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import novo_empacotador.workspace as workspace
from novo_empacotador.config import ConfigurationError,digest

class WorkspaceStreamingRead(unittest.TestCase):
    def test_large_read_and_catalogue_preserve_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=workspace.Workspace(tmp);key='a'*32
            value={'key':key,'id':'test-map','revision':1,'name':'Mapa 🧭','sha256':digest({'x':1}),'snapshot':{'text':'orientação ágil 🧭'*1000}}
            w._write('maps',key,value)
            with patch.object(workspace,'JSON_STREAM_THRESHOLD',1),patch.object(workspace,'load_json_stream',wraps=workspace.load_json_stream) as reader:
                self.assertEqual(w.read('maps',key),value)
                self.assertEqual(reader.call_count,1)
                self.assertEqual(len(w.catalogue(kinds=('maps',))['maps']),1)
                self.assertEqual(reader.call_count,2)
            self.assertEqual(w.read('maps',key),value)
            self.assertEqual(json.loads(w._path('maps',key).read_text(encoding='utf-8')),value)

    def test_missing_version_and_bad_identity_are_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=workspace.Workspace(tmp)
            with self.assertRaisesRegex(ConfigurationError,'Versão não encontrada'):w.read('maps','a'*32)
            with self.assertRaises(ConfigurationError):w.read('maps','../escape')

if __name__=='__main__':unittest.main()
