"""Convert reviewed current-view object silhouettes into a sparse mask archive.

The JSON schema and coordinate conventions are in ../SKILL.md. Requires
NumPy and OpenCV. This tool never substitutes a motion seed for a mask.
"""

import argparse
import json
from pathlib import Path
import re

import cv2 as cv
import numpy as np


def polygon(points, w, h):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 3 or not np.isfinite(p).all():
        raise ValueError('A polygon needs >=3 finite [x,y] points')
    if ((p < 0) | (p >= [w, h])).any():
        raise ValueError('Polygon outside frame; clip to its visible boundary first')
    p = np.minimum(np.rint(p), [w - 1, h - 1]).astype(np.int32)
    if cv.contourArea(p) == 0:
        raise ValueError('Zero-area polygon')
    return p


def fill(mask, points, value):
    h, w = mask.shape
    cv.fillPoly(mask, [polygon(points, w, h)], value)


def segment_object(frame, seeds, item):
    h, w = frame.shape[:2]
    if 'polygon' in item:
        if set(item) - {'polygon', 'holes'}:
            raise ValueError('Unexpected fields on polygon entry')
        result = np.zeros((h,w), np.uint8)
        fill(result, item['polygon'], 1)
        for hole in item.get('holes', []):
            fill(result, hole, 0)
        return result > 0
    # A box is a search window, not a silhouette. Give sure foreground via
    # reviewed patches (e.g. separate patches for clothing and skin).
    if set(item) - {'box', 'include', 'exclude'} or 'box' not in item:
        raise ValueError(f'Expected a polygon or a seeded box, got {list(item)}')
    x0,y0,x1,y1 = item['box']
    if not all(isinstance(i, int) for i in (x0,y0,x1,y1)) or not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError('Invalid box; expected native px half-open [x0,y0,x1,y1]')
    lab = np.full((h,w), cv.GC_BGD, np.uint8)
    lab[y0:y1, x0:x1] = cv.GC_PR_BGD
    lab[y0:y1, x0:x1][seeds[y0:y1, x0:x1] > 0] = cv.GC_PR_FGD
    for poly in item.get('include', []):
        fill(lab, poly, cv.GC_FGD)
    for poly in item.get('exclude', []):
        fill(lab, poly, cv.GC_BGD)
    allowed = np.zeros((h,w), bool)
    allowed[y0:y1, x0:x1] = True
    lab[~allowed] = cv.GC_BGD
    if np.count_nonzero(lab == cv.GC_FGD) < 5 or np.count_nonzero(lab == cv.GC_BGD) < 5:
        raise ValueError('GrabCut needs >=5 sure foreground and background pixels')
    pad = max(12, round(.12 * max(x1-x0, y1-y0)))
    roi = np.s_[max(0, y0-pad):min(h,y1+pad), max(0,x0-pad):min(w,x1+pad)]
    model = np.zeros((1, 65), np.float64)
    labels = lab[roi].copy()
    cv.grabCut(frame[roi].copy(), labels, None, model.copy(), model.copy(), 4, cv.GC_INIT_WITH_MASK)
    # Keep islands connected to confirmed pixels, not unrelated similarly
    # colored regions. Include foreground patches on disconnected visible parts.
    _, cc = cv.connectedComponents((labels % 2).astype(np.uint8), connectivity=8)
    keep = np.unique(cc[lab[roi] == cv.GC_FGD])
    result = np.zeros((h,w), bool)
    result[roi] = (cc > 0) & np.isin(cc, keep)
    return result


def read_png(path, mode):
    image = cv.imread(str(path), mode)
    if image is None:
        raise ValueError(f'Cannot read {path}')
    return image


def csr(mask):
    rr, cc = np.nonzero(mask)
    ptr = np.empty(mask.shape[0] + 1, dtype=np.int32)
    ptr[0] = 0
    np.cumsum(np.bincount(rr, minlength=mask.shape[0]), out=ptr[1:])
    return np.ones(cc.size, np.uint8), cc.astype(np.int32), ptr


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('diagnostics', type=Path)
    p.add_argument('reviews', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--overlays', type=Path, required=True)
    args = p.parse_args()
    if args.output.suffix != '.npz':
        p.error('Output path must end in .npz')
    cv.setNumThreads(2)
    cv.setRNGSeed(0)
    out = {}
    d = args.diagnostics
    images = list((d/'frames').glob('*.png'))
    if not images or not all(re.fullmatch(r'[0-9]+', f.stem) for f in images):
        p.error('Expected numeric diagnostic frame names')
    images.sort(key=lambda f: int(f.stem))
    if [int(f.stem) for f in images] != list(range(len(images))):
        p.error('Expected diagnostic frames in consecutive sample order')
    with args.reviews.open(encoding='utf-8') as f:
        reviews = json.load(f)
    if not isinstance(reviews, dict) or set(reviews) != {str(i) for i in range(len(images))}:
        p.error('Review entries must cover exactly all sample indices; [] marks a reviewed empty mask')
    args.overlays.mkdir(parents=True, exist_ok=True)
    for i, path in enumerate(images):
        f = read_png(path, cv.IMREAD_COLOR)
        h, w = f.shape[:2]
        if i == 0:
            out['shape'] = np.array([h,w], np.int32)
        if tuple(out['shape']) != (h,w):
            p.error(f'Inconsistent frame shape: {path}')
        choices = reviews[str(i)]
        if isinstance(choices, dict) and set(choices) == {'mask'}:
            m = read_png(args.reviews.parent / choices['mask'], cv.IMREAD_UNCHANGED)
            if m.shape != (h,w) or not np.isin(m, [0,1,255]).all():
                p.error(f'Mask {i} must be a native-resolution binary single-channel image')
            m = m > 0
        elif isinstance(choices, list):
            seeds = read_png(d/'seeds'/path.name, cv.IMREAD_GRAYSCALE)
            if seeds.shape != (h,w):
                p.error(f'Seed size mismatch at {i}')
            m = np.zeros((h,w), bool)
            for item in choices:
                m |= segment_object(f, seeds, item)
        else:
            p.error(f'Invalid review entry for frame {i}')
        for name, a in zip(('data','indices','indptr'), csr(m)):
            out[f'f_{i}_{name}'] = a
        f[m] = np.rint(.47*f[m] + .53*np.array([32, 220, 48])).astype(np.uint8)
        if not cv.imwrite(str(args.overlays/path.name), f):
            raise OSError(f'Could not save overlay {path.name}')
        print(f'{i:04d}: {np.count_nonzero(m)} foreground pixels')
    np.savez_compressed(args.output, **out)


if __name__ == '__main__':
    main()
