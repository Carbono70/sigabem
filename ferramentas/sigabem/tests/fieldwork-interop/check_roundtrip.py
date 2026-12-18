"""Exercise the actual Lovable ZIP implementation against an isolated local map.

Usage: python tests/fieldwork-interop/check_roundtrip.py --node PATH_TO_NODE
Install the dependencies in this directory first. No production data is used.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import Store
from fieldwork import Fieldwork, uid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--node', default='node')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        store = Store(base / 'data')
        field = Fieldwork(store)
        sid = uid()
        geometry = dict(type='LineString', coordinates=[[-43.132,-22.899],[-43.1318,-22.899]])
        store.operate(dict(id=uid(), changes=[dict(id=sid,kind='feature',layer_id='rotas',data=dict(type='route',geometry=geometry,number=1,caminho=True,piso_tatil=True))]))
        field.operator(dict(name='TESTE SINTÉTICO'))
        operator = field.list()['records'][0]['id']
        req = dict(campaign='Teste de interoperabilidade',operator_ids=[operator],segment_ids=[sid],mode='both')
        preview = field.prepare(req)
        made = field.prepare(dict(req,expected_revision=preview['revision']),True)
        source, output = base/'missions.zip', base/'results.zip'
        source.write_bytes(field.export(dict(mission_ids=made['mission_ids'])))
        subprocess.run([args.node,str(Path(__file__).with_name('roundtrip.mjs')),str(source),str(output)],check=True)
        raw = output.read_bytes()
        plan = field.receive_plan(raw)
        assert (plan['observations'],plan['photos'],plan['new_records']) == (1,1,2)
        field.receive(raw,dict(expected_revision=plan['revision'],checksum=plan['checksum']))
        plan = field.receive_plan(raw)
        assert plan['new_records']==0 and plan['duplicate_records']==2
        route = next(e for e in store.state()['entities'] if e['id']==sid)
        assert route['data']['piso_tatil'] is True, 'Receiving must not change map attributes'
        photo = next(e for e in field.list()['records'] if e['data']['field_type']=='field_photo')
        field.review(dict(evidence_id=photo['id'],expected_revision=plan['revision'],action='accept'))
        image = next(e for e in store.state()['entities'] if e['kind']=='photo')
        assert image['data']['geometry']['coordinates']==geometry['coordinates'][0]
        assert image['data']['direction_deg']==90
        print('PASS: local mission -> Lovable parser/exporter -> local evidence -> deduplication -> photo review')


if __name__=='__main__': main()
