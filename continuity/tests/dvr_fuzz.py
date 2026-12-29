"""10k fast, symbolic DVR merge tests. No network, playback speed or ad detector inference."""
import random,sys,json,collections
from concurrent.futures import Future
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dvr_receiver import DvrTrio
from test_continuity import part,media,list_of
class Jobs:
    def __init__(self):self.inputs=[]
    def submit(self,fn,*args):
        f=Future()
        if fn is self.lookup:f.set_result(self.history)
        else:
            self.inputs.append(args[0])
            # Only exercise merge and gating, synthetic packets injected below.
        return f
seed=848624
rng=random.Random(seed)
stats=collections.Counter()
for trial in range(10000):
    jobs=Jobs()
    jobs.lookup=object()
    receiver=DvrTrio(None,0,'stress',SimpleNamespace(routes={}))
    receiver.lookup=jobs.lookup
    receiver.guard_ads=True
    # Each tick is one symbolic segment. Compress gate to run many permutations.
    receiver.store.target=12
    first=rng.randrange(3,15)
    missing=rng.randrange(1,42)
    end=first+missing+5
    receiver.local(list_of(0,first))
    for i in range(first):receiver.accept(part(i),media(i),False)
    receiver.local(list_of(first+missing,end,True))
    for i in range(first+missing,end):receiver.accept(part(i),media(i),False)
    # Simulate full, partial, absent and out-of-order history.
    window=rng.choice([0,2,5,10,15,30,45,60,60])
    pool=list(range(first,first+missing))
    if missing>window:pool=[]
    elif rng.randrange(5)==0:pool.pop(rng.randrange(len(pool)))
    rng.shuffle(pool)
    jobs.history=[part(i) for i in pool]
    receiver.schedule(jobs,1)
    assert receiver.gap==first and receiver.rewind
    receiver.schedule(jobs,2)
    for i in pool:
        assert i in receiver.history
        receiver.accept(part(i),media(i),False)
    for _ in range(rng.randrange(5)):receiver.cues.add(rng.randrange(end))
    boundary=min(set(range(first,first+missing))-set(pool),default=end)
    output=[]
    while not receiver.store.complete:
        n=receiver.store.cursor
        body=receiver.release()
        if n in receiver.cues and n<boundary:
            assert body is None and not receiver.confirm_ad(n+1)
            assert receiver.confirm_ad(n)
            stats['marked_parts_blocked_before_confirmation']+=1
            body=receiver.release()
        if body is None:break
        output.append(int(body))
        receiver.store.commit()
    assert output==list(range(boundary))
    stats['completed' if boundary==end else 'stopped_at_first_missing']+=1
data={'seed':seed,'trials':10000,'scope':'Synthetic metadata and segment order, reduced start threshold. Tests missing history, out-of-order parts, and declared cue interlock. Does not simulate real ad detection, network throughput, browser or speech.','counts':dict(stats)}
Path(sys.argv[1]).write_text(json.dumps(data,indent=2))
print(data)
