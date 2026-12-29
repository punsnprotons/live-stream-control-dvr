"""Seeded logical fault injection on the actual merge and release code.
No socket, media codec, wall-clock or DVR simulation. Six-second symbolic parts.
"""
import sys,random,json,collections,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from trio_receiver import Trio
from test_continuity import part,media,list_of,drain
from types import SimpleNamespace
seed=1294213
rng=random.Random(seed)
count=collections.Counter()
matrix=[]
def run(mask,full):
    count['runs']+=1
    n=900 if full else rng.randrange(18,64)
    start=350 if full else rng.randrange(4,n-4)
    duration=200 if full else rng.randrange(1,n-start+1)
    end=start+duration
    a=Trio(None,0,'t',SimpleNamespace(routes={}))
    if not full:a.store.target=18
    a.local(list_of(0,n,True))
    # Mask bits 1,2,4 denote A, B, C unavailable respectively. Include common losses.
    available=[7]*n
    for i in range(start,end):available[i]=7^mask
    if not full:
        for _ in range(rng.randrange(1,6)):
            pos=rng.randrange(3,n)
            bits=rng.randrange(1,8)
            for i in range(pos,min(n,pos+rng.randrange(1,11))):available[i]&=7^bits
    shuffled=list(range(n))
    rng.shuffle(shuffled)
    peers={'B':dict(tag='t',first=0,items=[]),'C':dict(tag='t',first=0,items=[])}
    for i in shuffled:
        if available[i]&1:a.accept(part(i),media(i),False)
        for label,bit in [('B',2),('C',4)]:
            if available[i]&bit:peers[label]['items'].append((i,6,hashlib.sha256(media(i).body).hexdigest()))
    if not full and rng.random()<.25:
        # Test a failed local link to one of the independent sources.
        k=rng.choice(['B','C'])
        del peers[k]
        count['peer_link_down']+=1
        available=[m & (5 if k=='B' else 3) for m in available]
    corrupt=not full and rng.random()<.04
    if corrupt:
        next(iter(peers.values()))['items'].append((0,6,'0'*64))
    a.sync(peers)
    if corrupt:
        assert a.conflict
        count['rejected_conflict']+=1
        return
    assert not a.conflict
    for i in shuffled:
        if i in a.remote and i not in a.native:
            a.accept(a.remote[i],media(i),True)
            count['logical_repairs']+=1
    assert not a.conflict
    expected=next((i for i,m in enumerate(available) if not m),n)
    out=drain(a.store)
    assert out==list(range(expected)),(mask,start,duration,expected,out)
    assert a.store.complete==(expected==n)
    if full:matrix.append(dict(unavailable=''.join(k for k,b in zip('ABC',[1,2,4]) if b&mask) or 'none',sent=len(out),repaired=len(a.repaired),held=a.store.held))
    else:count['completed' if expected==n else 'held_at_first_gap']+=1

for mask in range(8):run(mask,True)
for i in range(10000):run(rng.randrange(8),False)
report=dict(seed=seed,method='8 x 90-minute symbolic runs, 20-minute outage. 10000 short randomized timelines with overlapping losses, link failures and conflicting hashes. Only reader A assessed. Availability is post-retry. No real packets or DVR.',matrix=matrix,counts=dict(count))
print(report)
Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
