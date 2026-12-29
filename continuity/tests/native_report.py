"""Verify time, ordering, native decoder blocks and isolated uninterrupted control."""
import json
import sys
from pathlib import Path

from long_report import audit


def compare_frames(frames, checksums, seconds):
    count = seconds * 10
    if min(len(frames), len(checksums)) < count:
        raise ValueError('Incomplete SDL or reference audio')
    shown = frames[:count]
    mismatches = [i for i, (size, value, _) in enumerate(shown)
                  if size != 4410 or value != checksums[i]]
    gaps = [round(b[2]-a[2], 5) for a, b in zip(shown, shown[1:])]
    if min(gaps) < 0:
        raise ValueError('Invalid native clock')
    return dict(blocks=count, mismatches=mismatches, duration_s=seconds,
                first_at=shown[0][2], last_at=shown[-1][2],
                clock_error_s=round(shown[-1][2]-shown[0][2]-(count-1)/10, 4),
                largest_report_interval_s=max(gaps),
                intervals_over_half_second=[i for i, gap in enumerate(gaps) if gap > .5])


def measurements(data, ref):
    if data['screen'] or data['minutes'] != 29:
        raise ValueError('Require native 29-minute trial')
    result = audit(data, ref)
    result.pop('decoder_gaps')  # Verification tap receives fast bursts, not real-time output.
    result.pop('browser')
    result['native_audio'] = audio = compare_frames(data['native'], ref['checksums'], result['verified_s'])
    closed, = [x for x in data['events'] if x['event'] == 'monitor closed']
    if not (0 < closed['t'] < result['cut'] and closed['before']['seconds'] > 0):
        raise ValueError('No evidence of a running output at monitor shutdown')
    result['monitor_closed_s'] = closed['t']
    result['mute_log'] = data.get('mute_log',[])
    result['underruns'] = data['underruns']
    if data['underruns']:
        raise ValueError('Audio queue ran dry')
    result['video_frames'] = data['video_frames']
    result['reference_live_segments'] = len(ref['live'])
    if [i for i, _ in ref['live']][:360] != list(range(data['boundary'],data['boundary']+360)):
        raise ValueError('Insufficient independent live coverage')
    if len(result['first_requests']) != 3 or len(result['blocked']) != 3 or len(data['peer_hashes']) != 3:
        raise ValueError('Missing receiver')
    if any(result[k] for k in ('observed_holds','ts_mismatches','pcm_mismatch_seconds',
                               'unmatched_peer_segments','protocol_errors')):
        raise ValueError('Missing, altered or repeated data or playback hold')
    if audio['mismatches']:
        raise ValueError('Native audio differs from reference')
    result['decoded_audio_match'] = True
    result['timing_pass'] = not audio['intervals_over_half_second'] and abs(audio['clock_error_s']) <= 2
    if result['remaining_at_first_repair'] <= 0 or not result['all_contiguous_s']:
        raise ValueError('Missed recovery deadline')
    if result['gaps_audio_ms'] > 4 or result['gaps_video_ms'] > 20 or result['video_frames'] < 3600:
        raise ValueError('Check video or audio continuity')
    return result


def verify(data, ref):
    result = measurements(data, ref)
    if not result['timing_pass']:
        raise ValueError('Native timing outside limits')
    return result


if __name__ == '__main__':
    root = Path(sys.argv[1])
    report = measurements(json.loads((root/'29m.json').read_text()),
                          json.loads((root/'control.json').read_text()))
    print(json.dumps(report, indent=2))
    if not report['timing_pass']:
        sys.exit('Timing check failed. Inspect intervals_over_half_second and clock_error_s.')
