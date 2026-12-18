"""Versioned rule edits preserve comments and unrelated TOML data."""
import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.workspace import Workspace
from novo_empacotador.config import ConfigurationError
from test_actions import fixture_toml
from test_scripting import editorial_config

class EditorialConfigurationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.w=Workspace(Path(self.tmp.name));self.base=self.w.import_configuration(fixture_toml(editorial_config()))
 def tearDown(self):self.w.consumer_tests.close();self.tmp.cleanup()
 def test_rules_and_reminders_are_versioned_without_changing_unrelated_settings(self):
  rules=copy.deepcopy(self.base['document']['editorial']['rules']);rules[0].update(priority=37,enabled=False,variants=['Aviso fictício alternativo.'])
  revised=self.w.revise_configuration(self.base['key'],{'editorial.rules':rules,'editorial.confirmation_reminder.frequency':'first_checkpoint','editorial.farewell':['Até a próxima.']},'Revisão fictícia do catálogo')
  self.assertEqual(revised['document']['editorial']['rules'],rules);self.assertEqual(revised['document']['editorial']['confirmation_reminder']['frequency'],'first_checkpoint')
  self.assertEqual(revised['document']['recommendation'],self.base['document']['recommendation']);self.assertEqual(revised['document']['sections'],self.base['document']['sections'])
  self.assertEqual(self.w.configuration(self.base['key'])[0]['toml'],self.base['toml'])
  again=self.w.revise_configuration(revised['key'],{'editorial.rules':rules},'Conferir forma inline')
  self.assertEqual(again['document']['editorial']['rules'],rules)
 def test_invalid_rule_never_creates_a_revision(self):
  rules=copy.deepcopy(self.base['document']['editorial']['rules']);rules[0]['condition']='invented_condition'
  with self.assertRaises(ConfigurationError):self.w.revise_configuration(self.base['key'],{'editorial.rules':rules},'Inválido')
  self.assertEqual(len(self.w.catalogue()['configurations']),1)

if __name__=='__main__':unittest.main()
