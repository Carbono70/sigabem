import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Store,uid,Problem

class RampFollowPersistence(unittest.TestCase):
    def test_atomic_undo_redo_and_conflict(self):
        f=json.loads(subprocess.check_output(['node','tests/test_ramp_follow.cjs','--fixture'],cwd=ROOT,encoding='utf-8'))
        with tempfile.TemporaryDirectory() as temp:
            s=Store(Path(temp))
            s.operate({'id':uid(),'changes':[f['layer'],*f['initial']]})
            before={e['id']:e for e in s.state()['entities']}
            op=s.operate({'id':uid(),'changes':f['changes']})
            after={e['id']:e for e in Store(s.root).state()['entities']}
            for c in f['changes']:self.assertEqual(after[c['id']]['data'],c['data'])
            undo=s.undo({'operation_id':op['operation_id']})
            restored={e['id']:e for e in s.state()['entities']}
            for id in ['cross','a','b']:self.assertEqual(restored[id]['data'],before[id]['data'])
            s.undo({'operation_id':undo['operation_id']})
            redone={e['id']:e for e in s.state()['entities']}
            for id in ['cross','a','b']:self.assertEqual(redone[id]['data'],after[id]['data'])
            with self.assertRaises(Problem):s.operate({'id':uid(),'changes':f['changes']})
            unchanged={e['id']:e for e in s.state()['entities']}
            for id in ['cross','a','b']:self.assertEqual(unchanged[id],redone[id])

if __name__=='__main__':unittest.main()
