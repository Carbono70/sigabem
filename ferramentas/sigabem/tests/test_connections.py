import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server import Store,uid
class ConnectionsPersistence(unittest.TestCase):
 def test_transactions_undo_redo_and_associations(self):
  fixture=json.loads(subprocess.check_output(['node','tests/test_connections.cjs','--fixture'],cwd=ROOT,encoding='utf-8'))
  for name,plan in fixture['plans'].items():
   with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
    s=Store(Path(tmp));s.operate({'id':uid(),'changes':fixture['entities']})
    original={e['id']:e for e in s.state()['entities']}
    changes=[{**e,'expected_rev':original[e['id']]['rev']} for e in plan]
    if not changes:continue
    op=s.operate({'id':uid(),'changes':changes})
    saved={e['id']:e for e in Store(s.root).state()['entities']}
    if name in ['hard','smooth']:
     self.assertNotIn('b',saved);self.assertEqual(saved['label']['data']['feature_id'],'a');self.assertEqual(saved['rel']['data']['from'],'a')
    undone=s.undo({'operation_id':op['operation_id'],'ack_validated':True})
    restored={e['id']:e for e in s.state()['entities']}
    for id in ['a','b','n','label','rel']:self.assertEqual(original[id]['data'],restored[id]['data'])
    s.undo({'operation_id':undone['operation_id'],'ack_validated':True})
    redone={e['id']:e for e in s.state()['entities']}
    for id in saved:self.assertEqual(saved[id]['data'],redone[id]['data'])
if __name__=='__main__':unittest.main()
