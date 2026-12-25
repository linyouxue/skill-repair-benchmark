import numpy as np, glob, os
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm
from scipy.signal import find_peaks

fn='/root/data/NP.1582..HN.0369499.npz'
d=np.load(fn,allow_pickle=True)
data=d['data']; dt=float(d['dt']); fs=1/dt
chstr=str(d['channels']); chs=[c.strip() for c in chstr.split(',')]
idx_map={c[-1].upper():i for i,c in enumerate(chs)}
order=['Z','N','E']
arr=np.stack([data[:,idx_map.get(o,0)] for o in order],axis=0)

st=Stream()
for comp, x in zip(order, arr):
    tr=Trace(x.astype('float32').copy())
    tr.stats.sampling_rate=fs
    tr.stats.starttime=UTCDateTime(0)
    tr.stats.channel=comp
    st+=tr

for Model,pre in [(sbm.PhaseNet,'stead'),(sbm.EQTransformer,'stead')]:
    print('\n==',Model.__name__,'==')
    m=Model.from_pretrained(pre)
    ann=m.annotate(st)
    print('ann ntr',len(ann),'t0',ann[0].stats.starttime,'n',ann[0].stats.npts)
    p=ann.select(channel='*P')[0].data
    s=ann.select(channel='*S')[0].data
    off_samp=int(round((ann[0].stats.starttime-UTCDateTime(0))*fs))
    for ph,prob in [('P',p),('S',s)]:
        peaks,_=find_peaks(prob,height=0.1,distance=int(0.5*fs))
        print(ph,'max',float(prob.max()),'npeaks',len(peaks))
        if len(peaks):
            best=peaks[prob[peaks].argmax()]
            print(' best',best,'-> orig',best+off_samp,'score',float(prob[best]))
