"""Positive and negative controls for the full-reserve rehearsal audio check."""
import numpy as np
from exact_audio import RATE,compare
rng=np.random.default_rng(4552)
reference=rng.normal(0,.1,RATE*32)
base=reference[RATE:31*RATE].copy()
for case in ('clean','skip','repeat','drop','short dropout'):
    out=base.copy()
    j=RATE*15
    if case=='skip':out[j:]=reference[j+2*RATE:]
    if case=='repeat':out[j:]=reference[j:30*RATE]
    if case=='drop':out[j:j+RATE]=0
    if case=='short dropout':out[j:j+RATE//25]=0
    s=compare(out,reference,15,10,10)
    print(case,s['matched'],s['offset_spread_samples'],s['extra_quiet_10ms_bins'])
    if case=='clean':
        assert s['matched']==s['windows'] and s['offset_samples']==RATE and not s['offset_spread_samples']
    elif case in ('skip','repeat'):assert s['offset_spread_samples']==RATE
    else:assert s['extra_quiet_10ms_bins']>0 and s['matched']<s['windows']
