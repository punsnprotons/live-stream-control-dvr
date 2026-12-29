"""Summarise a handoff_live.py trial. Do not infer speech content from position."""
import json,sys
from pathlib import Path

def analyse(path):
    data=json.loads(Path(path).read_text())
    events=data['events']
    def select(key):return [e for e in events if e['event']==key]
    def first(key):return select(key)[0]
    bad=select('hold')
    if bad:raise ValueError('Stopped on hold: '+bad[0]['reason'])
    down=first('all three down')['t']
    up=first('all three restored')['t']
    local=first('buffer')
    player=select('dvr')
    gap=first('boundary latched')
    opening=first('seeking')
    assert down<up<gap['t']<=opening['t']<=player[0]['t']
    end=player[0]
    audible=data.get('audible',False)
    assert abs(end['pos']-gap['sent'])<1.5
    if audible:
        assert end['audioBytes']>0 and end['unmutedAt'] and end['localEndAt']
    assert all(e['muted']!=audible for e in player)
    assert player[-1]['yt']-player[0]['yt']>60
    outage_errors=[r['reader_errors'] for r in data['readers'] if r['t']<up and r['t']>down]
    assert all(n>0 for n in outage_errors[-1])
    stall=max(e['t']-local['t']-(e['pos']-local['pos']) for e in select('buffer'))
    def r(x):return round(x,2)
    return dict(reserve_seconds=data['reserve_target'],down_seconds=r(up-down),failed_polls=outage_errors[-1],
                first_missing=gap['number'],parts_absent=len(data['missing_all']),
                seconds_played_locally=r(end['pos']),local_frames=int(end['frames']),
                dropped_frames=end.get('dropped'),local_audio_bytes=end.get('audioBytes'),
                local_lag_estimate_seconds=r(stall),preparation_seconds=r(end['t']-opening['t']),
                reported_unmute_relative_to_end_ms=round(1000*(end['unmutedAt']-end['localEndAt'])) if audible else None,
                recovery_from_reconnect=r(player[0]['t']-up),target=player[0]['target'],
                first_dvr_position=player[0]['yt'],last_dvr_position=player[-1]['yt'],
                dvr_advance_seconds=r(player[-1]['yt']-player[0]['yt']),
                dvr_elapsed_seconds=r(player[-1]['t']-player[0]['t']),
                largest_dvr_clock_delta=r(max(abs((b['yt']-a['yt'])-(b['t']-a['t'])) for a,b in zip(player,player[1:]))),
                audio_output='sound requested' if audible else 'muted',speech_comparison=False)
if __name__=='__main__':
    print(json.dumps([analyse(p) for p in sys.argv[1:]],indent=2))
