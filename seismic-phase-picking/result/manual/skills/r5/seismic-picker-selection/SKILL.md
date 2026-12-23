---
name: seismic-picker-selection
description: This is a summary the advantages and disadvantages of earthquake event detection and phase picking methods, shared by leading seismology researchers at the 2025 Earthquake Catalog Workshop. Use it when you have a seismic phase picking task at hand.
---


# Seismic Event Detection & Phase Picking Method Selection Guide

## Local station windows

For a CSV of picks from `/root/data`, use the **first terminal call** to run the offline picker in the foreground. Choose `pair` when every file needs exactly one P and one S. Replace `pair` with `optional` when the task allows omissions and grades F1.

```sh
python -u /skills/seisbench-model-api/scripts/pick_npz.py /root/data /root/results.csv --mode pair
```

Wait for `DELIVERY_OK`, check the mode, path and counts, then call the **finish** tool directly. See `seisbench-model-api` for the two complete commands and error handling.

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

### How the local picker handles ambiguous arrivals

1. **Keep more than one plausible arrival.** A strong neighboring peak can hide a weak onset. Preserve distinct events and nearby alternatives. Map each prediction through its annotation start time and sampling interval to the input's own sample grid.
2. **Establish the PhaseNet picks.** For optional picks, initially retain each strongest phase peak at probability 0.30 or higher. For a mandatory pair, start with the highest-scoring ordered P and S. Keep P fixed while comparing S candidates. Favor continuous activity after P and discount an S separated from P by another clear P arrival.
3. **Verify competing neural peaks.** Combine S predictions across rotations if both horizontal components exist. Switch to a competing S peak only if a local Akaike information criterion (AIC) split confirms an increase in horizontal variance.
4. **Look for arrivals the network missed.** For mandatory pairs the offline script also scans the waveform independently. It compares short-window energy with the preceding background across three frequency bands. It examines up to six triggers per phase and tests for a nearby variance change. It uses vertical motion for P and horizontal motion for S. Skip a phase if its components are absent. Keep the network pair when either phase has no independent triggers.
5. **Keep a supported pair stable.** A nearby energy trigger can replace S only if its AIC change agrees with the selected peak, the new onset follows P, and the shift is small. Strong S peaks have a tighter limit. When PhaseNet cannot form an ordered pair, use a confident ordered EQTransformer pair or strong independent onsets.
6. **Cross-check with EQTransformer.** Send physical channel names to each model, so each can use its own component order. Align both sets of peaks on the original time axis. A matching P can support a slightly earlier S from EQTransformer. A matching S can support replacement of a weak P. Protect strong PhaseNet peaks and never combine unrelated events. In optional mode, two moderate peaks within 0.10 seconds can recover a skipped phase. Keep actual peak times instead of averaging the clocks or scores.

The local picker targets single-event windows. A continuous recording with several earthquakes needs separate event association and may require multiple arrivals per phase.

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
