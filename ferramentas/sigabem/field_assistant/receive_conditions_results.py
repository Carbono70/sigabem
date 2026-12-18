"""Cross-test actual Assistant ZIPs with the local receiver, temporary store only."""
from pathlib import Path
import sys, tempfile, json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'video_tatil'))
from tatil.missions import MissionStore
from mission_exchange import unpack,decode

folder=Path(__file__).parent
results=sorted((folder/'results-20261106').glob('result-*.zip'))
assert len(results)==5
with tempfile.TemporaryDirectory() as temp:
    store=MissionStore(Path(temp))
    store.import_bundle((folder/'fixtures-20261106/missions-20-v2.zip').read_bytes(),False)
    for path in results:
        first=store.receive(path,False)
        assert first['new']==1
        assert store.receive(path,False)['duplicates']==1
        manifest,files=unpack(path)
        e=decode(files['results.json'])['executions'][0]
        assert e['coverage']=='full'
        assert e['answers']['wetness']=='mixed'
        assert e['answers']['condition']=='regular'
        assert e['answers']['cleanliness']=='partly_dirty'
        assert e['answers']['tile_size_cm']=='25.5'
        assert e['answers']['tile_size_source']=='reported'
        occurrence=e['occurrences'][0]
        assert occurrence['category']=='utility_cover'
        assert occurrence['seconds']==0.5
        assert len(occurrence['photo_ids'])==2
        assert set(occurrence['photo_ids']) <= {m['id'] for m in e['media'] if m['kind']!='video'}
        saved=store.detail('execution',e['id'])['evidence']
        assert saved['occurrences']==e['occurrences']
        assert saved['answers']==e['answers']
        sensors=decode(files[e['sensors_file']])
        assert any(s.get('altitude',{}).get('meters')==-2.5 for s in sensors['samples'])
        assert not sensors.get('steps') or sensors['steps']['count'] is None
        assert 'map.geojson' not in files
print(json.dumps(dict(passed=True,actual_assistant_zips=5,received=5,deduplicated=5,temporary_store_only=True)))
