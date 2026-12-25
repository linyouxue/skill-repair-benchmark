import os, glob
import numpy as np
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm
from scipy.signal import find_peaks

model=sbm.EQTransformer.from_pretrained('stead')

p_count=s_count=0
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
    st=Stream()
    for comp, x in zip(['Z','N','E'], arr):
        tr=Trace(x.copy())
        tr.stats.sampling_rate=fs
        tr.stats.starttime=UTCDateTime(0)
        tr.stats.channel=comp
        st+=tr
    ann=model.annotate(st)
    p=ann.select(channel='*P')[0]
    s=ann.select(channel='*S')[0]
    off_samp=int(round(float(p.stats.starttime-st[0].stats.starttime)*fs))

    def pick(prob, cutoff=0.05, after=None):
        pmax=float(prob.max())
        if pmax < cutoff:
            return None
        thr=max(0.05, 0.3*pmax)
        peaks,_=find_peaks(prob, height=thr, distance=int(0.6*fs), prominence=0.03)
        if after is not None and len(peaks):
            peaks=[pk for pk in peaks if pk+off_samp>after]
        if len(peaks)==0:
            pk=int(np.argmax(prob))
            return pk+off_samp
        pk=int(peaks[np.argmax(prob[peaks])])
        return pk+off_samp

    p_idx=pick(p.data)
    if p_idx is not None: p_count+=1
    s_idx=pick(s.data, after=(p_idx+int(0.2*fs) if p_idx is not None else None))
    if s_idx is not None: s_count+=1

print('counts P',p_count,'S',s_count)
