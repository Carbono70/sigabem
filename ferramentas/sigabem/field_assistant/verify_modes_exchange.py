"""Check real Assistant outputs with the real receiver in a disposable database."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'video_tatil'))
from mission_exchange import unpack, decode
from tatil.missions import MissionStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--missions', type=Path, required=True)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    manifest, files = unpack(args.missions.read_bytes())
    assert manifest['module_version'] == 3
    missions = {m['id']: m for m in decode(files['missions.json'])}
    original = (ROOT / 'field_assistant/fixtures-modes-media/synthetic-sequence.mp4').read_bytes()
    oracle = hashlib.sha256(original).hexdigest()
    modes = set()
    report = []
    paths = sorted(args.results.glob('result-*.zip'))
    assert len(paths) == 4, f'Expected four real app outputs; found {len(paths)}'
    with tempfile.TemporaryDirectory(prefix='gragoata-modes-test-') as temporary:
        receiver = MissionStore(Path(temporary))
        receiver.import_bundle(args.missions.read_bytes(), False)
        for path in paths:
            rm, rf = unpack(path.read_bytes())
            assert rm['module_version'] == 3
            executions = decode(rf['results.json'])['executions']
            assert len(executions) == 1
            e = executions[0]
            m = missions[e['mission_id']]
            mode = (e['capture_mode'], e['traversal_mode'])
            modes.add(mode)
            assert mode == (m['capture_mode'], m['traversal_mode'])
            assert e['coverage'] == 'full'
            assert e['answers'] == {} and e['measurements'] == {} and e['counts'] is None
            videos = [v for v in e['media'] if v['kind'] == 'video']
            assert len(videos) == 1
            assert hashlib.sha256(rf[videos[0]['file']]).hexdigest() == oracle
            recordings = [r for r in e['recordings'] if r['accepted']]
            assert len(recordings) == 1 and recordings[0]['duration_ms'] == 6000
            assert recordings[0]['media_id'] == videos[0]['id']
            assert len(e['segment_results']) == len(m['traversal'])
            expected = [(0, 6000)] if mode[1] == 'single' else [(0, 2000), (2000, 4000), (4000, 6000)]
            assert len(expected) == len(m['traversal'])
            for index, (sr, step) in enumerate(zip(e['segment_results'], m['traversal'])):
                for key in ['step_index', 'segment_id', 'segment_rev', 'direction']:
                    assert sr[key] == step[key], (path, key)
                interval, = sr['video_intervals']
                assert (interval['start_ms'], interval['end_ms']) == expected[index]
                assert interval['media_id'] == videos[0]['id']
                assert sr['coverage'] == 'full'
                # This app scenario confirms only the starting location, once.
                if index == 0:
                    assert sr.get('location_check', {}).get('manual_confirmed') is True
                else:
                    assert not sr.get('location_check', {}).get('manual_confirmed', False)
                if mode[0] == 'express':
                    assert sr['answers'] == {} and sr['measurements'] == {}
                    assert sr['counts'] is None and sr['photo_ids'] == []
            first = receiver.receive(path.read_bytes(), False)
            again = receiver.receive(path.read_bytes(), False)
            assert first.get('new', 0) > 0, first
            assert again.get('duplicates', 0) > 0 and again.get('new', 0) == 0, again
            report.append(dict(file=path.name, mode=mode, video_sha256=oracle, received=first, repeated=again))
    assert modes == {('full', 'single'), ('express', 'single'), ('full', 'sequence'), ('express', 'sequence')}
    result = dict(passed=True, synthetic_only=True, temporary_database_only=True, results=report)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
