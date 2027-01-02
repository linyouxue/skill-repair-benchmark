---
name: seisbench-model-api
description: An overview of the core model API of SeisBench, a Python framework for training and applying machine learning algorithms to seismic data. It is useful for annotating waveforms using pretrained SOTA ML models, for tasks like phase picking, earthquake detection, waveform denoising and depth estimation. For any waveform, you can manipulate it into an obspy stream object and it will work seamlessly with seisbench models.
---

# SeisBench Model API

## Installing SeisBench
The recommended way is installation through pip. Simply run:
```
pip install seisbench
```

## Overview

SeisBench offers the abstract class `WaveformModel` that every SeisBench model should subclass. This class offers two core functions, `annotate` and `classify`. Both of the functions are automatically generated based on configurations and submethods implemented in the specific model.

The `SeisBenchModel` bridges the gap between the pytorch interface of the models and the obspy interface common in seismology. It automatically assembles obspy streams into pytorch tensors and reassembles the results into streams. It also takes care of batch processing. Computations can be run on GPU by simply moving the model to GPU.

The `annotate` function takes an obspy stream object as input and returns annotations as stream again. For example, for picking models the output would be the characteristic functions, i.e., the pick probabilities over time.

```python
stream = obspy.read("my_waveforms.mseed")
annotations = model.annotate(stream)  # Returns obspy stream object with annotations
```

The `classify` function also takes an obspy stream as input, but in contrast to the `annotate` function returns discrete results. The structure of these results might be model dependent. For example, a pure picking model will return a list of picks, while a picking and detection model might return a list of picks and a list of detections.

```python
stream = obspy.read("my_waveforms.mseed")
outputs = model.classify(stream)  # Returns a list of picks
print(outputs)
```

Both `annotate` and `classify` can be supplied with waveforms from multiple stations at once and will automatically handle the correct grouping of the traces. For details on how to build your own model with SeisBench, check the documentation of `WaveformModel`. For details on how to apply models, check out the Examples.

## Loading Pretrained Models

For annotating waveforms in a meaningful way, trained model weights are required. SeisBench offers a range of pretrained model weights through a common interface. Model weights are downloaded on the first use and cached locally afterwards. For some model weights, multiple versions are available. For details on accessing these, check the documentation at `from_pretrained`.

```python
import seisbench.models as sbm

sbm.PhaseNet.list_pretrained()                  # Get available models
model = sbm.PhaseNet.from_pretrained("original")  # Load the original model weights released by PhaseNet authors
```

Pretrained models can not only be used for annotating data, but also offer a great starting point for transfer learning.

## Speeding Up Model Application

When applying models to large datasets, run time is often a major concern. Here are a few tips to make your model run faster:

- **Run on GPU.** Execution on GPU is usually faster, even though exact speed-ups vary between models. However, we note that running on GPU is not necessarily the most economic option. For example, in cloud applications it might be cheaper (and equally fast) to pay for a handful of CPU machines to annotate a large dataset than for a GPU machine.

- **Use a large `batch_size`.** This parameter can be passed as an optional argument to all models. Especially on GPUs, larger batch sizes lead to faster annotations. As long as the batch fits into (GPU) memory, it might be worth increasing the batch size.

- **Compile your model (torch 2.0+).** If you are using torch in version 2.0 or newer, compile your model. It's as simple as running `model = torch.compile(model)`. The compilation will take some time but if you are annotating large amounts of waveforms, it should pay off quickly. Note that there are many options for compile that might influence the performance gains considerably.

- **Use asyncio interface.** Load data in parallel while executing the model using the asyncio interface, i.e., `annotate_asyncio` and `classify_asyncio`. This is usually substantially faster because data loading is IO-bound while the actual annotation is compute-bound.

- **Manual resampling.** While SeisBench can automatically resample the waveforms, it can be faster to do the resampling manually beforehand. SeisBench uses obspy routines for resampling, which (as of 2023) are not parallelised. Check the required sampling rate with `model.sampling_rate`. Alternative routines are available, e.g., in the Pyrocko library.

## Models Integrated into SeisBench

You don't have to build models from scratch if you don't want to. SeisBench integrates the following notable models from the literature for you to use. Again, as they inherit from the common SeisBench model interface, all these deep learning models are constructed through PyTorch. Where possible, the original trained weights are imported and made available. These can be accessed via the `from_pretrained` method.

| Integrated Model | Task |
|------------------|------|
| `BasicPhaseAE` | Phase Picking |
| `CRED` | Earthquake Detection |
| `DPP` | Phase Picking |
| `DepthPhaseNet` | Depth estimation from depth phases |
| `DepthPhaseTEAM` | Depth estimation from depth phases |
| `DeepDenoiser` | Denoising |
| `SeisDAE` | Denoising |
| `EQTransformer` | Earthquake Detection/Phase Picking |
| `GPD` | Phase Picking |
| `LFEDetect` | Phase Picking (Low-frequency earthquakes) |
| `OBSTransformer` | Earthquake Detection/Phase Picking |
| `PhaseNet` | Phase Picking |
| `PhaseNetLight` | Phase Picking |
| `PickBlue` | Earthquake Detection/Phase Picking |
| `Skynet` | Phase Picking |
| `VariableLengthPhaseNet` | Phase Picking |

Currently integrated models are capable of earthquake detection and phase picking, waveform denoising, depth estimation, and low-frequency earthquake phase picking. Furthermore, with SeisBench you can build ML models to perform general seismic tasks such as magnitude and source parameter estimation, hypocentre determination etc.

## Best Practices
- If the waveform data happen to be extremely small in scale (`<=1e-10`), there might be risk of numerical instability. It is acceptable to increase the value first (by multiplying a large number like `1e10`) before normalization or passing to the model.

- Although the seisbench model API will normalize the waveform for you, it is still highly suggested to apply normalization yourself. Since seisbench's normalization scheme uses an epsilon `(waveform - mean(waveform)) / (std(waveform) + epsilon)`, for extremely small values (such as `<=1e-10`), their normalization can destroy the signals in the waveform.

- The seisbench model API can process a stream of waveform data of arbitrary length. Hence, it is not necessary to segment the data yourself. In addition, you should not assume a stream of waveform can only contain one P-wave and one S-wave. It is the best to treat the stream like what it is: a stream of continuous data.



## SkillsBench: seismic-phase-picking (NPZ → SeisBench → /root/results.csv)

This section is a benchmark-ready, copy/paste workflow for the SkillsBench task where each input file is an NPZ in `/root/data/*.npz` containing:
- `data`: waveform array (typically `npts × 3`)
- `dt`: sampling interval in seconds
- `channels`: comma-separated channel names (e.g., `DPE,DPN,DPZ`)

You must write `/root/results.csv` with **exactly** these columns: `file_name,phase,pick_idx`.
- `phase` must be `P` or `S`.
- `pick_idx` must be a 0-based integer index into the **original NPZ sampling**.
- The verifier fails immediately if `/root/results.csv` is missing — always create it, even if empty.

### Recommended pretrained picker
- Strong, fast default on CPU: `PhaseNet` (pretrained: `original`)
- Alternative (slower, sometimes stronger S picks): `EQTransformer`

List available weights:
```python
import seisbench.models as sbm
print(sbm.PhaseNet.list_pretrained())
print(sbm.EQTransformer.list_pretrained())
```

### Which API to use (annotate vs classify)
For this benchmark, prefer `model.annotate(stream)`:
- It returns an ObsPy `Stream` of **probability traces over time** (characteristic functions).
- You can apply your own thresholds and keep **at most one P and one S** per file (avoids precision collapse from many low-confidence picks).
- You can safely map picks back to original NPZ indices even if the model internally resamples.

`model.classify(stream)` can also work (it returns discrete picks), but you still need to filter down to at most one P/S and map times → indices. The exact pick object fields can vary by model/version; inspect with `type(picks[0])`, `dir(picks[0])`, or `vars(picks[0])`.

### Input stream expectations (metadata + component order)
Build a 3-trace `obspy.Stream`:
- one `Trace` per component,
- `trace.stats.sampling_rate = 1/dt`,
- `trace.stats.starttime = UTCDateTime(0)` (any consistent reference works),
- `trace.stats.channel` set to the component code.

Component order matters for many pickers. If your channels end in `Z`, `N`, `E` (e.g., `DPZ,DPN,DPE`), reorder to **Z,N,E** before creating traces.

### What SeisBench handles internally (important for index mapping)
SeisBench models typically:
- normalize internally,
- may resample to `model.sampling_rate`.

Therefore, the annotation traces returned by `annotate()` can have a **different** `stats.sampling_rate` than your original NPZ. Do **not** treat annotation sample indices as NPZ indices. Convert via time:
- `pick_time = ann_start + i / ann_sr`
- `pick_idx = round((pick_time - t0) / dt_original)` and clip to `[0, npts-1]`.

### Discrete pick strategy (default aimed at good F1)
A conservative, benchmark-friendly default:
- Apply per-phase probability thresholds (`P_THRESH`, `S_THRESH`).
- Keep **only the strongest** P peak and strongest S peak above threshold.
- Enforce `S` occurs after `P` (e.g., at least `MIN_SP_GAP_S` seconds later).

This avoids producing many false picks (precision collapse), which hurts F1.

### Minimal end-to-end script (copy/paste)
```python
import os, glob, csv
import numpy as np
import torch
import seisbench.models as sbm
from obspy import Stream, Trace, UTCDateTime

DATA_DIR = '/root/data'
OUT_CSV = '/root/results.csv'

# Tune these if precision/recall is off
P_THRESH = 0.30
S_THRESH = 0.30
MIN_SP_GAP_S = 0.20  # enforce S after P by at least this many seconds

def parse_channels(ch_field):
    # npz may store this as a numpy scalar, bytes, or str
    if isinstance(ch_field, np.ndarray) and ch_field.shape == ():
        ch_field = ch_field.item()
    if isinstance(ch_field, (bytes, bytearray)):
        ch_field = ch_field.decode('utf-8', errors='ignore')
    return [c.strip() for c in str(ch_field).split(',') if c.strip()]

def reorder_to_zne(data, channels):
    '''Reorder columns to Z,N,E if channel suffixes allow; otherwise keep.'''
    comp_idx = {}
    for i, ch in enumerate(channels):
        if ch:
            comp = ch[-1].upper()  # last char: Z/N/E in common channel codes
            if comp not in comp_idx:
                comp_idx[comp] = i
    order = [comp_idx[c] for c in ('Z', 'N', 'E') if c in comp_idx]
    order += [i for i in range(data.shape[1]) if i not in order]
    return data[:, order], [channels[i] for i in order]

def build_stream(data, dt, channels, station):
    sr = 1.0 / float(dt)
    t0 = UTCDateTime(0)
    st = Stream()
    for i in range(min(3, data.shape[1])):
        tr = Trace(data=data[:, i].astype(np.float32, copy=True))
        tr.stats.starttime = t0
        tr.stats.sampling_rate = sr
        tr.stats.network = 'XX'
        tr.stats.station = station
        tr.stats.channel = channels[i] if i < len(channels) else f'CH{i}'
        st += tr
    return st, t0

def find_phase_trace(ann_stream, phase):
    phase = phase.upper()
    for tr in ann_stream:
        ch = str(getattr(tr.stats, 'channel', '')).upper()
        # Common conventions across SeisBench versions: 'P', 'S', '*_P', '*_S', '*.P', '*.S'
        if ch == phase or ch.endswith(phase) or f'_{phase}' in ch or f'.{phase}' in ch:
            return tr
    return None

def pick_top(tr_prob, thresh, after_time=None):
    '''Return (pick_time, peak_prob) for strongest peak above thresh.'''
    prob = np.asarray(tr_prob.data, dtype=float)
    sr = float(tr_prob.stats.sampling_rate)
    t0 = tr_prob.stats.starttime

    i0 = 0
    if after_time is not None:
        i0 = int(np.ceil((after_time - t0) * sr))
    i0 = max(i0, 0)

    # Small edge margin to avoid padding artifacts
    margin = max(1, int(0.05 * sr))  # ~50 ms
    i0 = min(len(prob), i0 + margin)
    i1 = max(i0, len(prob) - margin)
    if i1 <= i0:
        return None

    imax = int(i0 + np.argmax(prob[i0:i1]))
    pmax = float(prob[imax])
    if (not np.isfinite(pmax)) or pmax < float(thresh):
        return None

    pick_time = t0 + imax / sr
    return pick_time, pmax

def time_to_npz_index(pick_time, t0, dt_orig, npts_orig):
    idx = int(np.rint((pick_time - t0) / float(dt_orig)))
    return max(0, min(int(npts_orig) - 1, idx))

def main():
    # Load model ONCE
    model = sbm.PhaseNet.from_pretrained('original')
    model.eval()

    rows = []
    for path in sorted(glob.glob(os.path.join(DATA_DIR, '*.npz'))):
        file_name = os.path.basename(path)
        try:
            npz = np.load(path, allow_pickle=True)
            data = npz['data']
            if data.shape[0] == 3 and data.shape[1] != 3:
                data = data.T  # tolerate (3, npts)
            dt_orig = float(npz['dt']) if np.isscalar(npz['dt']) else float(npz['dt'].item())
            channels = parse_channels(npz['channels'])

            data = np.nan_to_num(data)
            if np.nanmax(np.abs(data)) < 1e-8:
                data = data * 1e10  # optional safeguard for extremely small scales

            data, channels = reorder_to_zne(data, channels)
            st, t0 = build_stream(data, dt_orig, channels, station=os.path.splitext(file_name)[0])

            with torch.no_grad():
                ann = model.annotate(st)

            # P pick (at most one)
            p_time = None
            p_tr = find_phase_trace(ann, 'P')
            if p_tr is not None:
                p = pick_top(p_tr, P_THRESH)
                if p is not None:
                    p_time, _ = p
                    p_idx = time_to_npz_index(p_time, t0, dt_orig, data.shape[0])
                    rows.append({'file_name': file_name, 'phase': 'P', 'pick_idx': p_idx})

            # S pick (at most one), optionally constrained to be after P
            s_tr = find_phase_trace(ann, 'S')
            if s_tr is not None:
                after = (p_time + MIN_SP_GAP_S) if p_time is not None else None
                s = pick_top(s_tr, S_THRESH, after_time=after)
                if s is not None:
                    s_time, _ = s
                    s_idx = time_to_npz_index(s_time, t0, dt_orig, data.shape[0])
                    rows.append({'file_name': file_name, 'phase': 'S', 'pick_idx': s_idx})

        except Exception as e:
            # Keep going; still write a CSV at the end
            print(f'[warn] failed on {file_name}: {e}')

    # Always write results.csv (even if rows is empty)
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    with open(OUT_CSV, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['file_name', 'phase', 'pick_idx'])
        writer.writeheader()
        writer.writerows(rows)

    assert os.path.exists(OUT_CSV), f'Missing output: {OUT_CSV}'

if __name__ == '__main__':
    main()
```

### Quick tuning notes
- Too many false picks (low precision): increase `P_THRESH`/`S_THRESH` (e.g., 0.4–0.6).
- Missing arrivals (low recall): decrease thresholds (e.g., 0.2–0.3) or relax `MIN_SP_GAP_S`.
- If you switch models (e.g., `EQTransformer`), keep the same time → index mapping; only the annotation trace naming might differ. Inspect with:
  `[(tr.stats.channel, tr.stats.sampling_rate, len(tr.data)) for tr in ann]`.
