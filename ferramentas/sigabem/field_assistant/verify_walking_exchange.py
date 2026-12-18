"""Verify app-produced walking ZIPs against original missions and the real receiver.

All receipt operations use temporary storage. No operational records are touched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'video_tatil'))
sys.path.insert(0, str(ROOT / 'field_assistant' / 'interop'))
from tatil.walking import validate_bundle, validate_results, WalkingStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--missions', type=Path, required=True)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    bundle = validate_bundle(args.missions.read_bytes())
    missions = {m['id']: m for m in bundle['missions']}
    original = (ROOT / 'field_assistant/fixtures-modes-media/synthetic-sequence.mp4').read_bytes()
    video_hash = hashlib.sha256(original).hexdigest()
    rows, modes, visited_missions = [], set(), set()
    partial = False
    paths = sorted(args.results.glob('result-*.zip'))
    assert paths, 'No actual app results available'
    with tempfile.TemporaryDirectory(prefix='gragoata-walking-receipt-') as directory:
        receiver = WalkingStore(Path(directory))
        for path in paths:
            raw = path.read_bytes()
            parsed = validate_results(raw)
            for m in parsed['missions']:
                assert m == missions[m['id']], 'Original mission changed in transit'
            before = receiver.summary()
            preview = receiver.receive(raw, preview=True)
            assert receiver.summary() == before, 'Preview mutated receiver'
            received = receiver.receive(raw, preview=False)
            repeated = receiver.receive(raw, preview=False)
            assert received['new'] > 0 and repeated['new'] == 0
            assert repeated['duplicates'] == len(parsed['executions'])
            for entry in parsed['executions']:
                evidence, analysis = entry['evidence'], entry['analysis']
                m = missions[evidence['mission_id']]
                visited_missions.add(m['id']); modes.add(m['submode'])
                partial |= evidence['status'] == 'partial'
                assert evidence['operator_id'] == m['operator']['id']
                assert evidence['recording']['duration_ms'] == 6000
                assert evidence['events'][0]['manual_confirmed'] is True
                assert evidence['events'][0]['elapsed_ms'] == 0
                assert evidence['events'][-1]['elapsed_ms'] == 6000
                assert analysis['planned'] == m['planned']
                assert analysis['accessibility_assessment'] is None
                assert analysis['map_applied'] is False
                detail = receiver.detail(evidence['id'])
                assert detail['evidence'] == evidence
                video, = [f for f in evidence['media'] if f['kind'] == 'video']
                assert video['sha256'] == video_hash
                assert parsed['files'][video['file']] == original
                for media in evidence['media']:
                    saved, metadata = receiver.media_file(evidence['id'], media['id'])
                    assert saved.read_bytes() == parsed['files'][media['file']]
                    assert metadata == media
                if evidence['status'] == 'completed':
                    assert evidence['events'][-1]['arrived'] is True
                    assert [v['point_id'] for v in evidence['events'] if v['type'] == 'passage'] == [p['id'] for p in m['planned']['waypoints']]
                rows.append(dict(file=path.name, execution_id=evidence['id'], mission_id=m['id'], submode=m['submode'], status=evidence['status'], preview_new=preview['new'], received_new=received['new'], reimport_new=repeated['new'], duplicates=repeated['duplicates'], waypoint_results=analysis['waypoint_results']))
    assert modes == {'accessible_path', 'general_circulation'}
    assert visited_missions == set(missions), 'Some source missions were not exercised'
    assert partial, 'Expected one honest partial/blockage scenario'
    report = dict(passed=True, synthetic_only=True, temporary_database_only=True,
                  video_sha256=video_hash, results=rows)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, captures=len(rows), submodes=sorted(modes), partial_tested=partial, report=str(args.report)), ensure_ascii=False))


if __name__ == '__main__':
    main()
