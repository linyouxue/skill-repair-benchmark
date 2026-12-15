import os
import glob
import csv
import numpy as np
from obspy import Trace, Stream, UTCDateTime
import seisbench.models as sbm

DATA_DIR = "/root/data"
OUT_CSV = "/root/results.csv"

P_THRESHOLD = 0.1
S_THRESHOLD = 0.1

model = sbm.PhaseNet.from_pretrained("original")
model.eval()

files = sorted(glob.glob(os.path.join(DATA_DIR, "*.npz")))
print(f"Found {len(files)} files")

rows = []

for fp in files:
    name = os.path.basename(fp)
    f = np.load(fp, allow_pickle=True)
    data = f["data"].astype(np.float32)  # (12000, 3)
    dt = float(f["dt"])
    sr = 1.0 / dt
    n_samples = data.shape[0]
    channels_str = str(f["channels"])
    channels = [c for c in channels_str.split(",") if c]

    # Determine which columns actually contain data.
    # Common cases:
    #  - 3 channels listed (e.g. "DPE,DPN,DPZ"): all 3 columns valid
    #  - 1 channel listed (e.g. "EHZ"): data is in a single column; others are zero
    col_std = data.std(axis=0)
    nonzero_cols = np.where(col_std > 0)[0]

    if len(channels) == len(nonzero_cols):
        # Map listed channels in order to the nonzero columns in order
        used_cols = list(nonzero_cols)
        used_channels = channels
    elif len(channels) == data.shape[1]:
        # All columns listed; use all
        used_cols = list(range(data.shape[1]))
        used_channels = channels
    else:
        # Fallback: pair listed channels to first N nonzero columns
        used_cols = list(nonzero_cols)[: len(channels)]
        used_channels = channels[: len(used_cols)]

    # Per-trace normalization to std ~ 1 across used channels
    stacked = np.concatenate([data[:, c] for c in used_cols])
    s = float(stacked.std())
    scale = 1.0 / max(s, 1e-30) if s < 1e-3 else 1.0

    traces = []
    for ch_name, col in zip(used_channels, used_cols):
        d = data[:, col] * scale
        tr = Trace(data=np.ascontiguousarray(d, dtype=np.float32))
        tr.stats.network = str(f["network"]) if "network" in f.files else "XX"
        tr.stats.station = str(f["station"]) if "station" in f.files else "STA"
        tr.stats.channel = ch_name
        tr.stats.sampling_rate = sr
        tr.stats.starttime = UTCDateTime(0)
        traces.append(tr)
    stream = Stream(traces)

    out = model.classify(stream, P_threshold=P_THRESHOLD, S_threshold=S_THRESHOLD)
    picks = out.picks if hasattr(out, "picks") else out[0]

    t0 = stream[0].stats.starttime
    kept = 0
    for pk in picks:
        idx = int(round((pk.peak_time - t0) * sr))
        if 0 <= idx < n_samples:
            rows.append((name, pk.phase, idx))
            kept += 1

    print(f"{name}: ch={used_channels} nonzero_cols={list(nonzero_cols)} scale={scale:.2e} picks={kept}")

with open(OUT_CSV, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["file_name", "phase", "pick_idx"])
    for r in rows:
        w.writerow(r)

print(f"Wrote {len(rows)} picks to {OUT_CSV}")
