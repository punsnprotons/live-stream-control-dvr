"""Two independent public YouTube live readers on one machine. No recording or playback."""
import concurrent.futures as cf
import json,secrets,sys,time,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Pair,Peer,Source,exchange,identity

link='https://www.youtube.com/watch?v=-PWMxjBgr0k'
times=[(13,61),(74,122)]
class Reader(Source):
    def read(self):
        if self.off:raise OSError('Simulated outage')
        return super().read()
readers=[Reader(link,'1080p',True) for i in range(2)]
for r in readers:r.off=False
key=secrets.token_hex(16)
stop=threading.Event()
with cf.ThreadPoolExecutor(2) as pool:
    initial=list(pool.map(lambda r:r.read(),readers))
    first=max(p.parts[0].number for p in initial)
    pair=[Pair(r,first,identity(link,'1080p'),None,period=1.8) for r in readers]
    servers=[exchange(0,key,n) for n in pair]
    for i,n in enumerate(pair):
        n.local(initial[i])
        n.peer=Peer(servers[1-i].server_port,key)
    t=time.monotonic()
    tasks=[pool.submit(n.run,None,threading.Event(),lambda a:None,stop,155) for n in pair]
    try:
        while (elapsed:=time.monotonic()-t)<138:
            for i,r in enumerate(readers):
                r.off=times[i][0]<=elapsed<times[i][1]
                if tasks[i].done():tasks[i].result()
            print(round(elapsed,1),[(n.last_state.get('reserve'),n.aligned,len(n.repaired),n.last_state.get('issue')) for n in pair],flush=True)
            time.sleep(1)
    finally:
        stop.set()
        for task in tasks:task.result()
        for s in servers:s.shutdown();s.server_close()
a,b=pair
high=min(max(n.hashes) for n in pair)
missing=[i for i in range(first,high+1) if i not in a.hashes or i not in b.hashes or a.hashes[i]!=b.hashes[i]]
summary=dict(test='CNA public 1080p, two processes of acquisition on one Mac, playlist polls gated, loopback exchange',seconds=round(elapsed,1),off_seconds=times,first=first,last_common=high,common_count=high-first+1,missing_or_different=missing,readers=[dict(state=n.status(),repairs=n.repaired) for n in pair])
print(summary)
Path(sys.argv[1]).write_text(json.dumps(summary,indent=2))
assert not missing and all(n.store.ready()[1]>high and n.repaired and n.aligned for n in pair)
