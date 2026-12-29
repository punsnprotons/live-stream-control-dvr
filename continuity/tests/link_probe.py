"""Public YouTube live read-only trial. Keep only timing and comparison counts."""
import sys,time,json,hashlib,concurrent.futures as cf
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Source,fetch
link='https://www.youtube.com/watch?v=-PWMxjBgr0k'
sources=[Source(link,'1080p',True) for i in range(2)]
seen=[{},{}]
events=[]
spans=[(12,58),(72,118)]
def blocked(i,t):
    return spans[i][0]<=t<spans[i][1] or 134<=t<184
def read(i):
    pl=sources[i].read()
    current=seen[i]
    for p in pl.parts:
        if p.number in current:continue
        try:
            m=fetch(p)
            current[p.number]=(hashlib.sha256(m.body).hexdigest(),m.audio_in,m.audio_out,m.video_in,m.video_out,len(m.body))
        except Exception as e:
            events.append(['segment_failed',i,p.number,type(e).__name__])
    return len(pl.parts),sum(p.seconds for p in pl.parts)
def summary():
    a,b=map(set,seen);joint=a|b
    if not joint:return {'observed':0}
    absent=sorted(set(range(min(joint),max(joint)+1))-joint)
    return dict(observed=len(joint),a=len(a),b=len(b),both=len(a&b),different=sum(seen[0][k]!=seen[1][k] for k in a&b),
     only_a=sorted(a-b),only_b=sorted(b-a),unseen=absent,bytes=sum(x[-1] for d in seen for x in d.values()))
t0=time.monotonic()
with cf.ThreadPoolExecutor(2) as pool:
    while (t:=time.monotonic()-t0)<202:
        active=[i for i in range(2) if not blocked(i,t)]
        waiting={i:pool.submit(read,i) for i in active}
        for i,task in waiting.items():
            try:
                n,seconds=task.result()
                events.append([round(t,1),i,n,seconds,min(seen[i],default=None),max(seen[i],default=None)])
            except Exception as e:events.append(['read_failed',i,round(t,1),type(e).__name__])
        stats=summary()
        print(round(t,1),active,stats['observed'],len(stats.get('unseen',[])),flush=True)
        Path(sys.argv[1]).write_text(json.dumps(dict(schedule='A off 12-58, B off 72-118, both off 134-184 seconds (poll-level)',events=events,stats=stats),indent=2))
        if t>=11 and not stats['observed']:break
        time.sleep(max(.1,t+2.5-(time.monotonic()-t0)))
print(summary())
