"""Synthetic exact DVR trials using the production scheduler and order checks."""
import json,random,sys
from collections import Counter
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Playlist,Source,Media
from dvr_receiver import DvrTrio
from test_exact import live
import youtube_dvr

def packet(i):
    return Media(str(i).encode(),i*5,i*5+5,i*5,i*5+5,(1920,1080))

class Jobs:
    def submit(self,fn,*args):
        f=Future()
        if fn==youtube_dvr.repair:
            try:f.set_result(fn(*args))
            except ValueError as e:f.set_exception(e)
        return f

def trial(rng,reason):
    gap=rng.randrange(1,355)
    s=Source('https://youtu.be/abcdefghijk',youtube=True)
    n=DvrTrio(s,0,'fixture',SimpleNamespace(routes={}))
    n.exact_dvr=True
    order=list(range(360))
    rng.shuffle(order)
    n.local(Playlist([live(i) for i in range(360)],False,''))
    for i in order:n.accept(live(i),packet(i),False)
    assert n.store.ready()[0]==1800 and n.release()==b'0'
    n.store.commit()
    head=360+gap
    post=Playlist([live(i) for i in range(head,head+6)],False,'')
    n.local(post)
    for i in range(head,head+6):n.accept(live(i),packet(i),False)
    if reason=='wrong clock':n.bounds[360]=(0,True)
    if reason=='wrong stream':n.hashes[359]='wrong'
    if reason=='no DVR':post=replace(post,complete=True)
    if reason=='changing addresses':post.parts[2]=replace(post.parts[2],url='https://example.org/')
    with patch.object(Source,'read',lambda source:post):
        n.schedule(Jobs(),1)
        n.schedule(Jobs(),2)
    assert not n.rewind
    numbers=list(n.history)
    rng.shuffle(numbers)
    hole=rng.randrange(360,head)
    for i in numbers:
        m=packet(i)
        if i==hole:
            if reason=='hole':continue
            if reason=='bad audio':m=replace(m,audio_in=m.audio_in+.2)
        n.accept(n.direct[i],m,False)
    end=head+6 if reason=='intact' else hole if reason in ('hole','bad audio') else 360
    assert n.store.ready()[1]==end
    # Move to the last contiguous pre-cut segment without quadratic playout.
    for i in range(1,359):
        assert n.store.cursor==i
        n.store.commit()
    expected=359
    while expected<end:
        assert n.release()==str(expected).encode()
        n.store.commit()
        expected+=1
    assert n.release() is None
    return gap

if __name__=='__main__':
    seed=12803
    rng=random.Random(seed)
    categories=['intact','wrong clock','wrong stream','no DVR','changing addresses','hole','bad audio']
    counts=Counter()
    with patch.object(youtube_dvr,'check_dvr',lambda source:None),patch.object(youtube_dvr,'fetch',lambda p:packet(p.number)):
        gaps=[]
        for i in range(1400):
            case=categories[i%len(categories)]
            gaps.append(trial(rng,case))
            counts[case]+=1
    print(json.dumps(dict(seed=seed,synthetic=True,scenarios_passed=counts,missing_seconds_range=[min(gaps)*5,max(gaps)*5])))
