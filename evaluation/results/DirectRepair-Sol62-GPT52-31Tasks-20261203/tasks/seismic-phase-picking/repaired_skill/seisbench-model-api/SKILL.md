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

The `classify` function also takes an obspy stream as input, but in contrast to the `annotate` function returns discrete results. The structure of these results might be model dependent. In current SeisBench versions it returns a `ClassifyOutput` object, not a list. A picker exposes `.picks`; models with a detection head may also expose `.detections`.

```python
stream = obspy.read("my_waveforms.mseed")
outputs = model.classify(stream, P_threshold=0.3, S_threshold=0.3)
for pick in outputs.picks:
    print(pick.trace_id, pick.phase, pick.peak_time, pick.peak_value)
```

Both `annotate` and `classify` can be supplied with waveforms from multiple stations at once and will automatically handle the correct grouping of the traces. For details on how to build your own model with SeisBench, check the documentation of `WaveformModel`. For details on how to apply models, check out the Examples.

## Loading Pretrained Models

For annotating waveforms in a meaningful way, trained model weights are required. SeisBench offers a range of pretrained model weights through a common interface. Model weights are downloaded on the first use and cached locally afterwards. For some model weights, multiple versions are available. For details on accessing these, check the documentation at `from_pretrained`.

```python
import seisbench.models as sbm

# list_pretrained() is useful online but unnecessary if the desired weights are cached.
model = sbm.PhaseNet.from_pretrained("original", version_str="2")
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

## Best practices for custom waveform arrays

- **Verify the column layout before building a `Stream`.** A list of channel names is not always one-to-one with stored columns. Some `(samples, 3)` archives keep fixed E/N/Z slots, pad missing components with zeros, and list only the live channels. An `EHZ`-only file can contain its waveform in column 2, not column 0. Read `model.component_order` for the chosen weights if passing tensors directly. For `Stream`, set the actual component suffixes, station grouping and sampling rate; let SeisBench order valid component names.
- **Prescale before float32 conversion.** The model normalizes each window, but its absolute epsilon may shrink signals below roughly `1e-10`. A float32 variance can underflow even before rescaling gets a chance to help. In float64, repair invalid samples, center each channel, then divide the entire trace by `max(abs(data))` if nonzero. This preserves relative amplitudes and retains true zero-filled columns. Do not add a fixed epsilon to the raw physical-unit peak. Check that the relevant input channels are live before inference.
- **Know the version and labels.** `PhaseNet` `original` v2 uses 100 Hz, ENZ inputs and label order N/P/S. Other checkpoints need not share these settings. `picks = model.classify(stream).picks`, `pick.peak_time`, and `pick.peak_value` are the current accessors. `start_time` on a `Pick` is a trigger boundary, not the peak time. Keep multiple genuine peaks when the record may contain more than one event.
- **Keep the time origin.** With `annotate`, a blinding margin or resampling means `np.argmax(output.data)` is not necessarily an input array index. Use the annotation's own `stats.starttime` and `stats.delta` to recover time, then subtract the original input start and divide by the original `dt`, rounding to the nearest sample. If using `classify`, convert `pick.peak_time` the same way. Select `*_P` and `*_S`, not noise `*_N`; verify meaningful peaks before emitting any picks.
- **Sanity-check posteriors, not just output row count.** Flat near-zero P/S probability across many files calls for inspecting columns, scales and input tensor order. Threshold tuning cannot recover a phase from a zero input. See the [NPZ phase-picking workflow](../seismic-picker-selection/SKILL.md) for a runnable example and event-aware candidate selection.
