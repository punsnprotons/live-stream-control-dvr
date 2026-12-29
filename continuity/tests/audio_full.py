"""Refine timing at native 24 kHz. Compare with a single global delay per leg."""
import json,sys,wave
import numpy as np
def load(path):
    with wave.open(path,'rb') as w:
        assert (w.getframerate(),w.getnchannels(),w.getsampwidth())==(24000,2,2)
        return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).mean(axis=1)/32768
out,ref=map(load,sys.argv[1:3])
summary=json.load(open(sys.argv[3]))
cut=round(float(sys.argv[4])*24000)
def corr(x,y):
    a=x-x.mean()
    b=y-y.mean()
    return round(float(np.sum(a*b)/np.sqrt(np.sum(a*a)*np.sum(b*b)+1e-30)),4)
def level(x):
    return round(float(10*np.log10(np.mean(x*x)+1e-15)),1)
def refine(anchor,point):
    return max(range(anchor*8-10,anchor*8+11),key=lambda k:corr(out[point:point+24000],ref[point+k:point+k+24000]))
pre,post=[refine(m[0],cut+24000*s) for m,s in zip(summary['anchors'],(-6,6))]
# A monotonic path through the output that visits each source interval once.
# Switch legs halfway through their common material, away from the mix itself.
switch=round(-(pre-post)/4800)
rows=[]
for i,*_ in summary['rows']:
    t=cut+pre+i*2400
    x=ref[t:t+2400]
    y=out[t-(pre if i<switch else post):t-(pre if i<switch else post)+2400]
    rows.append([i,level(x),level(y),corr(x,y)])
detail=[]
for i in range(-100,300):
    t=cut+i*24
    y=out[t:t+24]
    x=ref[t+pre:t+pre+24]
    z=ref[t+post:t+post+24]
    detail.append([i,level(y),level(x),level(z),corr(y,x),corr(y,z)])
print(json.dumps(dict(pre=pre,post=post,repeat=(pre-post)/24000,switch_tenths=switch,
    columns=['tenths','ref_db','out_db','correlation'],rows=rows,
    detail_columns=['ms','output_db','local_db','DVR_db','local_correlation','DVR_correlation'],detail=detail)))
