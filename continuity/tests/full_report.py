"""Check a complete audible rehearsal and its actual segment join, fail on partial runs."""
import json,sys
from pathlib import Path

def analyse(trial):
    events=trial['events']
    def only(name):
        item,=[e for e in events if e['event']==name]
        return item
    start,down,up,intact=map(only,['programme started','down','restored','intact'])
    assert trial.get('completed') and start['reserve']>=1800 and trial['reserve']==1800
    assert start['t']<down['t']<up['t']<intact['t']
    errors=[x['errors'] for x in trial['observations'] if down['t']<x['t']<up['t']]
    assert errors and min(errors[-1])>0 and up['t']-down['t']>=trial['cut']
    assert not any(x['event'] in ('seeking','waiting','hold','dvr') for x in events)
    player=[x for x in events if x['event']=='buffer']
    assert player and all(not x['muted'] for x in player)
    assert player[-1]['audioBytes']>0 and player[-1]['pos']>trial['position']+trial['cut']+30
    sent=trial['sent']
    assert [s[0] for s in sent]==list(range(trial['first'],trial['first']+len(sent)))
    gaps=[(abs(x[3]-y[2]),abs(x[5]-y[4])) for x,y in zip(sent,sent[1:])]
    assert max(x for x,y in gaps)<=.004 and max(y for x,y in gaps)<=.020
    boundary=trial['boundary']
    recovered=sorted(set().union(*trial['recovered']))
    selected=[i for i in recovered if boundary<=i<boundary+trial['cut']//5+1]
    assert selected and selected==list(range(boundary,selected[-1]+1))
    for i in range(boundary-1,selected[-1]+2):
        assert all(peer[str(i)]==sent[i-trial['first']][1] for peer in trial['peers'])
    assert abs(trial['position']-sent[boundary-trial['first']][2]+sent[0][2])<.05
    actual=next(x for x in player if x['pos']>=trial['position'])
    section=[e for e in player if trial['position']-25<=e['pos']<=trial['position']+90]
    return dict(drops_in_comparison=section[-1]['dropped']-section[0]['dropped'],
                comparison_clock_delta_ms=round(1000*max(abs(b['wall']-a['wall']-(b['pos']-a['pos'])) for a,b in zip(section,section[1:]))),
                reserve=start['reserve'],down_seconds=round(up['t']-down['t'],3),
                last_sample_before_reconnect=errors[-1],
                failed_polls=next(x['errors'] for x in trial['observations'] if x['t']>=up['t']),repaired=selected,position=trial['position'],
                repair_after_reconnect_seconds=round(intact['t']-up['t'],3),
                ready_before_playout_seconds=round(actual['t']-intact['t'],3),
                ordered_segments=len(sent),largest_audio_join_ms=round(max(x for x,y in gaps)*1000,4),
                largest_video_join_ms=round(max(y for x,y in gaps)*1000,4),
                local_played=player[-1]['pos'],frames=player[-1]['frames'],drops=player[-1]['dropped'],
                worst_clock_delta=max(round(abs(b['wall']-a['wall']-(b['pos']-a['pos'])),3) for a,b in zip(player,player[1:])))
if __name__=='__main__':
    print(json.dumps(analyse(json.loads(Path(sys.argv[1]).read_text())),indent=2))
