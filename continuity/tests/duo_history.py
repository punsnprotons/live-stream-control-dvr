"""Accelerated real YouTube DVR gap audit. No playback, device changes or media files."""
import concurrent.futures as cf
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Source, fetch, media_command, Playlist
from dvr_receiver import DvrTrio
from trio_receiver import Partners
from youtube_dvr import prime, repair


def decoded(media):
    # Stream to a single, continuously primed AAC decoder. Hash every sample,
    # including partial final blocks, independently of the receiver.
    cmd=[*media_command('ffmpeg'),'-loglevel','error','-nostdin','-f','mpegts','-i','pipe:0',
         '-map','0:a:0','-vn','-ar','44100','-ac','2','-f','s16le','pipe:1']
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        def feed():
            with p.stdin:
                for b in media:p.stdin.write(b)
        with cf.ThreadPoolExecutor(1) as pool:
            task=pool.submit(feed)
            hashes=[]
            while True:
                b=p.stdout.read(17640)
                if not b:break
                hashes.append(hashlib.sha256(b).digest())
            task.result()
        if p.wait():raise RuntimeError('Audio decode failed')
    return hashes


def get(part):
    for i in range(4):
        try:return fetch(part)
        except Exception:
            if i==3:raise
            time.sleep(1)


def audit(url,dest):
    origin=Source(url,'1080p',True)
    live=origin.read()
    head=live.parts[0].number
    first=head-708
    parts=prime(origin,live,first).parts
    if any(p.seconds!=5 for p in parts):raise ValueError('Expected five-second media')
    plan={p.number:p for p in parts}
    last=live.parts[-1].number
    # Separate resolution, download and AAC decode for the uninterrupted reference.
    other=Source(url,'1080p',True)
    refparts=prime(other,other.read(),first).parts
    assert refparts[0].number==first and refparts[-1].number>=last
    cases=[(30,29),(22,25),(15,17),(15,35),(30,5),(30,10),(30,20)]
    manifests={}
    for gap in [c[1] for c in cases]:
        cut=head-12*gap
        m=get(plan[cut-1])
        recovered=repair(origin,cut,{cut-1:(5,hashlib.sha256(m.body).hexdigest())},plan[cut].utc)
        manifests[gap]={p.number:p for p in recovered if p.number<head}
        assert list(manifests[gap])==list(range(cut,head))
        print('Verified DVR manifest for',gap,'minute gap',flush=True)
    # Reuse downloads across overlapping scenarios only after checking that the
    # independently recovered playlists agree on sequence and absolute times.
    largest=manifests[35]
    for manifest in manifests.values():
        for n,p in manifest.items():
            assert abs(p.utc-largest[n].utc)<.002 and p.seconds==largest[n].seconds
    with cf.ThreadPoolExecutor(6) as pool:
        def ordered(seq):
            for j in range(0,len(seq),12):
                if j%60==0:print('Fetched',j,'of',len(seq),flush=True)
                yield from pool.map(get,seq[j:j+12])
        refhash=[]
        def reference():
            for m in ordered([p for p in refparts if p.number<=last]):
                refhash.append(hashlib.sha256(m.body).digest())
                yield m.body
        expected=decoded(reference())
        data=list(ordered([largest.get(p.number,p) for p in parts]))
    assert len(expected)>35000 and len(data)==len(refhash)
    assert [hashlib.sha256(m.body).digest() for m in data]==refhash
    report=dict(mode='accelerated solo overlapping live DVR windows, one Mac, no audio device',segments=len(data),blocks=len(expected),cases=[])
    for reserve,minutes in cases:
        cut=head-minutes*12
        begin=cut-reserve*12
        peer=Partners({})
        n=DvrTrio(origin,begin,'audit',peer,target=reserve*60)
        n.exact_dvr=True
        n.independent=True
        n.local(Playlist([plan[i] for i in range(begin,cut)],False,''))
        for i in range(begin,cut):n.accept(plan[i],data[i-first],False)
        assert n.store.ready()==(reserve*60,cut)
        n.local(live)
        for p in live.parts:n.accept(p,data[p.number-first],False)
        assert n.store.ready()[1]==cut
        def playout():
            # Same prefix in every comparison keeps AAC decoder history identical.
            for i in range(first,begin):yield data[i-first].body
            for i in range(begin,cut):
                yield n.release()
                n.store.commit()
            assert n.release() is None and n.store.held
            for i,p in reversed(list(manifests[minutes].items())):
                n.store.plan[i]=p
                n.history.add(i)
                n.accept(p,data[i-first],False)
            for i in range(cut,last+1):
                assert n.store.cursor==i
                b=n.release()
                if b is None:raise ValueError('Gap at '+str(i))
                yield b
                n.store.commit()
        actual=decoded(playout())
        peer.close()
        assert actual==expected and not n.conflict
        report['cases'].append(dict(reserve_minutes=reserve,missing_minutes=minutes,
                                     repaired=len(n.restored),pcm_mismatches=0))
        print(report['cases'][-1],flush=True)
    dest.write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    audit(sys.argv[1],Path(sys.argv[2]))
