import os, glob
import numpy as np
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm

model=sbm.EQTransformer.from_pretrained('stead')

pm=[]; sm=[]
for fn in sorted(glob.glob('/root/data/*.npz')):
    d=np.load(fn,allow_pickle=True)
    data=d['data']; dt=float(d['dt']); fs=1/dt
    chs=[c.strip() for c in str(d.get('channels','')).split(',') if c.strip()]
    idx_map={c[-1].upper():i for i,c in enumerate(chs if len(chs)==3 else ['E','N','Z'])}
    if not all(o in idx_map for o in ['Z','N','E']):
        idx_map={'Z':2,'N':1,'E':0}
    arr=np.stack([data[:,idx_map[o]] for o in ['Z','N','E']],axis=0).astype('float32')
    arr=arr-arr.mean(axis=1,keepdims=True)
    arr=arr/(arr.std(axis=1,keepdims=True)+1e-8)
    st=Stream([Trace(arr[i].copy()) for i in range(3)])
    for tr,comp in zip(st,['Z','N','E']):
        tr.stats.sampling_rate=fs
        tr.stats.starttime=UTCDateTime(0)
        tr.stats.channel=comp
    ann=model.annotate(st)
    p=ann.select(channel='*P')[0].data
    s=ann.select(channel='*S')[0].data
    pm.append(float(p.max())); sm.append(float(s.max()))

pm=np.array(pm); sm=np.array(sm)
print('EQTransformer P max quantiles',np.quantile(pm,[0,0.1,0.25,0.5,0.75,0.9,1]).round(4))
print('EQTransformer S max quantiles',np.quantile(sm,[0,0.1,0.25,0.5,0.75,0.9,1]).round(4))
print('P max <0.15',int((pm<0.15).sum()),'of',len(pm))
print('S max <0.15',int((sm<0.15).sum()),'of',len(sm))
