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
outputs = model.classify(stream)  # Returns discrete results (often a list of picks)
print(outputs)
```

Both `annotate` and `classify` can be supplied with waveforms from multiple stations at once and will automatically handle the correct grouping of the traces. For details on how to build your own model with SeisBench, check the documentation of `WaveformModel`. For details on how to apply models, check out the Examples.

## Turning SeisBench outputs into `pick_idx` (resampling-safe)

Many phase-picking tasks require writing picks as **sample indices into the original input array** (i.e., Python/NumPy 0-based indices where `0` is the first stored sample).

A common pitfall is to treat indices from SeisBench outputs (e.g., indices into an annotation/probability trace) as indices into your original waveform array.

**Do not assume annotation array indices equal your original `data` indices.** SeisBench may:
- internally **resample** waveforms to `model.sampling_rate`, and/or
- **pad / window / stitch** data depending on the model,
so returned annotation traces can have a different sampling rate and/or length than your original waveform array.

### The safe rule (always convert via time)
Always convert through **absolute time** using ObsPy metadata:

- Let `t0` be the start time of the original waveform you want indices for (typically `trace.stats.starttime` of the trace you built from your stored array).
- Let `dt` be the original sampling interval (seconds per sample) of your stored array.
- For any predicted pick time `t_pick` (an `obspy.UTCDateTime`), compute:

```text
pick_idx = round((t_pick - t0) / dt)
```

Then clip `pick_idx` to `[0, n_samples-1]`.

This time-based mapping remains correct even if the model resamples internally.

### A robust helper: pick/time → original sample index
When you batch multiple stations/traces, picks are usually associated with a `trace_id`. Use that to pick the right `t0`.

```python
import numpy as np

def time_to_index(t_pick, t0, dt, n_samples):
    """Convert an ObsPy UTCDateTime to a 0-based index into the original array."""
    idx = int(np.rint((t_pick - t0) / float(dt)))
    return int(np.clip(idx, 0, n_samples - 1))


def pick_to_index(pick, st, dt, n_samples):
    """Convert a SeisBench Pick to an index into the original (dt, n_samples) array."""
    # Pick time attribute names can vary across models/versions
    t_pick = (
        getattr(pick, "peak_time", None)
        or getattr(pick, "time", None)
        or getattr(pick, "pick_time", None)
    )
    if t_pick is None:
        raise ValueError("Pick object has no time/peak_time attribute")

    # Prefer the referenced trace (important when st contains multiple stations)
    ref_tr = None
    trace_id = getattr(pick, "trace_id", None)
    if trace_id:
        sel = st.select(id=trace_id)
        if len(sel):
            ref_tr = sel[0]
    if ref_tr is None:
        ref_tr = st[0]

    return time_to_index(t_pick, ref_tr.stats.starttime, dt, n_samples)
```

### Preferred: use `classify()` for discrete picks
For picking models, `classify()` typically performs peak extraction / non-max suppression (model-dependent) and returns discrete pick objects with **absolute times**.

```python
import numpy as np
from obspy import Stream, Trace, UTCDateTime
import seisbench.models as sbm


def build_stream(data, dt, channel_names=None, starttime=None, station=None):
    """Create an ObsPy Stream with consistent timing metadata."""
    if starttime is None:
        # If you don't have real timestamps, use an arbitrary but consistent reference.
        starttime = UTCDateTime(0)

    n_samples, n_channels = data.shape
    st = Stream()
    for i in range(n_channels):
        tr = Trace(data=data[:, i].astype(np.float32, copy=False))
        tr.stats.delta = float(dt)
        tr.stats.starttime = starttime
        if station is not None:
            tr.stats.station = str(station)
        if channel_names is not None:
            tr.stats.channel = str(channel_names[i])
        st += tr
    return st


model = sbm.PhaseNet.from_pretrained("original")

# Build stream with the ORIGINAL dt (SeisBench will resample internally if needed)
st = build_stream(data, dt, channel_names=["E", "N", "Z"], station="STA001")

# Many models accept threshold kwargs (often per phase); check the model docs.
# Passing thresholds is strongly recommended to avoid returning many low-quality picks.
out = model.classify(st)  # e.g., model.classify(st, P_threshold=..., S_threshold=...)

# Some models return multiple outputs (e.g., (picks, detections))
picks = out[0] if isinstance(out, tuple) else out

n = st[0].stats.npts

rows = []
for p in picks:
    phase = getattr(p, "phase", None)
    if phase not in ("P", "S"):
        continue

    idx = pick_to_index(p, st, dt=dt, n_samples=n)
    rows.append((phase, idx))

# Optional post-filtering (application-dependent):
# - Sort by time: rows.sort(key=lambda x: x[1])
# - Keep only the earliest/most confident pick per phase
```

**Important:** It is valid to output *no pick* for a phase if nothing crosses thresholds; avoid forcing exactly one P and one S.

### Alternative: `annotate()` + built-in pick extraction (if available)
If you want to inspect probabilities but still want SeisBench’s peak extraction, many picking models provide a helper like `picks_from_annotations`.

```python
annotations = model.annotate(st)

# Many pickers offer this convenience (model-dependent)
if hasattr(model, "picks_from_annotations"):
    picks = model.picks_from_annotations(annotations)  # optionally pass thresholds
    for p in picks:
        idx = pick_to_index(p, st, dt=dt, n_samples=st[0].stats.npts)
```

### If you must peak-pick on `annotate()`: convert annotation indices → time → original indices
If you do your own peak-finding on probability traces from `annotate()`, the peak index `k` is in the **annotation trace’s** sample grid, not necessarily the original grid. Convert as:

1) `t_peak = annotation_trace.stats.starttime + k / annotation_trace.stats.sampling_rate`
2) `pick_idx = round((t_peak - original_starttime) / dt)`

```python
import numpy as np
from scipy.signal import find_peaks

annotations = model.annotate(st)

# Find the probability trace for a phase (channel naming is model-dependent).
anno_p = next(tr for tr in annotations if str(tr.stats.channel).upper().endswith("P"))

# Peak finding: use a height threshold and a minimum distance to suppress noise peaks.
# (Choose values appropriate for your application.)
peaks, props = find_peaks(
    anno_p.data,
    height=0.3,
    distance=int(0.2 * anno_p.stats.sampling_rate),
)

n = st[0].stats.npts
p_pick_indices = []
for k in peaks:
    t_peak = anno_p.stats.starttime + (k / anno_p.stats.sampling_rate)
    idx = time_to_index(t_peak, st[0].stats.starttime, dt=dt, n_samples=n)
    p_pick_indices.append(idx)
```

### Quick verification checklist (avoid systematic timing errors)
- Compare `input_sr = 1/dt` to `model.sampling_rate` and to `annotation_trace.stats.sampling_rate`.
- Never assume `len(annotation_trace)` equals the original `n_samples`.
- Prefer `classify()` (or `picks_from_annotations`) for discrete picks; use `annotate()` manual peak-finding only if you explicitly handle peak extraction.
- Avoid “global argmax over the full record” unless you are certain there is exactly one arrival and no strong later energy.
- Don’t force picks: returning zero picks for a phase can be better than returning a wrong one.

## Loading Pretrained Models

For annotating waveforms in a meaningful way, trained model weights are required. SeisBench offers a range of pretrained model weights through a common interface. Model weights are downloaded on the first use and cached locally afterwards. For some model weights, multiple versions are available. For details on accessing these, check the documentation at `from_pretrained`.

```python
import seisbench.models as sbm

sbm.PhaseNet.list_pretrained()                    # Get available models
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

- When you need picks as sample indices into the *original* waveform array, always convert model outputs through time (`UTCDateTime`) using `Trace.stats.starttime` and your original `dt`. Never assume indices from `annotate()` (or any probability array) directly match indices of your original input.
