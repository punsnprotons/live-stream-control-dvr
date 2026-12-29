"""Public CNA rehearsal. Silence all playlist polls for 65s. No user network changes."""
import concurrent.futures as cf
import json,secrets,sys,time,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Source,Peer,exchange,identity,video_key,serve
from trio_receiver import Partners
from dvr_receiver import DvrTrio
url='https://www.youtube.com/watch?v=-PWMxjBgr0k'
class Reader(Source):
    off=False
    def read(self):
        if self.off:raise OSError('injected outage')
        return super().read()
sources=[Reader(url,'1080p',True) for _ in range(3)]
key=secrets.token_hex(16)
stop=threading.Event()
with cf.ThreadPoolExecutor(3) as pool:
    initial=list(pool.map(lambda s:s.read(),sources))
    first=max(p.parts[0].number for p in initial)
    nodes=[DvrTrio(s,first,identity(url,'1080p'),None,period=2.1) for s in sources]
    servers=[exchange(0,key,n) for n in nodes]
    for i,n in enumerate(nodes):
        n.local(initial[i])
        n.video_id=video_key(url)
        n.peer=Partners({str(j):Peer(s.server_port,key) for j,s in enumerate(servers) if i!=j})
    monitor=serve(18771,nodes[0])
    work=[pool.submit(n.run,None,threading.Event(),lambda x:None,stop,140) for n in nodes]
    start=time.monotonic()
    report=dict(test='CNA 1080p, 3 logical receivers on one Mac, polling stopped 15 to 80s. No physical network changes.',first=first,observations=[])
    try:
        while (t:=time.monotonic()-start)<118:
            for i,s in enumerate(sources):
                s.off=15<=t<80
                if work[i].done():work[i].result()
            if int(t)%5==0:
                high=min(max(n.hashes,default=first-1) for n in nodes)
                absent=[i for i in range(first,high+1) if all(i not in n.hashes for n in nodes)]
                obs=dict(t=round(t,1),high=high,missing=absent,status=[n.status()['dvr'] for n in nodes],reserve=[n.store.ready()[0] for n in nodes])
                report['observations'].append(obs)
                print(t,absent,obs['status'][0],flush=True)
                Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
            time.sleep(1)
    finally:
        stop.set()
        for w in work:w.result()
        for s in servers:s.shutdown();s.server_close()
    print('Ingest complete. Frozen gap available for browser rehearsal on port 18771.',flush=True)
    # Serve timing only while the browser tests the resulting cue.
    for n in nodes:n.store.media.clear();n.store.last=None
    for _ in range(420):
        if (Path(sys.argv[1]).parent/'stop-preview').exists():break
        time.sleep(1)
    monitor.shutdown();monitor.server_close()
