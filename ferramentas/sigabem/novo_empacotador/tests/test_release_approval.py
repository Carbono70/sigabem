import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError
from novo_empacotador.release_approval import compose,CHECKS

class ReleaseApprovalTests(unittest.TestCase):
 def setUp(self):
  self.release={'key':'a'*64,'sha256':'b'*64,'release':{'archive_sha256':'c'*64}}
  self.check={'key':'d'*64,'sha256':'e'*64,'check':{'release_key':'a'*64,'release_sha256':'b'*64,'passed':True}}
  self.checks={key:True for key in CHECKS}
 def save(self,**changes):
  args=dict(release=self.release,check=self.check,previous=None,status='approved',checks=self.checks,evidence=['Registro de teste fictício'],actor='Revisor fictício',reason='Ensaio de contrato',created_at='2026-11-22T12:00:00Z');args.update(changes)
  return compose(**args)
 def test_explicit_acceptance_is_pinned_and_revocable_without_publication(self):
  first=self.save();self.assertFalse(first['approval']['publication_performed']);self.assertEqual(first['approval']['archive_sha256'],'c'*64)
  second=self.save(previous=first,status='revoked',checks={key:False for key in CHECKS})
  self.assertEqual(second['revision'],2);self.assertEqual(second['approval']['parent_sha256'],first['sha256'])
 def test_each_human_check_is_required_and_has_no_implicit_default(self):
  for key in CHECKS:
   values=dict(self.checks);values[key]=False
   with self.assertRaises(ConfigurationError):self.save(checks=values)
   values.pop(key)
   with self.assertRaises(ConfigurationError):self.save(checks=values)
  with self.assertRaises(ConfigurationError):self.save(evidence=[])
 def test_failed_or_foreign_automatic_check_never_grants_approval(self):
  for mutate in (lambda c:c['check'].update(passed=False),lambda c:c['check'].update(release_key='f'*64),lambda c:c['check'].update(release_sha256='f'*64)):
   check=copy.deepcopy(self.check);mutate(check)
   with self.assertRaises(ConfigurationError):self.save(check=check)

if __name__=='__main__':unittest.main()
