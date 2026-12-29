"""Three real CNA readers on one host. App-level network cut, optional audible programme."""
import concurrent.futures as cf
import json,secrets,sys,time,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Source,Peer,exchange,identity,video_key,serve
from trio_receiver import Partners
from dvr_receiver import DvrTrio
from handoff import Programme
import continuity
url='https://www.youtube.com/watch?v=-PWMxjBgr0k'
dest=Path(sys.argv[1])
port=int(sys.argv[2]) if len(sys.argv)>2 else 18781
reserve=int(sys.argv[3]) if len(sys.argv)>3 else 90
cut=int(sys.argv[4]) if len(sys.argv)>4 else 65
audible='--audio' in sys.argv[5:]
off=threading.Event()
stop=threading.Event()
cue=threading.Event()
class Reader(Source):
    def read(self):
        if off.is_set():raise OSError('Simulated network loss')
        return super().read()
old_get=continuity.get
def restricted(url,*args,**kwargs):
    if off.is_set():raise OSError('All three routes lost')
    return old_get(url,*args,**kwargs)
continuity.get=restricted
sources=[Reader(url,'1080p',True) for _ in range(3)]
key=secrets.token_hex(16)
with cf.ThreadPoolExecutor(3) as pool:
    initial=list(pool.map(lambda s:s.read(),sources))
    first=max(p.parts[0].number for p in initial)
    nodes=[DvrTrio(s,first,identity(url,'1080p'),None,period=2.0) for s in sources]
    servers=[exchange(0,key,n) for n in nodes]
    for i,n in enumerate(nodes):
        n.local(initial[i])
        n.video_id=video_key(url)
        n.store.target=reserve
        n.peer=Partners({str(j):Peer(s.server_port,key) for j,s in enumerate(servers) if i!=j})
    a=nodes[0]
    out=a.programme=Programme(a,cue,rehearsal=not audible)
    monitor=serve(port,a)
    work=[pool.submit(a.run,out.write,cue,out.update,stop)]
    work+=[pool.submit(n.run,None,threading.Event(),lambda x:None,stop) for n in nodes[1:]]
    report=dict(test='Real public CNA programme on one Mac. Three logical readers refused playlist and media reads simultaneously. Backup iframe absent during cut. No router or system network changes.',audible=audible,reserve_target=reserve,cut_seconds=cut,events=[],readers=[])
    print('Ready',port,flush=True)
    outage=take=None
    try:
        while time.monotonic()-out.started<reserve+cut+185:
            elapsed=time.monotonic()-out.started
            for w in work:
                if w.done():w.result()
            if outage is None and out.played>=5:
                outage=elapsed
                off.set()
                for s in sources:s.direct=None
                out.log('all three down')
            elif outage is not None and off.is_set() and elapsed-outage>=cut:
                off.clear()
                out.log('all three restored')
            if (dest.parent/(dest.stem+'.stop')).exists():break
            if out.events and out.events[-1]['event']=='dvr' and take is None:take=elapsed
            if take and elapsed-take>=max(90,cut+25):break
            if int(elapsed)%2==0:
                obs=dict(t=round(elapsed,1),held=[n.store.held for n in nodes],reader_errors=[n.errors for n in nodes],
                         reserve=[n.store.ready()[0] for n in nodes],high=[n.store.known for n in nodes],
                         missing=[n.gap for n in nodes],failures=[n.store.faults for n in nodes])
                report['readers'].append(obs)
                report['events']=list(out.events)
                dest.write_text(json.dumps(report,indent=2))
                print(obs,report['events'][-1:] or '-',flush=True)
            time.sleep(1)
    finally:
        stop.set()
        out.close()
        for s in servers+[monitor]:s.shutdown();s.server_close()
        report['events']=list(out.events)
        report['missing_all']=sorted(set(range(first,min(n.store.known for n in nodes)+1))-set().union(*(set(n.hashes) for n in nodes)))
        dest.write_text(json.dumps(report,indent=2))
        for w in work:w.result()
