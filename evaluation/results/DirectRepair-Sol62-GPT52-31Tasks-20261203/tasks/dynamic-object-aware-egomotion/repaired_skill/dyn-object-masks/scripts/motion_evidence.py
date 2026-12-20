"""Produce current-frame motion seed images, not final object masks.

Requires numpy and OpenCV (with DIS and USAC). Use the same sample IDs as the
motion-label step. Internal comparison frames need not be output samples.
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

import cv2 as cv
import numpy as np


def windows(path, fps, lags):
    cap = cv.VideoCapture(str(path))
    rate = cap.get(cv.CAP_PROP_FPS)
    n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
    if not cap.isOpened() or not np.isfinite(rate) or rate <= 0 or n <= 0:
        raise ValueError('Expected a decodable constant-frame-rate video')
    if not 0 < fps <= rate:
        raise ValueError('Output fps must be positive and no greater than source fps')
    sample = sorted({min(n - 1, round(k * rate / fps))
                     for k in range(int(np.ceil(n * fps / rate)))})
    offsets = sorted({max(1, round(rate * t)) for t in lags})
    refs = [[j for d in offsets for j in (i - d, i + d) if 0 <= j < n]
            for i in sample]
    needed = Counter(j for i, js in zip(sample, refs) for j in [i, *js])
    frames = {}
    source = -1
    shape = None
    try:
        for k, (i, js) in enumerate(zip(sample, refs)):
            while source < max([i, *js]):
                source += 1
                if not cap.grab():
                    raise ValueError(f'Decode failed at source frame {source}')
                if needed[source] > 0:
                    ok, f = cap.retrieve()
                    if not ok:
                        raise ValueError(f'Decode failed at source frame {source}')
                    if shape is not None and f.shape != shape:
                        raise ValueError('Frame size changed; split the clip first')
                    shape = f.shape
                    frames[source] = f
            yield k, i, js, frames
            for j in [i, *js]:
                needed[j] -= 1
                if needed[j] == 0:
                    del frames[j]
    finally:
        cap.release()


def sparse_tracks(a, b):
    h, w = a.shape
    pts = []
    # Cap each tile's contribution so a textured foreground instance cannot
    # dominate solely because it contains many corners.
    for y in range(0, h, 72):
        for x in range(0, w, 72):
            p = cv.goodFeaturesToTrack(a[y:y+72, x:x+72], 28, .012, 5)
            if p is not None:
                pts.append(p + np.float32([x, y]))
    if not pts:
        return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    p = np.concatenate(pts)
    opts = dict(winSize=(21, 21), maxLevel=3)
    q, st, err = cv.calcOpticalFlowPyrLK(a, b, p, None, **opts)
    back, st2, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, **opts)
    p, q, back = [r.reshape(-1, 2) for r in (p, q, back)]
    ok = (st[:, 0] == 1) & (st2[:, 0] == 1) & (err[:, 0] < 26)
    ok &= (np.linalg.norm(p - back, axis=1) < .95)
    ok &= ((q >= 2) & (q < [w-2, h-2])).all(axis=1)
    return p[ok], q[ok]


def well_spread(p, w, h):
    if len(p) < 32:
        return False
    cells = np.clip((p / [w/4, h/3]).astype(int), 0, [3, 2])
    return len(np.unique(cells, axis=0)) >= 6 and np.ptp(p, axis=0).min() > .32 * min(h, w)


def project(p, H):
    ph = p @ H[:, :2].T + H[:, 2]
    with np.errstate(divide='ignore', invalid='ignore'):
        return ph[..., :2] / ph[..., 2:3]


def epi_error(p, q, F):
    # Symmetric first-order geometric residual (Sampson distance in pixels).
    lq = p @ F[:, :2].T + F[:, 2]
    lp = q @ F.T[:, :2].T + F.T[:, 2]
    numerator = abs((q * lq[..., :2]).sum(axis=-1) + lq[..., 2])
    denom = np.sqrt((lq[..., :2] ** 2 + lp[..., :2] ** 2).sum(axis=-1))
    return numerator / np.maximum(denom, 1e-9), denom


def background(p, q, w, h):
    # Evaluate on held-out tracks; favor the homography when a single plane or
    # pure rotation already explains almost all of the reliable observations.
    if not well_spread(p, w, h):
        return None, None, 0, 0
    train = np.arange(len(p)) % 4 != 0
    H, _ = cv.findHomography(p[train], q[train], cv.RANSAC, 1.7)
    F, _ = cv.findFundamentalMat(p[train], q[train], cv.USAC_MAGSAC, 1.25, .999, 6000)
    u, v = p[~train], q[~train]
    h_ok = np.linalg.norm(project(u, H) - v, axis=1) < 1.7 if H is not None else np.zeros(len(u), bool)
    if F is not None and F.shape == (3, 3) and np.isfinite(F).all():
        f_ok = epi_error(u, v, F)[0] < 1.25
    else:
        f_ok = np.zeros(len(u), bool)
    hf, ff = h_ok.mean(), f_ok.mean()
    h_valid = hf >= .55 and well_spread(u[h_ok], w, h)
    f_valid = ff >= .58 and well_spread(u[f_ok], w, h)
    # Additional F inliers outside the dominant plane are evidence of parallax,
    # not independent motion. Don't fall back to a poor plane for such a pair.
    if f_valid and (not h_valid or (hf < .93 and (f_ok & ~h_ok).mean() >= .12)):
        return 'epipolar', F, hf, ff
    if h_valid:
        return 'homography', H, hf, ff
    return None, None, hf, ff


def remap(image, q):
    return cv.remap(image, q[..., 0], q[..., 1], cv.INTER_LINEAR)


def evidence(a, b, xy, dis, texture):
    h, w = a.shape
    p, q = sparse_tracks(a, b)
    kind, matrix, hf, ff = background(p, q, w, h)
    report = [kind or 'unreliable', len(p), round(hf, 3), round(ff, 3)]
    if kind is None:
        return None, None, report
    f = dis.calc(a, b, None)
    back = dis.calc(b, a, None)
    q = xy + f
    valid = ((q >= 2) & (q < [w-2, h-2])).all(axis=-1)
    valid &= np.linalg.norm(f + remap(back, q), axis=-1) < 1.25 + .05 * np.linalg.norm(f, axis=-1)
    # The confidence gate rejects occlusion and unsupported flow, not foreground.
    # Color/shape refinement later restores motionless-looking interiors.
    valid &= cv.blur(cv.absdiff(a, remap(b, q)).astype(np.float32), (5,5)) < 22
    if kind == 'epipolar':
        err, cond = epi_error(xy, q, matrix)
        valid &= cond > .13 * np.median(cond)
    else:
        err = np.linalg.norm(project(xy, matrix) - q, axis=-1)
    valid &= np.isfinite(err)
    # Flat-area flow may be confident under forward/backward and photometric
    # tests just because many matches look identical. Seek actual structure.
    valid &= texture
    r = err[valid]
    if not len(r):
        return None, None, report
    med = np.median(r)
    floor = 1.55 if kind == 'epipolar' else 2.0
    threshold = max(floor, med + 3.2 * 1.4826 * np.median(np.abs(r - med)))
    # 0=no observation, 1=valid and consistent, 2=motion cue.
    vote = np.zeros(a.shape, np.uint8)
    vote[valid] = 1
    vote[valid & (err > threshold)] = 2
    return vote, threshold, report


def clean(mask, min_area):
    m = cv.morphologyEx(mask.astype(np.uint8), cv.MORPH_CLOSE,
                       cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5)))
    _, cc, areas, _ = cv.connectedComponentsWithStats(m, connectivity=8)
    keep = areas[:, cv.CC_STAT_AREA] >= min_area
    keep[0] = False
    return keep[cc]


def overlay(f, m, color):
    out = f.copy()
    out[m] = np.rint(.47 * out[m] + .53 * np.array(color)).astype(np.uint8)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('directory', type=Path, help='diagnostics; not submission files')
    parser.add_argument('--fps', type=float, default=5)
    parser.add_argument('--width', type=int, default=640, help='maximum working width')
    parser.add_argument('--lags', type=float, nargs='+', default=[.10, .20])
    args = parser.parse_args()
    cv.setNumThreads(2)
    cv.setRNGSeed(0)
    if args.width < 32 or any(not np.isfinite(t) or t <= 0 for t in args.lags):
        parser.error('Expected width >= 32 and positive finite comparison lags')
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(0)
    out = args.directory
    if out.exists() and any(out.iterdir()):
        parser.error('Use a fresh diagnostic directory to avoid stale sample images')
    for sub in ['frames', 'seeds', 'overlays']:
        (out / sub).mkdir(exist_ok=True, parents=True)
    with (out / 'pairs.csv').open('w', newline='') as file, (out / 'samples.csv').open('w', newline='') as sample_file:
        csv_out = csv.writer(file)
        csv_out.writerow(['sample', 'source', 'reference', 'model', 'tracks',
                          'H_inlier_fraction', 'F_inlier_fraction', 'threshold_work_px'])
        samples = csv.writer(sample_file)
        samples.writerow(['sample', 'source'])
        for k, i, js, frames in windows(args.video, args.fps, args.lags):
            samples.writerow([k, i])
            f = frames[i]
            H, W = f.shape[:2]
            w = min(W, args.width)
            h = max(1, round(H*w/W))
            if k == 0:
                xy = np.dstack(np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)))
            gray = {j: cv.cvtColor(cv.resize(frames[j], (w,h), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY)
                    for j in [i,*js]}
            eig = cv.cornerMinEigenVal(gray[i], blockSize=7)
            texture = cv.dilate(eig, np.ones((7,7), np.uint8)) > .000055
            valid = np.zeros((h,w), np.uint16)
            support = np.zeros_like(valid)
            for j in js:
                votes, thr, info = evidence(gray[i], gray[j], xy, dis, texture)
                csv_out.writerow([k, i, j, *info, thr])
                if votes is not None:
                    valid += (votes > 0)
                    support += (votes == 2)
            # Soft cues are deliberately retained for review (including pixels
            # visible on only one side). Strong seeds require repeated support.
            soft = clean(support >= 1, max(10, round(h*w*.00005)))
            strong = clean((support >= 2) & (support * 2 >= valid), max(10, round(h*w*.00004)))
            m = np.where(strong, 255, np.where(soft, 128, 0)).astype(np.uint8)
            m = cv.resize(m, (W,H), interpolation=cv.INTER_NEAREST)
            name = f'{k:04d}.png'
            view = overlay(overlay(f, m == 128, (0, 210, 255)), m == 255, (30, 30, 255))
            cv.putText(view, f'{k} | src {i} | {len(js)} refs', (8, 30), 0, .8, (0,0,0), 4)
            cv.putText(view, f'{k} | src {i} | {len(js)} refs', (8, 30), 0, .8, (255,255,255), 1)
            for sub, image in [('frames', f), ('seeds', m), ('overlays', view)]:
                if not cv.imwrite(str(out / sub / name), image):
                    raise OSError(f'Could not write {out / sub / name}')


if __name__ == '__main__':
    main()
