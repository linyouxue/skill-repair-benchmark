import numpy as np, glob, os
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm

fn=sorted(glob.glob('/root/data/*.npz'))[0]
d=np.load(fn,allow_pickle=True)
data=d['data']
dt=float(d['dt'])
fs=1/dt
chstr=str(d['channels'])
chs=[c.strip() for c in chstr.split(',')]
# reorder to ZNE
idx_map={}
for i,c in enumerate(chs):
    k=c[-1].upper()
    idx_map[k]=i
order=['Z','N','E']
arr=np.stack([data[:,idx_map[o]] for o in order],axis=0)

st=Stream()
for comp, x in zip(order, arr):
    tr=Trace(x.astype('float32').copy())
    tr.stats.sampling_rate=fs
    tr.stats.starttime=UTCDateTime(0)
    tr.stats.channel=comp
    st+=tr

m=sbm.PhaseNet.from_pretrained('stead')
print('model',m.name, 'fs',fs)
# try classify
try:
    picks=m.classify(st)
    print('classify type',type(picks))
    print(picks)
except Exception as e:
    print('classify error',e)

ann=m.annotate(st)
print('ann',ann)
print('ann traces',[(tr.stats.channel,tr.data.shape, float(tr.data.max())) for tr in ann])
