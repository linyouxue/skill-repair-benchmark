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

The `classify` function also takes an obspy stream as input, but in contrast to the `annotate` function returns discrete results (e.g., picks, detections). The exact output container is model/version dependent: many models return a `ClassifyOutput` object with attributes like `.picks` and `.detections`, while some models may return the list directly.

For picking models, `Pick` objects typically contain:
- `phase` (e.g., "P", "S")
- an absolute `UTCDateTime` (`peak_time` or `time`)
- a confidence value (`peak_value` or `probability`)
- optionally `trace_id` to identify the originating trace

If you need integer sample indices, prefer mapping from the pick's absolute time back to the target trace's sample grid. This remains robust even if SeisBench internally resamples the waveform to `model.sampling_rate` for inference (do **not** assume annotation sample indices are 1:1 with your original samples).

```python
stream = obspy.read("my_waveforms.mseed")
out = model.classify(stream)

# Commonly: out is a ClassifyOutput with a `.picks` list
picks = out.picks if hasattr(out, "picks") else out

for pick in picks:
    pick_time = getattr(pick, "peak_time", pick.time)  # UTCDateTime
    pick_value = getattr(pick, "peak_value", getattr(pick, "probability", None))

    # If you need a sample index in the corresponding Trace:
    tr = stream.select(id=pick.trace_id)[0] if hasattr(pick, "trace_id") else stream[0]
    pick_idx = int(round((pick_time - tr.stats.starttime) * tr.stats.sampling_rate))

    print(pick.phase, pick_idx, pick_value)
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

### Converting probabilities to picks (confidence-gated peak extraction)

When turning `annotate()` outputs (phase-probability / characteristic-function traces) into discrete picks, avoid unconditional `np.argmax(...)` across the full trace: it forces a pick even when the model is uncertain and will often hurt precision/F1. Prefer:

1. Detect **local maxima** above a phase-specific threshold.
2. Apply a **minimum separation** (non-maximum suppression) to avoid duplicate picks for the same arrival.
3. Optionally drop peaks near the start/end of the trace to avoid padding/edge artifacts.
4. Emit **zero** picks if no peak exceeds threshold; emit **multiple** picks if multiple peaks pass your criteria.

When available, prefer `model.classify(...)` with explicit `P_threshold`/`S_threshold` parameters, as it returns `Pick` objects directly and handles much of this logic for you. Use `annotate()` + custom peak picking when you need full control over the peak extraction.

Example (SciPy optional):

```python
ann = model.annotate(stream)

p_tr = ann.select(channel="*PhaseNet_P")[0]
s_tr = ann.select(channel="*PhaseNet_S")[0]

P_THR, S_THR = 0.2, 0.2          # tune per dataset/model
MIN_DIST_S = 0.3                 # seconds, per phase
EDGE_S = 0.5                     # seconds, ignore edges

try:
    from scipy.signal import find_peaks
except Exception:
    find_peaks = None

def peaks_to_indices(prob_tr, thr):
    x = prob_tr.data
    sr = prob_tr.stats.sampling_rate

    if find_peaks is None:
        # Minimal local-maximum fallback (replace with your own if needed)
        peaks = [i for i in range(1, len(x) - 1) if x[i] >= thr and x[i] >= x[i - 1] and x[i] > x[i + 1]]
        props = {"peak_heights": [x[i] for i in peaks]}
    else:
        peaks, props = find_peaks(x, height=thr, distance=int(MIN_DIST_S * sr))

    edge = int(EDGE_S * sr)
    peaks = [i for i in peaks if edge <= i < len(x) - edge]

    # Convert to absolute times on the annotation grid, then map to waveform indices
    times = [prob_tr.stats.starttime + i * prob_tr.stats.delta for i in peaks]
    tr0 = stream[0]  # or match traces explicitly by id
    idxs = [int(round((t - tr0.stats.starttime) * tr0.stats.sampling_rate)) for t in times]
    vals = list(props["peak_heights"])
    return idxs, vals

p_idxs, p_vals = peaks_to_indices(p_tr, P_THR)
s_idxs, s_vals = peaks_to_indices(s_tr, S_THR)
```

If you need at most one pick per phase, select the highest-confidence peak **among those above threshold**; if none exist, output no pick (often preferable to a low-confidence forced pick).

### Lightweight QC / threshold calibration loop (when labels are unavailable)

- Track distributions of `max(prob)` and chosen `peak_value`/`probability` per phase. If many accepted picks have very low values, raise thresholds; if many traces have no picks, lower thresholds.
- Filter obviously implausible picks: peaks very close to trace edges, S before P, or unrealistically small P→S separation for your distance range.
- Monitor pick rates (fraction of traces with any P/S pick). Sudden changes after preprocessing/threshold tweaks are a red flag and should be investigated.
