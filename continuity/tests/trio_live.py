"""Public feed test, muted. Simulate two lost readers, then three. Keep metadata only."""
import concurrent.futures as cf
import json,secrets,sys,time,threading
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Source,Peer,exchange,identity
from trio_receiver import Partners,Trio
url='https://www.youtube.com/watch?v=-PWMxjBgr0k'
class Input(Source):
    off=False
    def read(self):
        if self.off:raise OSError('injected outage')
        return super().read()
sources=[Input(url,'1080p',True) for _ in range(3)]
key=secrets.token_hex(16)
stop=threading.Event()
with cf.ThreadPoolExecutor(3) as pool:
    initial=list(pool.map(lambda s:s.read(),sources))
    first=max(p.parts[0].number for p in initial)
    nodes=[Trio(s,first,identity(url,'1080p'),None,period=2) for s in sources]
    servers=[exchange(0,key,n) for n in nodes]
    for i,n in enumerate(nodes):
        n.local(initial[i])
        n.peer=Partners({str(j):Peer(s.server_port,key) for j,s in enumerate(servers) if i!=j})
    work=[pool.submit(n.run,None,threading.Event(),lambda x:None,stop,210) for n in nodes]
    start=time.monotonic()
    report=dict(test='CNA public live. 3 logical receivers on one Mac, polling suspended. No network settings changed.',start=datetime.now(timezone.utc).isoformat(),first=first,window=[sum(p.seconds for p in pl.parts) for pl in initial],cuts={'AB':[15,75],'ABC':[92,157]},observations=[])
    def update(t):
        high=min(max(n.hashes,default=first-1) for n in nodes)
        misses=[i for i in range(first,high+1) if any(i not in n.hashes for n in nodes)]
        mismatch=[i for i in range(first,high+1) if i not in misses and len({n.hashes[i] for n in nodes})!=1]
        obs=dict(time=round(t,1),high=high,missing=misses,different=mismatch,seconds=[n.store.ready()[0] for n in nodes],repairs=[len(n.repaired) for n in nodes],issues=[n.status()['issue'] for n in nodes])
        report['observations'].append(obs)
        print(obs,flush=True)
        Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
    try:
        while (t:=time.monotonic()-start)<181:
            for i,s in enumerate(sources):
                s.off=i<2 and 15<=t<75 or 92<=t<157
                if work[i].done():work[i].result()
            if int(t)%5==0:update(t)
            time.sleep(1)
    finally:
        stop.set()
        for w in work:w.result()
        for s in servers:s.shutdown();s.server_close()
        update(t)
