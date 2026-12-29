"""Compare a Mac system output spot check with the same DVR neighbourhood in RAM."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

import numpy as np
from exact_audio import locate, read, compare, RATE
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Source, fetch
from youtube_dvr import prime


def measure(file, boundary):
    out=None if file.endswith('.txt') else read(file)
    source=Source('https://www.youtube.com/watch?v=-PWMxjBgr0k','1080p',True)
    parts=prime(source,source.read(),boundary-8).parts[:16]
    media=[fetch(p) for p in parts]
    ids={p.number:hashlib.sha256(m.body).hexdigest() for p,m in zip(parts,media)}
    b=sp.check_output(['ffmpeg','-nostdin','-loglevel','error','-f','mpegts','-i','pipe:0',
                       '-vn','-ar',str(RATE),'-ac','2','-f','s16le','pipe:1'],
                      input=b''.join(m.body for m in media))
    ref=np.frombuffer(b,'<i2').reshape(-1,2).mean(1)/32768
    if file.endswith('.txt'):
        # 100ms stereo RMS levels from system loopback. One constant offset.
        alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        actual=np.array([-min(62,alphabet.index(c)) for c in Path(file).read_text().strip()])
        pcm=np.frombuffer(b,'<i2').reshape(-1,2).astype(float)/32768
        energy=np.r_[0,np.cumsum(np.mean(pcm**2,axis=1))]
        def trace(k):
            indices=k+np.arange(len(actual)+1)*2400
            return np.maximum(-62,10*np.log10(np.maximum(1e-15,np.diff(energy[indices])/2400)))
        def error(k):
            return np.mean(np.abs(actual-trace(k)))
        best=min(range(0,len(pcm)-2400*len(actual),120),key=error)
        offset=min(range(max(0,best-120),min(len(pcm)-2400*len(actual),best+121)),key=error)
        aligned=trace(offset)
        delta=abs(actual-aligned)
        return dict(blocks=len(actual),sample_offset=offset,join_s=media[8].audio_in-media[0].audio_in-offset/RATE,
                    db_mae=float(delta.mean()),correlation=float(np.corrcoef(actual,aligned)[0,1]),
                    extra_quiet=int(np.sum((actual<-55)&(aligned>-45))),
                    over_3db=np.flatnonzero(delta>3).tolist(),segments=ids,
                    output_db=actual.tolist(),reference_db=aligned.round(2).tolist())
    join=media[8].audio_in-media[0].audio_in
    anchors=[locate(out,ref,i) for i in range(1,int(len(out)/RATE)-1,4)]
    print(anchors,file=sys.stderr)
    pos=join-np.median([a['offset_samples'] for a in anchors])/RATE
    before=int(pos)-1
    after=int(len(out)/RATE-pos)-1
    result=compare(out,ref,float(pos),before,after)
    result['segments']=ids
    return result


if __name__=='__main__':
    print(json.dumps(measure(sys.argv[1],int(sys.argv[2]))))
