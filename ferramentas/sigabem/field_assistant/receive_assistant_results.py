"""Cross-test actual Assistant ZIPs with the local receiver, temporary store only."""
from pathlib import Path
import sys, tempfile, json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'video_tatil'))
from tatil.missions import MissionStore
from mission_exchange import unpack,decode

folder=Path(__file__).parent
results=sorted((folder/'results-from-assistant').glob('result-*.zip'))
assert len(results)==5
with tempfile.TemporaryDirectory() as temp:
    store=MissionStore(Path(temp))
    store.import_bundle((folder/'fixtures-local-v2/missions-20-v2.zip').read_bytes(),False)
    for path in results:
        first=store.receive(path,False)
        assert first['new']==1
        assert store.receive(path,False)['duplicates']==1
        manifest,files=unpack(path)
        e=decode(files['results.json'])['executions'][0]
        assert e['coverage']=='full'
        assert e['answers']['wetness']=='mixed'
        sensors=decode(files[e['sensors_file']])
        assert any(s.get('altitude',{}).get('meters')==-2.5 for s in sensors['samples'])
        assert not sensors.get('steps') or sensors['steps']['count'] is None
        assert 'map.geojson' not in files
print(json.dumps(dict(passed=True,actual_assistant_zips=5,received=5,deduplicated=5,temporary_store_only=True)))
