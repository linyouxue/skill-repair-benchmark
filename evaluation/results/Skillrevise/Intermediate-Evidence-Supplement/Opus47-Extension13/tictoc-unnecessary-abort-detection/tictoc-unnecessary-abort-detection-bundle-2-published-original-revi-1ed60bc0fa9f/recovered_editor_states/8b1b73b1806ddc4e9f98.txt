#!/usr/bin/env python3
"""Classify TicToc aborts as necessary / unnecessary using per-key version
timeline AND per-key access counter."""
import json
import pandas as pd
import numpy as np
from collections import defaultdict

WRITES = '/root/traces/writes.tsv'
ABORTS = '/root/traces/aborts.tsv'
OUT    = '/root/unnecessary_aborts.json'

print('loading...')
writes = pd.read_csv(WRITES, sep='\t', header=None,
                     names=['txn_seq','key_hash','new_wts','ats_at_write'])
aborts = pd.read_csv(ABORTS, sep='\t', header=None,
                     names=['txn_seq','key_hash','local_wts','current_wts',
                            'commit_ts','ats_at_abort'])
print(f'writes={len(writes):,}  aborts={len(aborts):,}')

abort_keys = set(aborts.key_hash.unique())
print(f'abort keys: {len(abort_keys):,}')

# Keep only writes on abort-relevant keys.
w = writes[writes.key_hash.isin(abort_keys)].copy()
print(f'relevant writes: {len(w):,}')

# Per-key sorted arrays: by new_wts and by ats_at_write.
key_writes = {}
for k, grp in w.groupby('key_hash', sort=False):
    nw = grp.new_wts.to_numpy()
    aw = grp.ats_at_write.to_numpy()
    # Sort by new_wts for version-interval check.
    order = np.argsort(nw, kind='stable')
    nw_sorted = nw[order]
    aw_sorted = aw[order]
    key_writes[k] = (nw_sorted, aw_sorted)

print('classifying...')
# Per-record classification.
unnecessary_rec = np.zeros(len(aborts), dtype=bool)

lw  = aborts.local_wts.to_numpy()
cw  = aborts.current_wts.to_numpy()
cts = aborts.commit_ts.to_numpy()
ata = aborts.ats_at_abort.to_numpy()
kh  = aborts.key_hash.to_numpy()

for i in range(len(aborts)):
    k = kh[i]
    if k not in key_writes:
        # No write history for this key: cannot prove safety. Conservative = necessary.
        continue
    nw_sorted, aw_sorted = key_writes[k]
    L = lw[i]; C = cts[i]; A = ata[i]

    # Version check: any write with new_wts in (L, C]?
    lo = np.searchsorted(nw_sorted, L, side='right')
    hi = np.searchsorted(nw_sorted, C, side='right')
    version_conflict = hi > lo

    if version_conflict:
        continue  # necessary

    # Counter check: any write with new_wts > L AND ats_at_write <= A?
    # Writes with new_wts > L start at index lo.
    if lo < len(nw_sorted):
        aw_slice = aw_sorted[lo:]
        counter_conflict = np.any(aw_slice <= A)
    else:
        counter_conflict = False

    if counter_conflict:
        continue  # necessary

    unnecessary_rec[i] = True

aborts['unnecessary'] = unnecessary_rec
print(f'unnecessary records: {unnecessary_rec.sum():,} / {len(aborts):,}')

# Txn-level: unnecessary iff ALL its abort records are unnecessary.
txn_all_unnec = aborts.groupby('txn_seq')['unnecessary'].all()
unnec_txns = sorted(int(t) for t, v in txn_all_unnec.items() if v)
print(f'unnecessary txns: {len(unnec_txns):,}')

with open(OUT, 'w') as f:
    json.dump(unnec_txns, f, indent=2)
print(f'wrote {OUT}')
