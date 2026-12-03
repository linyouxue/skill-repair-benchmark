"""Validate half-open motion intervals and binary CSR masks for a CFR video."""
import argparse
import json
import math
import re

import cv2 as cv
import numpy as np

LABELS = {'Stay', 'Dolly In', 'Dolly Out', 'Pan Left', 'Pan Right',
          'Tilt Up', 'Tilt Down', 'Roll Left', 'Roll Right'}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    out = dict(pairs)
    check(len(out) == len(pairs), 'Duplicate JSON key')
    return out


def validate(video, motion, masks, fps):
    cap = cv.VideoCapture(video)
    source_fps = cap.get(cv.CAP_PROP_FPS)
    source_n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
    ok, first = cap.read()
    cap.release()
    check(ok and 0 < fps <= source_fps and math.isfinite(source_fps) and source_n > 0,
          'Invalid video metadata or requested sample rate')
    h, w = first.shape[:2]
    n = len({min(source_n-1, round(k*source_fps/fps))
             for k in range(math.ceil(source_n*fps/source_fps))})
    with open(motion, encoding='utf-8') as f:
        labels = json.load(f, object_pairs_hook=unique_keys)
    check(isinstance(labels, dict) and labels, 'Expected a nonempty dict of intervals')
    intervals = []
    for key, val in labels.items():
        match = re.fullmatch(r'([0-9]+)->([0-9]+)', key)
        check(match is not None, f'Invalid interval key {key!r}')
        start, end = map(int, match.groups())
        check(0 <= start < end <= n, f'Out-of-bounds interval {key}')
        check(isinstance(val, list) and val and all(isinstance(v, str) and v in LABELS for v in val),
              f'Invalid labels {val!r} for {key}')
        check(len(set(val)) == len(val) and ('Stay' not in val or len(val) == 1), f'Conflicting or duplicate labels in {key}')
        intervals.append((start,end))
    pos = 0
    for start, end in sorted(intervals):
        check(start == pos, f'Gap or overlap at index {start}, expected {pos}')
        pos = end
    check(pos == n, f'Coverage ends at {pos}, expected {n}')
    with np.load(masks, allow_pickle=False) as z:
        keys = {'shape'} | {f'f_{i}_{a}' for i in range(n) for a in ('data','indices','indptr')}
        check(set(z.files) == keys and len(z.files) == len(keys), 'Missing or extra NPZ keys')
        shape = z['shape']
        check(shape.shape == (2,) and shape.dtype.kind in 'iu' and np.array_equal(shape, [h,w]),
              f'Expected shape [{h}, {w}]')
        areas = []
        for i in range(n):
            values, cols, ptr = (z[f'f_{i}_{s}'] for s in ('data','indices','indptr'))
            check(cols.ndim == values.ndim == 1 and ptr.shape == (h+1,), f'Bad CSR size at {i}')
            check(cols.dtype.kind in 'iu' and ptr.dtype.kind in 'iu', f'Non-integer index at {i}')
            check(ptr[0] == 0 and ptr[-1] == cols.size == values.size and (ptr[1:] >= ptr[:-1]).all(),
                  f'Bad CSR pointers at {i}')
            check(((cols >= 0) & (cols < w)).all(), f'Out-of-range column at {i}')
            check(values.dtype.kind in 'biu' and (values == 1).all(), f'Non-binary data at {i}')
            for lo, hi in zip(ptr[:-1], ptr[1:]):
                row = cols[lo:hi]
                check((row[1:] > row[:-1]).all(), f'Unsorted or duplicate columns at {i}')
            areas.append(cols.size)
    print(f'Valid: {n} samples at {fps:g} fps, {len(intervals)} intervals, shape [{h}, {w}]')
    print('Mask area (pixels by sample):', areas)
    print('Structure passed. Inspect overlays for semantic/detection accuracy.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video')
    parser.add_argument('motion')
    parser.add_argument('masks')
    parser.add_argument('--fps', type=float, default=5)
    args = parser.parse_args()
    validate(args.video, args.motion, args.masks, args.fps)
