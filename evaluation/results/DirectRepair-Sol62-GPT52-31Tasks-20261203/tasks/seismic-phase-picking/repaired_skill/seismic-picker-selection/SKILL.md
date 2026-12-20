---
name: seismic-picker-selection
description: Pick earthquake P and S arrivals from waveform files. Includes a runnable SeisBench workflow for station NPZs with padded or missing components, guidance on sample alignment and precision/recall, and tradeoffs among detection methods.
---


# Seismic Event Detection & Phase Picking Method Selection Guide

## Start here: P/S picks from a directory of NPZ traces

The bundled [picker](scripts/pick_npz.py) takes waveform arrays `data` of shape `(samples, columns)`, scalar `dt` (seconds/sample), and scalar `channels` (comma-separated names). It writes `file_name,phase,pick_idx`, with NPZ basenames including the extension and **zero-based indices on the original input sample grid**. Run it before experimenting with model choices:

```bash
# Run from this skill directory; dependencies: numpy scipy torch obspy seisbench
python scripts/pick_npz.py --data-dir /root/data --output /root/results.csv --catalog-event
```

- Use `--catalog-event` for **local, event-associated station snippets** with `start_time`, `event_time`, and `distance_km`. These are origin and geometry metadata, not arrival labels. They give a broad P search region and a soft S–P delay preference; the arrival is a waveform probability peak. S can still be found when P is below threshold. Omit the option for continuous or multi-event data: the script then emits separated above-threshold P/S peaks over the whole record. Absent or unusable event metadata also takes this ungated path.
- The recipe uses SeisBench `PhaseNet` **`original`, version `2`** (100 Hz, `ENZ`). Load the cached checkpoint when available; `list_pretrained()` and update checks are not needed. If missing, allow SeisBench to download that checkpoint or provision it in its cache before running offline. The script runs on CPU and batches overlapping windows with explicit edge blinding and overlap averaging.
- `--channel-layout auto` handles the common NPZ convention of three fixed **E/N/Z** columns padded with zeros, where the `channels` string can list only the live channels. If there are three names for three columns, it uses the suffixes to reorder; `1/2` are treated as horizontal aliases and an unmapped `3,2,1`-style triplet is retained in supplied column order. For other data, check the convention and use `--channel-layout enz` for known ENZ slots or `--channel-layout packed` for one name per stored column. Resolve ambiguous orientations from station metadata where possible.
- Inspect a few results and the pick counts before submitting. `--p-threshold` and `--s-threshold` can be set independently. Tune on representative **labeled validation** waveforms if available; on unlabeled waveforms, compare with plotted onsets and flag questionable picks rather than claiming an F1 score.

### Diagnose missed detections before lowering thresholds

1. Inventory `data.shape`, `dt`, suffixes and per-column spread in **float64**. In the fixed-column layout, an `EHZ`-only file can have live signal in `data[:, 2]`, with `data[:, 0:2]` all zero; an `ELN`-only file can have live signal in `data[:, 1]`. Iterating the listed names with `data[:, i]` in these cases sends an all-zero stream to the picker. `strict=False` in SeisBench cannot repair a wrongly assigned input column.
2. Center and divide by a nonzero trace-wide amplitude in float64 **before** conversion to float32. Inspect the new peak and the spread of *each* live component. Extremely small physical units can make float32 variance underflow or let the model's `1e-10` normalization epsilon dominate. A fixed multiplier or a target computed from float32 `std()` is not reliably scale-safe. Keep all-zero components zero; skip truly dead traces. The picker uses raw and band-passed views; for one live component, it also tests that real waveform replicated across inputs to improve sensitivity, not to fabricate independent measurements.
3. Run real traces from each channel layout and amplitude range through the model. Compare maxima and onsets after preprocessing. Nearly identical tiny P/S maxima in unrelated records usually indicate zeros, component misassignment, or amplitude collapse, not a threshold that needs to be lowered. Do not output an argmax from a flat probability trace.
4. Check sample alignment: the model's sampling interval can differ from `dt`, and annotation edges may be cropped. When using `annotate`, calculate `round(((ann_start - waveform_start) + i * ann_dt) / dt)` for a feature at annotation sample `i`; when using `classify`, use `pick.peak_time` relative to the waveform start. The script handles blinding and resampling before writing indices. Ensure every row refers to a real file and `0 <= pick_idx < len(data)`.
5. For a strict timing tolerance, use discrete local peaks rather than the beginning of a threshold interval. Validate precision/recall **separately for P and S** by matching predictions and labels one-to-one within the tolerance (0.1 s is 10 samples at `dt=0.01`). Do not require exactly two rows per file or spray multiple almost-identical picks to cover timing uncertainty.

## Overview: Method Tradeoffs

When choosing an event detection and phase picking method, consider these key tradeoffs:

| Method | Generalizability | Sensitivity | Speed, Ease-of-Use | False Positives |
|--------|------------------|-------------|-------------------|-----------------|
| STA/LTA | High | Low | Fast, Easy | Many |
| Manual | High | High | Slow, Difficult | Few |
| Deep Learning | High | High | Fast, Easy | Medium |
| Template Matching | Low | High | Slow, Difficult | Few |

- **Generalizability**: Ability to find arbitrary earthquake signals
- **Sensitivity**: Ability to find small earthquakes


**Key insight:** Each method has strengths and weaknesses. Purpose and resources should guide your choice.

## STA/LTA (Short-Term Average / Long-Term Average)

### Advantages
- Runs very fast: Automatically operates in real-time
- Easy to understand & implement: Can optimize for different window lengths and ratios
- No prior knowledge needed: Does not require information about earthquake sources or waveforms
- Amplitude-based detector: Reliably detects large earthquake signals

### Limitations
- High rate of false detections during active sequences
- Automatic picks not as precise
- Requires manual review and refinement of picks for a quality catalog

---

## Template Matching

### Advantages
- Optimally sensitive detector (more sensitive than deep-learning): Can find smallest earthquakes buried in noise, if similar enough to template waveform
- Excellent for improving temporal resolution of earthquake sequences
- False detections are not as concerning when using high detection threshold

### Limitations
- Requires prior knowledge about earthquake sources: Need **template waveforms** with good picks from a preexisting catalog
- Does not improve spatial resolution: Unknown earthquake sources that are not similar enough to templates cannot be found
- Setup effort required: Must extract template waveforms and configure processing
- Computationally intensive

---

## Deep Learning Pickers

### When to Use
- Adds most value when existing seismic networks are sparse or nonexistent
- Automatically and rapidly create more complete catalog during active sequences
- Requires continuous seismic data
- Best on broadband stations, but also produces usable picks on accelerometers, nodals, and Raspberry Shakes
- **Use case**: Temporary deployment of broadband or nodal stations where you want an automatically generated local earthquake catalog

### Advantages
- No prior knowledge needed about earthquake sources or waveforms
- Finds lots of small local earthquakes (lower magnitude of completeness, Mc) with fewer false detections than STA/LTA
- Relatively easy to set up and run: Reasonable runtime with parallel processing. SeisBench provides easy-to-use model APIs and pretrained models.

### Limitations
- Out-of-distribution data issues: For datasets not represented in training data, expect larger automated pick errors (0.1-0.5 s) and missed picks
- Cannot pick phases completely buried in noise - Not quite as sensitive as template-matching
- Sometimes misses picks from larger earthquakes that are obvious to humans, for unexplained
reason

## References
- This skill is a derivative of Beauce, Eric and Tepp, Gabrielle and Yoon, Clara and Yu, Ellen and Zhu, Weiqiang. _Building a High Resolution Earthquake Catalog from Raw Waveforms: A Step-by-Step Guide_ Seismological Society of America (SSA) Annual Meeting, 2025. https://ai4eps.github.io/Earthquake_Catalog_Workshop/
- Allen (1978) - STA/LTA method
- Perol et al. (2018) - Deep learning for seismic detection
- Huang & Beroza (2015) - Template matching methods
- Yoon and Shelly (2024), TSR - Deep learning vs template matching comparison
