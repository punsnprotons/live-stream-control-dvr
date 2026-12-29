"""Full-length in-memory CNA test. Use a dedicated, authorised rehearsal output."""
import concurrent.futures as cf
import hashlib,json,secrets,sys,time,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Source,Peer,exchange,identity,video_key,serve
from trio_receiver import Partners
from dvr_receiver import DvrTrio
from handoff import Programme
from youtube_dvr import prime
import continuity

url='https://www.youtube.com/watch?v=-PWMxjBgr0k'
dest=Path(sys.argv[1])
port=int(sys.argv[2])
cut=int(sys.argv[3])
reserve=1800
off=threading.Event()
stop=threading.Event()
cue=threading.Event()
class Reader(Source):
    def read(self):
        if off.is_set():raise OSError('Simulated network loss')
        return super().read()
original_get=continuity.get
def gated(*args,**kwargs):
    if off.is_set():raise OSError('All three routes lost')
    data=original_get(*args,**kwargs)
    if off.is_set():raise OSError('Transfer interrupted')
    return data
continuity.get=gated
sources=[Reader(url,'1080p',True) for _ in range(3)]
key=secrets.token_hex(16)

with cf.ThreadPoolExecutor(3) as pool:
    initial=list(pool.map(lambda s:s.read(),sources))
    assert all(p.seconds==5 for l in initial for p in l.parts)
    first=min(p.parts[-1].number for p in initial)-359
    initial=list(pool.map(lambda sl:prime(*sl,first),zip(sources,initial)))
    nodes=[DvrTrio(s,first,identity(url,'1080p'),None,period=2.) for s in sources]
    servers=[exchange(0,key,n) for n in nodes]
    for i,n in enumerate(nodes):
        n.exact_dvr=True
        n.local(initial[i])
        n.video_id=video_key(url)
        n.peer=Partners({str(j):Peer(s.server_port,key) for j,s in enumerate(servers) if i!=j})
    a=nodes[0]
    out=a.programme=Programme(a,cue)
    # Preserve the full telemetry in this test, including startup.
    events=[]
    def log(name,**details):
        events.append(dict(t=round(time.monotonic()-out.started,3),event=name,**details))
    out.log=log
    monitor=serve(port,a)
    sent=[]
    def write(body):
        i=a.store.cursor
        m=a.store.media[i]
        assert i==first+len(sent) and hashlib.sha256(body).hexdigest()==a.hashes[i]
        out.write(body)
        sent.append([i,a.hashes[i],m.audio_in,m.audio_out,m.video_in,m.video_out])
    def update(state):
        if not cue.is_set() and min(n.store.ready()[0] for n in nodes)<reserve:return
        out.update(state)
    work=[pool.submit(a.run,write,cue,update,stop)]
    work+=[pool.submit(n.run,None,threading.Event(),lambda x:None,stop) for n in nodes[1:]]
    report=dict(video=video_key(url),reserve=reserve,cut=cut,first=first,events=events,sent=sent,observations=[])
    print('Ready',port,first,flush=True)
    outage=restore=boundary=repaired=None
    last_save=-5
    try:
        while time.monotonic()-out.started<reserve+1100:
            t=time.monotonic()-out.started
            for w in work:
                if w.done():w.result()
            if dest.with_suffix('.stop').exists():break
            if out.phase=='hold':raise RuntimeError('Programme stopped')
            if outage is None and out.played>=5:
                outage=t
                off.set()
                for s in sources:s.direct=None
                log('down')
            elif off.is_set() and t-outage>=cut:
                boundary=max(max(n.hashes) for n in nodes)+1
                report['boundary']=boundary
                report['position']=(boundary-first)*5
                restore=t
                off.clear()
                log('restored',boundary=boundary)
            if restore and not repaired and min(n.store.ready()[1] for n in nodes)>boundary+cut//5+1:
                repaired=t
                log('intact',recovered=[sorted(n.restored) for n in nodes])
            if boundary and out.played>=report['position']+cut+45:
                report['completed']=True
                break
            if t-last_save>=5:
                last_save=t
                obs=dict(t=round(t,2),phase=out.phase,pos=round(out.played,2),reserve=[n.store.ready()[0] for n in nodes],
                    count=[len(n.hashes) for n in nodes],highest=[n.store.known for n in nodes],
                    missing=[n.gap for n in nodes],repairs=[len(n.restored) for n in nodes],
                    errors=[n.errors for n in nodes],faults=[n.store.faults for n in nodes],
                    issue=a.status()['issue'],mib=[n.store.total>>20 for n in nodes])
                report['observations'].append(obs)
                print(obs,flush=True)
                tmp=dest.with_suffix('.tmp')
                tmp.write_text(json.dumps(report))
                tmp.replace(dest)
            time.sleep(.25)
    finally:
        stop.set()
        for s in servers+[monitor]:s.shutdown();s.server_close()
        out.close()
        report['recovered']=[sorted(n.restored) for n in nodes]
        report['peers']=[{i:n.hashes[i] for i in sorted(n.hashes) if boundary and abs(i-boundary)<30} for n in nodes]
        dest.write_text(json.dumps(report))
