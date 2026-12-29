"""Align a switched loopback and an independent official replay without editing either.
One global offset, no dynamic time warping. Prints numbers only. Requires NumPy.
"""
import argparse,json,wave
from pathlib import Path
import numpy as np
RATE=24000

def read(path):
    with wave.open(str(path),'rb') as wav:
        if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate())!=(2,2,RATE):
            raise ValueError('Expected 24kHz stereo PCM16')
        return np.frombuffer(wav.readframes(wav.getnframes()),'<i2').reshape(-1,2).mean(1)/32768

def coefficient(x,y):
    a=x-x.mean()
    b=y-y.mean()
    return float((a*b).sum()/np.sqrt((a*a).sum()*(b*b).sum()+1e-30))

def locate(out,ref,pos):
    # FFT over a wide search, then refine the best location at native resolution.
    start=round(pos*RATE)
    clip=out[start:start+RATE*2]
    if start<0 or len(clip)!=RATE*2:raise ValueError('Output recording too short')
    query=clip.reshape(-1,8).mean(1)
    query-=query.mean()
    y=ref[:len(ref)//8*8].reshape(-1,8).mean(1)
    n=len(query)
    size=1 << (len(y)+n-1).bit_length()
    ab=np.fft.irfft(np.fft.rfft(y,size)*np.fft.rfft(query[::-1],size),size)[n-1:len(y)]
    def moving(a):
        s=np.cumsum(np.r_[0.,a])
        return s[n:]-s[:-n]
    denom=(moving(y*y)-moving(y)**2/n)*np.sum(query**2)
    j=int(np.argmax(ab/np.sqrt(np.maximum(denom,1e-20))))*8
    best=max((coefficient(clip,ref[k:k+len(clip)]),k) for k in range(max(0,j-12),min(len(ref)-len(clip),j+12)+1))
    return {'at':pos,'offset_samples':best[1]-start,'match':round(best[0],6)}

def compare(out,ref,position,before=25,after=90):
    anchors=[locate(out,ref,position+i) for i in range(-before,after-1,5)]
    good=[x['offset_samples'] for x in anchors if x['match']>=.85]
    if len(good)<2:raise ValueError('No usable audio alignment')
    offset=int(np.median(good))
    first=round((position-before)*RATE)
    last=first+(before+after)*RATE
    if first<0 or first+offset<0 or last>len(out) or last+offset>len(ref):
        raise ValueError('Insufficient recorded overlap')
    a,b=out[first:last],ref[first+offset:last+offset]
    # Keep the same offset for every interval, including pauses.
    def score(x,y):
        level=lambda z:10*np.log10(np.mean(z*z,axis=1)+1e-15)
        lx,ly=level(x),level(y)
        x=x-x.mean(1,keepdims=True)
        y=y-y.mean(1,keepdims=True)
        corr=(x*y).sum(1)/np.sqrt((x*x).sum(1)*(y*y).sum(1)+1e-30)
        return corr,lx,ly
    raw,lo,lr=score(a.reshape(-1,2400),b.reshape(-1,2400))
    # Independent audio devices can start between samples. Estimate ONE
    # sub-sample delay from the cross-spectrum of the entire comparison.
    # Never change the rate or fit separate delays to individual intervals.
    x_spec=np.fft.rfft(a.reshape(-1,RATE),axis=1)
    y_spec=np.fft.rfft(b.reshape(-1,RATE),axis=1)
    cross=(x_spec*y_spec.conj()).sum(0)
    omega=np.arange(len(cross))*2*np.pi/RATE
    weight=np.abs(cross)
    frac=float(np.sum(np.angle(cross)*omega*weight)/max(1e-20,np.sum(omega**2*weight)))
    if abs(frac)>.5:raise ValueError('Ambiguous sub-sample alignment')
    shifted=np.fft.irfft(np.fft.rfft(b)*np.exp(2j*np.pi*frac*np.fft.rfftfreq(len(b))),n=len(b))
    c,_,_=score(a.reshape(-1,2400),shifted.reshape(-1,2400))
    silent=(lo<=-149)&(lr<=-149)
    _,x,y=score(a.reshape(-1,240),b.reshape(-1,240))
    bad=(c<.85)&~silent
    extra=(x< -55)&(y> -45)
    return dict(sample_rate=RATE,anchors=anchors,offset_samples=offset,seconds=before+after,
        before=before,after=after,absolute_time_of_join=position,
        offset_spread_samples=max(good)-min(good),unmatched_anchors=len(anchors)-len(good),
        fractional_delay_samples=frac,raw_matched=int((raw>=.85).sum()),
        raw_low=int((raw<.85).sum()),both_silent=int(silent.sum()),
        windows=len(c),matched=int((~bad).sum()),min_match=round(float(c[~silent].min()),6),
        median_match=round(float(np.median(c)),6),extra_quiet_10ms_bins=int(extra.sum()),
        weakest=[round(float(lo.min()),2),round(float(lr.min()),2)],
        columns=['relative_time_s','correlation','output_dBFS','reference_dBFS','raw_correlation'],
        rows=[[round(i/10-before,1),round(float(r),6),round(float(lo[i]),2),round(float(lr[i]),2),round(float(raw[i]),6)] for i,r in enumerate(c)])

if __name__=='__main__':
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('output',type=Path)
    cmd.add_argument('reference',type=Path)
    cmd.add_argument('join',type=float,help='Seconds from recording start to first recovered segment')
    cmd.add_argument('--before',type=int,default=25)
    cmd.add_argument('--after',type=int,default=90)
    args=cmd.parse_args()
    print(json.dumps(compare(read(args.output),read(args.reference),args.join,args.before,args.after)))
