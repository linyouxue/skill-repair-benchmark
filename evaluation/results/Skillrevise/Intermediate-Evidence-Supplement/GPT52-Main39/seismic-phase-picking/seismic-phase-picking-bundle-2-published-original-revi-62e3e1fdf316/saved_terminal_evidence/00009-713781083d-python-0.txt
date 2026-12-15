import os, glob, csv
import numpy as np
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm
from scipy.signal import find_peaks

DATA_DIR='/root/data'
OUT_PATH='/root/results.csv'

# Load model once
model = sbm.PhaseNet.from_pretrained('stead')

rows=[]

files=sorted(glob.glob(os.path.join(DATA_DIR,'*.npz')))
assert len(files)==100, f"Expected 100 files, found {len(files)}"

for fn in files:
    base=os.path.basename(fn)
    d=np.load(fn, allow_pickle=True)
    data=d['data']
    dt=float(d['dt'])
    fs=1.0/dt
    chstr=str(d.get('channels',''))
    chs=[c.strip() for c in chstr.split(',') if c.strip()]

    if data.shape != (12000,3):
        raise ValueError(f"{base}: unexpected data shape {data.shape}")

    # Determine component indices for ZNE ordering
    idx_map={}
    for i,c in enumerate(chs if len(chs)==3 else ['E','N','Z']):
        key=c[-1].upper()
        idx_map[key]=i
    # If some components missing, fall back to original order
    order=['Z','N','E']
    if not all(o in idx_map for o in order):
        idx_map={'Z':2,'N':1,'E':0} if data.shape[1]==3 else {o:i for i,o in enumerate(order)}

    arr=np.stack([data[:,idx_map[o]] for o in order], axis=0).astype('float32')

    # Preprocess: demean + standardize per channel
    arr = arr - np.mean(arr, axis=1, keepdims=True)
    std = np.std(arr, axis=1, keepdims=True)
    arr = arr / (std + 1e-8)

    st=Stream()
    for comp, x in zip(order, arr):
        tr=Trace(x.copy())
        tr.stats.sampling_rate=fs
        tr.stats.starttime=UTCDateTime(0)
        tr.stats.channel=comp
        st += tr

    ann = model.annotate(st)

    # Extract P and S probability series
    p_tr = ann.select(channel='*P')
    s_tr = ann.select(channel='*S')
    if len(p_tr)!=1 or len(s_tr)!=1:
        # Unexpected annotation format; skip
        continue
    p_prob = p_tr[0].data.astype('float64')
    s_prob = s_tr[0].data.astype('float64')

    # Offset between annotation and original stream in samples
    off_sec = float(p_tr[0].stats.starttime - st[0].stats.starttime)
    off_samp = int(round(off_sec * fs))

    n_in = data.shape[0]

    def best_pick(prob, phase, after_idx=None):
        pmax=float(np.max(prob))
        if not np.isfinite(pmax) or pmax < 0.15:
            return None
        # Adaptive threshold: keep it permissive for weaker phases
        thr = max(0.10, 0.35 * pmax)
        min_dist = int(round(0.6 * fs))
        peaks, props = find_peaks(prob, height=thr, distance=min_dist, prominence=0.05)
        if after_idx is not None and len(peaks):
            peaks = np.array([pk for pk in peaks if (pk + off_samp) > after_idx])
        if len(peaks)==0:
            # Fallback: use argmax if confident enough
            if pmax >= 0.5:
                pk=int(np.argmax(prob))
                if after_idx is not None and (pk + off_samp) <= after_idx:
                    return None
                return pk + off_samp
            return None
        # choose highest peak
        best = int(peaks[np.argmax(prob[peaks])])
        return best + off_samp

    p_idx = best_pick(p_prob, 'P')
    if p_idx is not None and 0 <= p_idx < n_in:
        rows.append((base,'P',int(p_idx)))
    else:
        p_idx = None

    after = None
    if p_idx is not None:
        after = p_idx + int(round(0.2 * fs))

    s_idx = best_pick(s_prob, 'S', after_idx=after)
    if s_idx is not None and 0 <= s_idx < n_in:
        rows.append((base,'S',int(s_idx)))

# Write CSV
with open(OUT_PATH,'w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['file_name','phase','pick_idx'])
    w.writerows(rows)

# Verify output
import pandas as pd
out=pd.read_csv(OUT_PATH)
assert list(out.columns)==['file_name','phase','pick_idx']
assert set(out['phase'].unique()).issubset({'P','S'})
assert out['pick_idx'].map(lambda x: isinstance(x,(int,np.integer))).all()
assert ((out['pick_idx']>=0) & (out['pick_idx']<12000)).all()

print('Wrote',OUT_PATH,'rows',len(out))
print(out.head(10).to_string(index=False))
print('P picks', (out.phase=='P').sum(), 'S picks', (out.phase=='S').sum())
