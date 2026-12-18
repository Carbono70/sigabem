"""Exercise actual frontend edit plans through the authoritative SQLite store."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Store, uid


class RouteEditingPersistence(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.s=Store(Path(self.temp.name))
        self.fixture=json.loads(subprocess.check_output(['node',str(ROOT/'tests/test_route_editing.cjs'),'--fixture'],cwd=ROOT,encoding='utf-8'))
        self.initial=self.prepare(self.fixture['entities'],0)
        self.s.operate({'id':uid(),'changes':self.initial,'ack_validated':True})
        self.initial=[self.records()[e['id']] for e in self.initial]

    def tearDown(self):
        self.temp.cleanup()

    def prepare(self,records,rev):
        result=copy.deepcopy(records)
        for e in result:
            e['layer_id']='rotas'
            e['expected_rev']=rev
        return result

    def records(self):
        return {e['id']:e for e in self.s.state()['entities']}

    def check_links(self,records):
        self.assertEqual(records['r']['data']['geometry']['coordinates'][0],records['n']['data']['coordinate'])
        self.assertEqual(records['neighbor']['data']['geometry']['coordinates'][-1],records['n']['data']['coordinate'])

    def test_endpoint_atomic_history_export(self):
        op=self.s.operate({'id':uid(),'changes':self.prepare(self.fixture['changes'],1),'ack_validated':True})
        saved=self.records();self.check_links(saved)
        exported={f['id']:f for f in self.s.geojson()['features']}
        self.assertEqual(exported['r']['geometry'],saved['r']['data']['geometry'])
        self.assertEqual(exported['r']['properties']['curve'],saved['r']['data']['curve'])
        undo=self.s.undo({'operation_id':op['operation_id'],'ack_validated':True})
        restored=self.records();self.check_links(restored)
        for original in self.initial:self.assertEqual(restored[original['id']]['data'],original['data'])
        self.s.undo({'operation_id':undo['operation_id'],'ack_validated':True})
        for id in ['r','neighbor','n']:self.assertEqual(self.records()[id]['data'],saved[id]['data'])

    def test_rotation_shared_endpoint_reopen_and_undo(self):
        op=self.s.operate({'id':uid(),'changes':self.prepare(self.fixture['rotationChanges'],1),'ack_validated':True})
        saved={e['id']:e for e in Store(self.s.root).state()['entities']};self.check_links(saved)
        for key in ['number','status','style','observacoes']:self.assertEqual(saved['r']['data'][key],self.initial[0]['data'][key])
        self.assertEqual(len(saved['r']['data']['geometry']['coordinates']),65)
        self.assertNotEqual(saved['r']['data']['curve'],self.initial[0]['data']['curve'])
        self.s.undo({'operation_id':op['operation_id'],'ack_validated':True})
        for original in self.initial:self.assertEqual(self.records()[original['id']]['data'],original['data'])


if __name__=='__main__':unittest.main()
