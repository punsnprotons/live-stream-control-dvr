"""Compare every tested second and every submitted TS segment with the isolated reference."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import join_errors


def audit(d,ref,*,expected_lead=1800):
    mins=d['minutes']
    boundary=d['boundary']
    first=d['first']
    lead=(boundary-first)*5
    end=lead+mins*60+60
    if ref['failed'] or d['failed']:raise ValueError((d['failed'],ref['failed']))
    if first!=ref['first'] or lead!=expected_lead:raise ValueError('Incorrect startup reserve')
    obs=d['observations']
    if not all(x>=mins*60 for x in d['first_request']):raise ValueError('Early network request')
    if not min(d['blocked']) or d['restored_at']<mins*60:raise ValueError('Not a full cut')
    if len(d['pcm'])<end or len(ref['pcm'])<end:raise ValueError('Short PCM capture')
    if len(d['sent'])*5<end:raise ValueError('Short mux')
    sent=d['sent'][:end//5]
    numbers=[v[0] for v in sent]
    if numbers!=list(range(first,first+len(numbers))):raise ValueError('Sequence skipped or repeated')
    bad_ts=[n for n,h,*_ in sent if ref['segments'].get(str(n))!=h]
    bad_pcm=[i for i in range(end) if d['pcm'][i]!=ref['pcm'][i]]
    joins=[join_errors(a[3],a[5],b[2],b[4]) for a,b in zip(sent,sent[1:])]
    recovered=sorted(set().union(*d['recovered']))
    bad_peers=[n for n in range(boundary,boundary+mins*12) if
               not all(row.get(str(n))==ref['segments'][str(n)] for row in d['peer_hashes'])]
    main=[x for x in d['events'] if x['event']=='buffer']
    browser=None
    if d['screen']:
        if not main or main[-1]['pos']<end:raise ValueError('Browser stopped early')
        browser=dict(played=main[-1]['pos'],frames=main[-1]['frames'],drops=main[-1]['dropped'],
                     muted=sum(x['muted'] for x in main),
                     max_clock_delta=max(round(abs(b['wall']-a['wall']-(b['pos']-a['pos'])),3) for a,b in zip(main,main[1:])))
    return dict(minutes=mins,cut=d['restored_at'],return_reserve=d['available_at_return'],
                first_repair_s=round(d['first_recovered']-d['restored_at'],3),
                remaining_at_first_repair=d['available_at_first_fix'],
                all_contiguous_s=round(d['all_contiguous']-d['restored_at'],3) if d['all_contiguous'] else None,
                recovered_count=len(recovered),history_by_reader=[len(x) for x in d['recovered']],
                blocked=d['blocked'],first_requests=d['first_request'],
                min_queue_s=min(x['ready'][0] for x in obs),
                observed_holds=sum(x['held'] for x in obs),gaps_audio_ms=round(1000*max(x[0] for x in joins),4),
                gaps_video_ms=round(1000*max(x[1] for x in joins),4),ts_count=len(sent),ts_mismatches=bad_ts,
                unmatched_peer_segments=bad_peers,verified_s=end,pcm_mismatch_seconds=bad_pcm,
                outage_pcm_mismatches=sum(lead<=i<lead+mins*60 for i in bad_pcm),
                pcm_channel_samples=end*44100*2,decoder_gaps=d['pcm_delays'] if not d['screen'] else None,
                browser=browser,protocol_errors=[x['event'] for x in d['events'] if x['event'] in ('hold','waiting','dvr','seeking')])


if __name__=='__main__':
    root=Path(sys.argv[1])
    read=lambda f:json.loads((root/f).read_text())
    reference=read('control.json')
    results=[audit(read(f'{m}m.json'),reference) for m in map(int,sys.argv[2:] or (5,10,20,29))]
    print(json.dumps(results,indent=2))
