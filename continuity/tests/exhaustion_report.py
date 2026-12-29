"""Audit deliberate reserve exhaustion separately from uninterrupted playback."""
import json
import sys
from pathlib import Path

from long_report import audit
from native_report import compare_frames


def verify(data, ref, buffer_minutes, offline_minutes):
    target = buffer_minutes * 60
    cut = offline_minutes * 60
    if not 5 <= buffer_minutes <= 30 or cut <= target:
        raise ValueError('Require an outage longer than the reserve')
    if data['minutes'] != offline_minutes or data['target'] != target or data['screen']:
        raise ValueError('Incorrect trial configuration')
    if data['mute_log'] != [[0, True]]:
        raise ValueError('Native output did not stay muted')
    if any(len(data[k]) != 3 for k in ('peer_hashes', 'first_request', 'blocked', 'recovered')):
        raise ValueError('Missing a receiver')
    result = audit(data, ref, expected_lead=target)
    seconds = result['verified_s']
    boundary = data['boundary']
    if [i for i, _ in ref['live']][:offline_minutes*12+12] != list(range(boundary, boundary+offline_minutes*12+12)):
        raise ValueError('Missing uninterrupted reference during or after blackout')
    # Ensure the reference really was receiving live media while the receivers were offline.
    if not any(data['reference_start'] < t < data['reference_start']+cut for _, t in ref['live']):
        raise ValueError('Reference did not witness the cut')
    closed, = [event for event in data['events'] if event['event']=='monitor closed']
    if not 0 < closed['t'] < target or not closed['before']['muted'] or not closed['before']['seconds']:
        raise ValueError('No evidence of muted playback before monitor shutdown')
    if not result['observed_holds'] or not result['all_contiguous_s'] or not result['recovered_count']:
        raise ValueError('Missing evidence of exhaustion and DVR recovery')
    holds = [s['native_status'] for s in data['observations']
             if s['offline'] and s['held'] and s['pos'] >= target-3]
    if not holds:
        raise ValueError('No offline hold at the boundary')
    countdown_pass = any(s['paused'] and s['remaining'] == 0 for s in holds)
    if not any(not s['offline'] and not s['held'] and not s['native_status']['paused']
               and s['pos'] > target+30 for s in data['observations']):
        raise ValueError('No automatic restart')
    if result['first_repair_s'] < 0 or data['sent'][target//5][-1] < cut:
        raise ValueError('Media crossed offline boundary')
    if any(result[k] for k in ('ts_mismatches','pcm_mismatch_seconds','unmatched_peer_segments','protocol_errors')):
        raise ValueError('Segment, peer or decoded audio mismatch')
    if result['gaps_audio_ms'] > 4 or result['gaps_video_ms'] > 20 or data['video_frames'] < seconds:
        raise ValueError('Source timestamp or rendering error')
    frames = data['native']
    native = compare_frames(frames, ref['checksums'], seconds)
    if native['mismatches']:
        raise ValueError('Pre-mute audio differs from reference')
    # Allow just the forced empty interval. Preserve every other timing anomaly.
    index = max(range(1, seconds*10), key=lambda i: frames[i][2]-frames[i-1][2])
    before, after = frames[index-1][2], frames[index][2]
    if abs(index/10-target) > 3 or not before < cut <= after or after < data['first_recovered']:
        raise ValueError('Pause not at the network boundary')
    pause = after-before-.1
    unexpected = [i for i in native['intervals_over_half_second'] if i != index-1]
    drift = round(native['clock_error_s']-pause, 3)
    return dict(buffer_min=buffer_minutes, offline_s=result['cut'], muted=True,
                verified_seconds=seconds, verified_segments=result['ts_count'],
                verified_blocks=native['blocks'], mismatched_blocks=0, countdown_pass=countdown_pass,
                first_repair_s=result['first_repair_s'], pause_s=round(pause,3),
                resumed_after_reconnect_s=round(after-result['cut'],3),
                all_contiguous_s=result['all_contiguous_s'], automatic_resume=True,
                blocked_per_receiver=result['blocked'], additional_timing_flags=unexpected,
                audio_queue_empty_events=data['underruns'], drift_excluding_pause_s=drift,
                timing_pass=not unexpected and abs(drift)<=2 and data['underruns']==1)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    def read(name):
        return json.loads((root/name).read_text())
    cases = ((15,17), (22,25), (30,35))
    if len(sys.argv) > 2:
        cases = [(b,o) for b,o in cases if b == int(sys.argv[2])]
        if not cases:
            sys.exit('Select a 15, 22 or 30 minute reserve')
    reports = [verify(read(f'{offline}m.json'), read(f'control-{offline}m.json'), buffer, offline)
               for buffer, offline in cases]
    print(json.dumps(reports, indent=2))
    if not all(r['countdown_pass'] for r in reports):
        sys.exit('Pause flag or countdown missing. Inspect timing separately.')
    if not all(r['timing_pass'] for r in reports):
        sys.exit('Inspect timing flags outside the intended pauses.')
