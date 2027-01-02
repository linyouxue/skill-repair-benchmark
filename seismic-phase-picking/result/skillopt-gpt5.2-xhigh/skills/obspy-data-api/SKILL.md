---
name: obspy-data-api
description: An overview of the core data API of ObsPy, a Python framework for processing seismological data. It is useful for parsing common seismological file formats, or manipulating custom data into standard objects for downstream use cases such as ObsPy's signal processing routines or SeisBench's modeling API.
---

# ObsPy Data API

## Waveform Data

### Summary

Seismograms of various formats (e.g. SAC, MiniSEED, GSE2, SEISAN, Q, etc.) can be imported into a `Stream` object using the `read()` function.



If you already have waveform data as NumPy arrays (e.g., from an `.npz` file), you can also construct `Trace`/`Stream` objects manually (without `read()`); see the NPZ/NumPy subsection below.
Streams are list-like objects which contain multiple `Trace` objects, i.e. gap-less continuous time series and related header/meta information.

Each Trace object has the attribute `data` pointing to a NumPy `ndarray` of the actual time series and the attribute `stats` which contains all meta information in a dict-like `Stats` object. Both attributes `starttime` and `endtime` of the Stats object are `UTCDateTime` objects.

A multitude of helper methods are attached to `Stream` and `Trace` objects for handling and modifying the waveform data.

### Stream and Trace Class Structure

**Hierarchy:** `Stream` → `Trace` (multiple)

**Trace - DATA:**
- `data` → NumPy array
- `stats`:
  - `network`, `station`, `location`, `channel` — Determine physical location and instrument
  - `starttime`, `sampling_rate`, `delta`, `endtime`, `npts` — Interrelated

**Trace - METHODS:**
- `taper()` — Tapers the data.
- `filter()` — Filters the data.
- `resample()` — Resamples the data in the frequency domain.
- `integrate()` — Integrates the data with respect to time.
- `remove_response()` — Deconvolves the instrument response.

### Example

A `Stream` with an example seismogram can be created by calling `read()` without any arguments. Local files can be read by specifying the filename, files stored on http servers (e.g. at https://examples.obspy.org) can be read by specifying their URL.

```python
>>> from obspy import read
>>> st = read()
>>> print(st)
3 Trace(s) in Stream:
BW.RJOB..EHZ | 2009-08-24T00:20:03.000000Z - ... | 100.0 Hz, 3000 samples
BW.RJOB..EHN | 2009-08-24T00:20:03.000000Z - ... | 100.0 Hz, 3000 samples
BW.RJOB..EHE | 2009-08-24T00:20:03.000000Z - ... | 100.0 Hz, 3000 samples
>>> tr = st[0]
>>> print(tr)
BW.RJOB..EHZ | 2009-08-24T00:20:03.000000Z - ... | 100.0 Hz, 3000 samples
>>> tr.data
array([ 0.        ,  0.00694644,  0.07597424, ...,  1.93449584,
        0.98196204,  0.44196924])
>>> print(tr.stats)
         network: BW
         station: RJOB
        location:
         channel: EHZ
       starttime: 2009-08-24T00:20:03.000000Z
         endtime: 2009-08-24T00:20:32.990000Z
   sampling_rate: 100.0
           delta: 0.01
            npts: 3000
           calib: 1.0
           ...
>>> tr.stats.starttime
UTCDateTime(2009, 8, 24, 0, 20, 3)
```



### Build an ObsPy `Stream` from NPZ / NumPy arrays (no file reader)

Some datasets provide waveform data as in-memory NumPy arrays (e.g., `.npz` with `data`, `dt`, and `channels`) rather than a file format readable by `obspy.read()`. In that case, construct `Trace`/`Stream` objects manually so the time axis, sampling, and channel mapping are explicit.

Common pitfalls:
- **Channel names** may come as bytes or a 0-d/object NumPy array; decode/unwrap before splitting.
- **Data orientation** is usually `(n_samples, n_channels)` but sometimes `(n_channels, n_samples)`.
- Always set **`stats.delta`/`stats.sampling_rate`** from `dt`, and set a **deterministic `starttime`** (e.g., `UTCDateTime(0)`) so pick-time ↔ index conversion is well-defined.
- For many ML pickers, component **ordering matters** (often expected: **Z/N/E**). Reorder traces using the channel suffix.

```python
import numpy as np
from obspy import Stream, Trace, UTCDateTime

npz = np.load('example.npz', allow_pickle=True)

data = npz['data']          # (n_samples, n_channels) e.g., (12000, 3)
dt = float(npz['dt'])       # sampling interval (seconds)
channels_raw = npz['channels']

# Robustly parse channels (may be bytes, 0-d array, or object array)
if isinstance(channels_raw, np.ndarray):
    if channels_raw.shape == ():
        channels_raw = channels_raw.item()
    elif channels_raw.size == 1:
        channels_raw = channels_raw.reshape(()).item()
if isinstance(channels_raw, (bytes, np.bytes_)):
    channels_raw = channels_raw.decode('utf-8')
channels = [c.strip() for c in str(channels_raw).split(',') if c.strip()]

# If data is provided as (n_channels, n_samples), transpose it.
if data.ndim == 2 and data.shape[0] == len(channels) and data.shape[1] != len(channels):
    data = data.T

starttime = UTCDateTime(0)  # deterministic reference time

st = Stream()
for i, ch in enumerate(channels):
    tr = Trace(data=data[:, i].astype(np.float32, copy=False))
    tr.stats.delta = dt
    tr.stats.sampling_rate = 1.0 / dt
    tr.stats.starttime = starttime
    tr.stats.channel = ch
    st += tr

# Optional but often important: reorder to a consistent Z/N/E order.
# Many ML pickers assume channels ordered like [Z, N, E].
order = {'Z': 0, 'N': 1, 'E': 2}
st.traces.sort(key=lambda tr: order.get(tr.stats.channel[-1].upper(), 99))
```

**Mapping a pick time back to a sample index**

If you obtain a pick time (seconds-after-start or a `UTCDateTime`), convert it to an index on the *original* sampling grid:

```python
sr = st[0].stats.sampling_rate
t0 = st[0].stats.starttime

# UTCDateTime case
idx = int(round((pick_time - t0) * sr))

# Relative-seconds case
# idx = int(round(pick_seconds / dt))

idx = max(0, min(idx, st[0].stats.npts - 1))  # optional clipping
```

**Warning: resampling / changing `dt`**

If you resample or otherwise change `dt` for model convenience, benchmarks usually still expect `pick_idx` on the **original NPZ sampling grid**. Keep `dt_original` and map back (e.g., `idx_original ≈ round(idx_resampled * dt_resampled / dt_original)`), or convert picks to seconds relative to `starttime` and then divide by `dt_original`.
## Event Metadata

Event metadata are handled in a hierarchy of classes closely modelled after the de-facto standard format [QuakeML](https://quake.ethz.ch/quakeml/). See `read_events()` and `Catalog.write()` for supported formats.

### Event Class Structure

**Hierarchy:** `Catalog` → `events` → `Event` (multiple)

**Event contains:**
- `origins` → `Origin` (multiple)
  - `latitude`, `longitude`, `depth`, `time`, ...
- `magnitudes` → `Magnitude` (multiple)
  - `mag`, `magnitude_type`, ...
- `picks`
- `focal_mechanisms`

## Station Metadata

Station metadata are handled in a hierarchy of classes closely modelled after the de-facto standard format [FDSN StationXML](https://www.fdsn.org/xml/station/) which was developed as a human readable XML replacement for Dataless SEED. See `read_inventory()` and `Inventory.write()` for supported formats.

### Inventory Class Structure

**Hierarchy:** `Inventory` → `networks` → `Network` → `stations` → `Station` → `channels` → `Channel`

**Network:**
- `code`, `description`, ...

**Station:**
- `code`, `latitude`, `longitude`, `elevation`, `start_date`, `end_date`, ...

**Channel:**
- `code`, `location_code`, `latitude`, `longitude`, `elevation`, `depth`, `dip`, `azimuth`, `sample_rate`, `start_date`, `end_date`, `response`, ...

## Classes & Functions

| Class/Function | Description |
|----------------|-------------|
| `read` | Read waveform files into an ObsPy `Stream` object. |
| `Stream` | List-like object of multiple ObsPy `Trace` objects. |
| `Trace` | An object containing data of a continuous series, such as a seismic trace. |
| `Stats` | A container for additional header information of an ObsPy `Trace` object. |
| `UTCDateTime` | A UTC-based datetime object. |
| `read_events` | Read event files into an ObsPy `Catalog` object. |
| `Catalog` | Container for `Event` objects. |
| `Event` | Describes a seismic event which does not necessarily need to be a tectonic earthquake. |
| `read_inventory` | Function to read inventory files. |
| `Inventory` | The root object of the `Network` → `Station` → `Channel` hierarchy. |

## Modules

| Module | Description |
|--------|-------------|
| `obspy.core.trace` | Module for handling ObsPy `Trace` and `Stats` objects. |
| `obspy.core.stream` | Module for handling ObsPy `Stream` objects. |
| `obspy.core.utcdatetime` | Module containing a UTC-based datetime class. |
| `obspy.core.event` | Module handling event metadata. |
| `obspy.core.inventory` | Module for handling station metadata. |
| `obspy.core.util` | Various utilities for ObsPy. |
| `obspy.core.preview` | Tools for creating and merging previews. |
