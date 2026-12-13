#!/usr/bin/env python3
"""Pick P and S in NPZ station traces using the original SeisBench PhaseNet."""

import argparse
import csv
from fractions import Fraction
from pathlib import Path

import numpy as np
import torch
from obspy import UTCDateTime
from scipy.signal import butter, find_peaks, resample_poly, sosfiltfilt
from seisbench.models import PhaseNet


def text(value):
    value = np.asarray(value).item()
    return value.decode() if isinstance(value, bytes) else str(value)


def as_enz(data, channels, channel_layout):
    """Use ENZ slots for padded arrays, channel suffixes for packed arrays."""
    if channel_layout == 'enz' or (channel_layout == 'auto' and data.shape[1] == 3
                                   and len(channels) < 3):
        if data.shape[1] != 3:
            raise ValueError('ENZ storage requires three columns')
        return data.copy()
    components = {suffix: col for col, suffix in enumerate('ENZ')}
    components.update({'1': 1, '2': 0})  # common Z/1/2 or Z/N/E convention
    if len(channels) != data.shape[1]:
        raise ValueError('packed channel names do not match data columns')
    suffixes = [channel[-1].upper() for channel in channels]
    if set(suffixes) == {'1', '2', '3'}:
        # Preserve acquisition order for unmapped numeric triplets. For a known
        # orientation, rotate to ENZ or provide explicitly mapped names instead.
        return data.copy()
    enz = np.zeros((len(data), 3), dtype=data.dtype)
    used = set()
    for i, suffix in enumerate(suffixes):
        if suffix not in components or components[suffix] in used:
            raise ValueError(f'ambiguous component names: {channels}')
        j = components[suffix]
        enz[:, j] = data[:, i]
        used.add(j)
    return enz


def event_context(z, duration):
    """Optional broad P travel-time gate for local catalog events."""
    try:
        origin = UTCDateTime(text(z['event_time'])) - UTCDateTime(text(z['start_time']))
        dist = float(z['distance_km'])
        depth = float(z['event_depth_km']) if 'event_depth_km' in z else 0.
        elev = float(z['station_elevation_m']) / 1000 if 'station_elevation_m' in z else 0.
        length = np.hypot(dist, depth + elev)
        center = origin + length / 5.5
        if 0 < length < 150 and 0 <= center < duration:
            return origin, center, max(1.3, .21 * length / 5.5)
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    return None


def load_trace(path, rate, channel_layout, use_event):
    with np.load(path, allow_pickle=False) as z:
        data = np.asarray(z['data'], dtype=np.float64)
        dt = float(np.asarray(z['dt']).item())
        channels = [ch.strip() for ch in text(z['channels']).split(',') if ch.strip()]
        if data.ndim != 2 or not (np.isfinite(dt) and dt > 0):
            raise ValueError('expected data of shape (samples, channels) and positive dt')
        event = event_context(z, len(data) * dt) if use_event else None
    n = len(data)
    data = as_enz(data, channels, channel_layout)
    # Repair sparse missing samples without treating missing components as signal.
    for y in data.T:
        good = np.isfinite(y)
        if good.sum() < 2:
            y[:] = 0
        elif not good.all():
            y[~good] = np.interp(np.flatnonzero(~good), np.flatnonzero(good), y[good])
    data -= np.median(data, axis=0, keepdims=True)
    # Compute scale BEFORE any float32 squaring or adding an absolute epsilon.
    peak = np.max(np.abs(data), initial=0.)
    if peak == 0:
        return data, dt, n, event
    data /= peak
    if not np.isclose(rate * dt, 1, rtol=0, atol=1e-8):
        ratio = Fraction(rate * dt).limit_denominator(10000)
        data = resample_poly(data, ratio.numerator, ratio.denominator, axis=0)
    return data, dt, n, event


def input_views(x, rate):
    live = np.any(x != 0, axis=0)
    if not live.any():
        return []
    raw = x
    if live.sum() == 1:
        # Canonical zero fill is useful for P; replicating the live component
        # gives the 3-component model an additional view of S onsets.
        raw = np.repeat(x[:, live], 3, axis=1)
    sos = butter(2, (2., .40 * rate), btype='bandpass', fs=rate, output='sos')
    filtered = sosfiltfilt(sos, raw, axis=0) if len(raw) > 15 else raw
    views = [(raw, .60), (filtered, .40)]
    if live.sum() == 1:
        views = [(raw, .56), (filtered, .32), (x, .12)]
    return views


def annotate(model, x, batch_size=16):
    """Original PhaseNet via batched ENZ windows, aligned to sample zero."""
    views = input_views(x, model.sampling_rate)
    n = len(x)
    probs = np.zeros((2, n), dtype=np.float32)
    if not views:
        return probs
    w = model.in_samples
    blind = int(model.default_args['blinding'][0])
    step = (w - 2 * blind) // 2
    padded_n = max(n + 2 * blind, w)
    starts = list(range(0, padded_n - w + 1, step))
    if starts[-1] != padded_n - w:
        starts.append(padded_n - w)
    labels = [model.labels.index(p) for p in 'PS']
    total = np.zeros(padded_n, dtype=np.float32)
    accum = np.zeros((2, padded_n), dtype=np.float32)
    padded = [(np.pad(a, ((blind, padded_n - n - blind), (0, 0))), weight)
              for a, weight in views]
    windows = [(a, weight, i) for a, weight in padded for i in starts]
    for start in range(0, len(windows), batch_size):
        batch = windows[start:start+batch_size]
        values = np.stack([a[i:i+w].T for a, _, i in batch]).astype(np.float32)
        with torch.inference_mode():
            waveforms = model.annotate_batch_pre(torch.from_numpy(values), {})
            pred = model(waveforms).cpu().numpy()[:, labels, blind:w-blind]
        for p, (_, weight, i) in zip(pred, batch):
            span = slice(i + blind, i + w - blind)
            accum[:, span] += weight * p
            total[span] += weight
    covered = slice(blind, n + blind)
    return accum[:, covered] / total[covered]


def phase_candidates(prob, rate, minimum):
    idx, _ = find_peaks(prob, height=minimum, distance=max(1, round(.18 * rate)))
    return idx


def catalog_picks(probs, rate, event, p_min, s_min):
    origin, expected_p, p_width = event
    p_curve, s_curve = probs
    p_candidates = phase_candidates(p_curve, rate, p_min)
    s_candidates = phase_candidates(s_curve, rate, s_min)
    p_candidates = p_candidates[np.abs(p_candidates / rate - expected_p) <= p_width]
    p = None
    if p_candidates.size:
        delta = (p_candidates / rate - expected_p) / p_width
        p = int(p_candidates[np.argmax(p_curve[p_candidates] * np.exp(-.6 * delta**2))])
        yield 'P', p

    # Prefer physically consistent delays, but the model sets the precise time.
    # Keep an independent S search even if P was too weak to emit.
    p_time = expected_p if p is None else p / rate
    travel_p = max(.15, p_time - origin)
    expected_delay = .75 * travel_p
    unc = max(.40, .25 * travel_p) + (p_width * .45 if p is None else 0)
    delay = s_candidates / rate - p_time
    keep = (delay >= .12) & (np.abs(delay - expected_delay) <= 1.65 * unc)
    s_candidates = s_candidates[keep]
    if s_candidates.size:
        delta = (s_candidates / rate - p_time - expected_delay) / unc
        score = s_curve[s_candidates] * np.exp(-.7 * delta**2)
        if score.max() >= s_min * .65:
            yield 'S', int(s_candidates[score.argmax()])


def pick_trace(model, x, event, p_min=None, s_min=None):
    rate = model.sampling_rate
    probs = annotate(model, x)
    if event is not None:
        yield from catalog_picks(probs, rate, event, p_min or .12, s_min or .12)
    else:
        for phase, prob, threshold in zip('PS', probs, (p_min or .35, s_min or .35)):
            for i in phase_candidates(prob, rate, threshold):
                yield phase, int(i)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path('/root/data'))
    parser.add_argument('--output', type=Path, default=Path('/root/results.csv'))
    parser.add_argument('--channel-layout', choices=['auto', 'enz', 'packed'], default='auto')
    parser.add_argument('--catalog-event', action='store_true',
                        help='use local event metadata to select the associated P and S')
    parser.add_argument('--p-threshold', type=float)
    parser.add_argument('--s-threshold', type=float)
    parser.add_argument('--threads', type=int, default=1)
    args = parser.parse_args()
    for threshold in (args.p_threshold, args.s_threshold):
        if threshold is not None and not 0 < threshold <= 1:
            parser.error('thresholds must be in (0, 1]')
    paths = sorted(args.data_dir.glob('*.npz'))
    if not paths:
        parser.error(f'no NPZ files in {args.data_dir}')
    torch.set_num_threads(args.threads)
    model = PhaseNet.from_pretrained('original', version_str='2').eval()
    rows = []
    counts = dict(P=0, S=0)
    for path in paths:
        try:
            data, dt, n, event = load_trace(path, model.sampling_rate,
                                            args.channel_layout, args.catalog_event)
            picks = pick_trace(model, data, event, args.p_threshold, args.s_threshold)
            for phase, sample in picks:
                idx = round(sample / (model.sampling_rate * dt))
                if 0 <= idx < n:
                    rows.append((path.name, phase, idx))
                    counts[phase] += 1
        except (ValueError, KeyError) as exc:
            raise ValueError(f'{path.name}: {exc}') from exc
    with args.output.open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['file_name', 'phase', 'pick_idx'])
        writer.writerows(rows)
    print(f'{len(paths)} files processed; wrote {counts["P"]} P and {counts["S"]} S picks to {args.output}')


if __name__ == '__main__':
    main()
