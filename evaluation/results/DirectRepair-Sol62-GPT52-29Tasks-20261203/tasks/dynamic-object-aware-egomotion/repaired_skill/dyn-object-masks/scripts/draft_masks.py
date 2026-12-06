"""Build candidate silhouettes from seed maps when no instance masks exist.

Outputs diagnostic binary PNGs and a review template, not a submission.
Review or replace the draft masks, especially along depth/occlusion boundaries.
"""
import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np


def morph(m, size, op):
    k = cv.getStructuringElement(cv.MORPH_ELLIPSE, (size, size))
    return cv.morphologyEx(m.astype(np.uint8), op, k) > 0


def draft(frame, raw):
    h0, w0 = raw.shape
    w = min(640, w0)
    h = max(1, round(w*h0/w0))
    f = cv.resize(frame, (w,h), interpolation=cv.INTER_AREA)
    s = cv.resize(raw, (w,h), interpolation=cv.INTER_NEAREST)
    hi, lo = s == 255, s > 0
    # Group nearby repeatable cues without merging the whole frame's soft noise.
    # A weak-only island is still shown in the raw overlay for possible recovery.
    r = max(2, round(.011 * min(w,h)))
    grouped = morph(hi, 2*r+1, cv.MORPH_DILATE)
    grouped |= lo & morph(grouped, 2*r+1, cv.MORPH_DILATE)
    _, ids, stats, _ = cv.connectedComponentsWithStats(grouped.astype(np.uint8), connectivity=8)
    out = np.zeros(s.shape, bool)
    for j, (x,y,ww,hh,area) in enumerate(stats[1:], 1):
        if area < max(30, .0002*w*h):
            continue
        margin = max(4, r*2, round(.14*max(ww,hh)))
        roi = np.s_[max(0,y-margin):min(h,y+hh+margin), max(0,x-margin):min(w,x+ww+margin)]
        core = hi[roi] & (ids[roi] == j)
        if core.sum() < max(11, .00013*w*h, .048*area):
            continue
        gate = morph(ids[roi] == j, 2*margin+1, cv.MORPH_DILATE)
        plausible = morph((ids[roi] == j), 2*r+3, cv.MORPH_CLOSE)
        # Fill enclosed interiors before fitting foreground appearance, but
        # leave the wider search band probable background.
        contours, _ = cv.findContours(plausible.astype(np.uint8), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        region = cv.drawContours(np.zeros(core.shape, np.uint8), contours, -1, 1, cv.FILLED) > 0
        labels = np.full(core.shape, cv.GC_BGD, np.uint8)
        labels[gate] = cv.GC_PR_BGD
        labels[region] = cv.GC_PR_FGD
        internal = morph(core, 3, cv.MORPH_ERODE)
        labels[internal if internal.sum() >= 5 else core] = cv.GC_FGD
        if np.count_nonzero(labels % 2 == 0) < 5:
            continue
        buf = np.zeros((1,65), np.float64)
        cv.grabCut(f[roi].copy(), labels, None, buf.copy(), buf.copy(), 3, cv.GC_INIT_WITH_MASK)
        _, cc = cv.connectedComponents((labels % 2).astype(np.uint8), connectivity=8)
        accepted = np.unique(cc[labels == cv.GC_FGD])
        out[roi] |= (cc > 0) & np.isin(cc, accepted)
    return cv.resize(out.astype(np.uint8) * 255, (w0,h0), interpolation=cv.INTER_NEAREST)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('diagnostics', type=Path)
    p.add_argument('drafts', type=Path)
    a = p.parse_args()
    cv.setNumThreads(2)
    cv.setRNGSeed(0)
    a.drafts.mkdir(parents=True, exist_ok=True)
    if any(a.drafts.iterdir()):
        p.error('Use a new draft directory')
    images = sorted((a.diagnostics/'frames').glob('*.png'))
    if not images:
        p.error('Missing diagnostic frames')
    reviews = {}
    for path in images:
        frame = cv.imread(str(path))
        seeds = cv.imread(str(a.diagnostics/'seeds'/path.name), cv.IMREAD_GRAYSCALE)
        if frame is None or seeds is None or frame.shape[:2] != seeds.shape:
            p.error(f'Missing frame or seed, or inconsistent shape at {path.name}')
        m = draft(frame, seeds)
        if not cv.imwrite(str(a.drafts/path.name), m):
            raise OSError(f'Could not write draft {path.name}')
        reviews[str(int(path.stem))] = {'mask': path.name}
    (a.drafts/'review.json').write_text(json.dumps(reviews, indent=2) + '\n')


if __name__ == '__main__':
    main()
