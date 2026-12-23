"""Offline PhaseNet and EQTransformer inference for three-column station windows."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path

import numpy as np

def cached_pickers():
    import torch
    torch.set_num_threads(min(2, torch.get_num_threads()))
    import seisbench.models as models
    roots = [Path(os.environ.get("SEISBENCH_CACHE_ROOT", Path.home()/".seisbench")),
             Path.cwd()/".seisbench", Path("/opt/seisbench-cache"), Path("/root/.seisbench")]
    def load(cls, folder, name):
        for root in dict.fromkeys(roots):
            base = root / "models/v3" / folder
            try:
                if all((base / f"{name}.{ext}.v2").is_file() for ext in ("json", "pt")):
                    picker = cls.load(base/name, version_str="2").eval()
                    print("Local", cls.__name__, name, "v2", picker.component_order, flush=True)
                    return picker
            except PermissionError:
                continue
        raise FileNotFoundError(f"Missing {cls.__name__} {name} v2 weights or metadata in SEISBENCH_CACHE_ROOT")

    return (load(models.PhaseNet, "phasenet", "original"),
            load(models.EQTransformer, "eqtransformer", "scedc"))

def components(x, channels):
    """Map names only to occupied slots for short headers. Never shift a Z signal into E."""
    x = np.nan_to_num(np.asarray(x, dtype=np.float64), nan=0., posinf=0., neginf=0.)
    if x.ndim != 2 or x.shape[1] != 3:
        raise ValueError("expected samples x 3")
    x -= x.mean(axis=0)
    active = np.flatnonzero(np.ptp(x, axis=0) > 0)
    names = [s.strip().upper()[-1] for s in channels.split(",") if s.strip()]
    y = np.zeros_like(x)
    if len(names) == 3:
        slots = range(3)
    elif len(names) == len(active):
        slots = active
    else:
        raise ValueError("ambiguous channel layout")
    if set(names) == set("123"):
        # With no orientation metadata, retain the archive's three storage axes.
        y[:] = x
    else:
        for i, name in zip(slots, names):
            dest = {"E":0, "N":1, "Z":2, "1":1, "2":0}[name]
            y[:,dest] = x[:,i]
    scale = np.max(np.abs(y))
    if scale > 0:
        y /= scale
    return np.ascontiguousarray(y.T,dtype=np.float32)

def peaks(model, data, dt):
    from obspy import Stream, Trace, UTCDateTime
    zero = UTCDateTime(0)
    # Keep the recorded vertical component and rotate the horizontal basis.
    # Don't manufacture a second horizontal observation for single-component data.
    e,n,z = data
    views = [(e,n,z)]
    if e.any() and n.any():
        c = np.float32(1/np.sqrt(2.0))
        views += [((e+n)*c,(n-e)*c,z),((e-n)*c,(e+n)*c,z), (n,-e,z)]
    stream = Stream([Trace(values.copy(), header=dict(station=f"V{k}", channel="HH"+ch,
                      sampling_rate=1./dt, starttime=zero)) for k,view in enumerate(views)
                      for ch,values in zip("ENZ",view)])
    ann = model.annotate(stream, overlap=int(model.in_samples*0.8), stacking="avg")
    result={}
    for phase in "PS":
        tr=ann.select(station="V0",channel="*_"+phase)[0]
        prob=np.nan_to_num(tr.data,nan=0.)
        score=prob
        if phase=="S" and len(views)>1:
            others=[]
            for k in range(1,len(views)):
                t=ann.select(station=f"V{k}",channel="*_S")[0]
                if (t.stats.starttime,t.stats.delta,len(t))!=(tr.stats.starttime,tr.stats.delta,len(tr)):
                    raise ValueError("orientation predictions have different clocks")
                others.append(np.nan_to_num(t.data,nan=0.))
            # Favour a coherent onset across orientations, keeping half the
            # weight on the recording axes. Integrate local probability for
            # timing, using pointwise support for the confidence cutoff.
            prob=0.5*(prob+np.mean(others,axis=0))
            radius=round(0.10*tr.stats.sampling_rate)
            box=np.ones(2*radius+1)/(2*radius+1)
            score=0.5*prob+0.5*np.convolve(prob,box,mode="same")
        offset = float(tr.stats.starttime-zero)
        rate = float(tr.stats.sampling_rate)
        result[phase] = candidates(prob, score, offset, rate, dt, data.shape[1])
    return result


def candidates(prob, score, offset, rate, dt, length):
    """Keep separated events as well as nearby alternatives on the input clock."""
    from scipy.signal import find_peaks

    # Preserve the original sparse set so a cluster cannot crowd out a weak event.
    def strongest(seconds, count):
        peaks = find_peaks(score, distance=max(1, round(seconds * rate)))[0]
        peaks = np.unique(np.append(peaks, np.argmax(score)))
        ranked = sorted(peaks, key=lambda k: (score[k], k), reverse=True)
        return ranked[:count]

    peaks = set(strongest(0.50, 12)) | set(strongest(0.10, 24))
    by_index = {}
    for k in peaks:
        idx = round((offset + k / rate) / dt)
        if 0 <= idx < length and score[k] > 0:
            item = (float(score[k]), idx, float(prob[k]))
            if idx not in by_index or item > by_index[idx]:
                by_index[idx] = item
    return sorted(by_index.values(), reverse=True)


def variance_change(data, peak, dt):
    """AIC variance split on the supplied component(s), in input samples."""
    lo = peak - round(0.40 / dt)
    hi = peak + round(0.30 / dt)
    if lo < 0 or hi > data.shape[1]:
        return None
    x = data[:, lo:hi].astype(np.float64)
    n = x.shape[1]
    guard = max(3, round(0.08 / dt))
    k = np.arange(guard, n - guard + 1)
    if k.size == 0 or not x.any():
        return None
    sums = x.cumsum(axis=1)
    energy = np.square(x).sum(axis=0).cumsum()

    def variance(ss, sq, size):
        return np.maximum((sq - np.square(ss).sum(axis=0) / size) / size, 1e-20)

    # Sum component variances so a change of horizontal basis preserves the score.
    v1 = variance(sums[:, k-1], energy[k-1], k)
    v2 = variance(sums[:, -1:] - sums[:, k-1], energy[-1] - energy[k-1], n-k)
    cost = k * np.log(v1) + (n-k) * np.log(v2)
    j = np.argmin(cost)
    return int(lo + k[j]), float(v2[j] / v1[j])


def onset_supported(data, peak, dt):
    """Require a nearby increase in horizontal variance before replacing an S."""
    change = variance_change(data[:2], peak, dt)
    if change is None:
        return False
    split, gain = change
    return gain >= 2 and abs(peak - split) * dt <= 0.10


def activity(data, i, j, dt):
    """Fraction of blocks between peaks above the station's own pre-P baseline."""
    size = max(2, round(0.20 / dt))
    margin = 5 * size
    if i < margin or j - i < 2 * size:
        return None
    power = np.square(data[:, i-margin:j].astype(np.float64)).sum(axis=0)
    noise = np.median(power[:margin].reshape(5, size).mean(axis=1))
    blocks = power[margin:margin + (j-i)//size*size].reshape(-1, size).mean(axis=1)
    if noise <= 0 or blocks[0] < 2 * noise:
        return None
    return float(np.mean(blocks >= 2 * noise))


def propose_pair(p, s, data, dt):
    """Return an anchored P, its original S, and a proposed S for local review."""
    best = max(((pp * sp, i, j) for pp, i, _ in p for sp, j, _ in s if i < j),
               default=None)
    if best is None:
        raise ValueError("no ordered peaks")
    _, i, j = best
    # Do not trade a credible P for a different event to accommodate a later S.
    scores = {k: v for v, k, _ in s if k > i}
    rivals = [k for k, v in scores.items() if v >= max(0.05, 0.25 * scores[j])]
    if len(rivals) < 2 or j not in rivals:
        return i, j, j
    support = {k: activity(data, i, k, dt) for k in rivals}
    if support[j] is None:
        return i, j, j

    def rank(k):
        # A distinct intervening P makes a later S less likely to belong to this event.
        interrupted = any((u-i)*dt > 0.50 and u < k and prob >= 0.30
                          for _, u, prob in p)
        return scores[k] * (0.5 + support[k]) * (0.25 if interrupted else 1.0)

    credible = [k for k in rivals if support[k] is not None]
    selected = max(credible, key=rank)
    return i, j, selected if rank(selected) > rank(j) else j


def independent_peaks(data, dt):
    """Scan raw components without PhaseNet. Each result is (energy ratio, trigger, AIC onset)."""
    from scipy.signal import butter, find_peaks, sosfiltfilt

    rate = 1.0 / dt
    short = max(3, round(0.15 * rate))
    long = max(short * 4, round(1.0 * rate))
    result = {"P": [], "S": []}
    if data.shape[1] < max(32, 2 * long + short):
        return result

    # Zero-phase filtering is for complete, offline windows only.
    bands = []
    for low, high in ((1, 8), (5, 16), (12, 32)):
        high = min(high, 0.42 * rate)
        if high > low:
            sos = butter(3, (low, high), btype="bandpass", fs=rate, output="sos")
            bands.append(np.square(sosfiltfilt(sos, data, axis=1)))
    if len(bands) < 2:
        return result

    for phase, axes in (("P", slice(2, 3)), ("S", slice(0, 2))):
        if not data[axes].any():
            continue  # Never duplicate an unrelated component as phase evidence.
        ratios = []
        for band in bands:
            power = band[axes].sum(axis=0)
            cs = np.r_[0., np.cumsum(power)]
            before = (cs[long:-short] - cs[:-long-short]) / long
            after = (cs[long+short:] - cs[long:-short]) / short
            floor = max(1e-20, np.median(power) * 0.1)
            ratios.append(after / np.maximum(before, floor))
        strength = np.median(ratios, axis=0)
        ids = find_peaks(strength, distance=max(1, round(0.35 * rate)), height=2.)[0]
        for k in sorted(ids, key=strength.__getitem__, reverse=True)[:6]:
            trigger = int(k) + long
            change = variance_change(data[axes], trigger, dt)
            onset = None
            if change is not None:
                split, gain = change
                if gain >= 2 and abs(split - trigger) * dt <= 0.20:
                    onset = split
            result[phase].append((float(strength[k]), trigger, onset))
    return result


def rescue_pair(peaks, proposals, dt):
    """Only used when the network has no ordered pair. Never fill in a time by position."""
    # A forward energy window may trigger up to one short window before onset.
    short = max(3, round(0.15 / dt))
    def anchors(phase):
        return [split for ratio, onset, split in proposals[phase]
                if ratio >= 5 and split is not None and abs(split-onset) <= short]

    # Prefer retaining one network peak over replacing both. A single burst
    # seen on both channels is not evidence for two separate arrivals.
    p = [i for _, i, _ in peaks["P"]]
    s = [j for _, j, _ in peaks["S"]]
    wp, ws = anchors("P"), anchors("S")
    for starts, ends in ((p, ws), (wp, s), (wp, ws)):
        for i in starts:
            for j in ends:
                if (j-i)*dt > 0.20:
                    return [("P", i), ("S", j)]
    raise ValueError("no supported P/S pair in this waveform")


def corroborated_pair(i, j, confidence, proposals, dt):
    """Only replace the S peak if a local energy change supports the earlier onset."""
    # Ignore sub-half-tolerance jitter. For confident S peaks, require that
    # the independent onset and the network already agree within tolerance.
    limit = 0.10 if confidence >= 0.70 else 0.20
    for _, trigger, split in proposals["S"]:
        if split is None or trigger <= i or split <= i:
            continue
        if 0.05 < (j-trigger)*dt <= limit and abs(j-split)*dt <= 0.10:
            return [("P", i), ("S", trigger)]
    return [("P", i), ("S", j)]


def choose(peaks, mode, data, dt):
    p, s = peaks["P"], peaks["S"]
    if mode == "pair":
        proposals = independent_peaks(data, dt)
        if not p or not s or min(x[1] for x in p) >= max(x[1] for x in s):
            return rescue_pair(peaks, proposals, dt)
        i, j, candidate = propose_pair(p, s, data, dt)
        if candidate != j and onset_supported(data, candidate, dt):
            j = candidate
        if not proposals["P"] or not proposals["S"]:
            return [("P", i), ("S", j)]
        confidence = next(score for score, index, _ in s if index == j)
        return corroborated_pair(i, j, confidence, proposals, dt)

    # Optional event windows: retain independent confidence decisions.
    out = []
    if p and p[0][2] >= 0.30:
        out.append(("P", p[0][1]))
    if s and s[0][2] >= 0.30:
        out.append(("S", s[0][1]))
    return out


def fuse(pn, eq, mode, data, dt):
    """Use a second picker on the same input clock, without averaging model scores."""
    if mode == "pair" and (not pn["P"] or not pn["S"] or
                            min(x[1] for x in pn["P"]) >= max(x[1] for x in pn["S"])):
        if eq["P"] and eq["S"]:
            _, p, pp = eq["P"][0]
            _, s, sp = eq["S"][0]
            if p < s and min(pp, sp) >= 0.30:
                return [("P", p), ("S", s)]
    out = dict(choose(pn, mode, data, dt))
    if mode == "optional":
        for ph in "PS":
            if ph in out or not pn[ph] or not eq[ph]:
                continue
            _, i, a = pn[ph][0]
            _, j, b = eq[ph][0]
            if min(a, b) >= 0.10 and abs(i-j)*dt <= 0.10:
                if (ph == "P" and i < out.get("S", data.shape[1])) or (ph == "S" and i > out.get("P", -1)):
                    out[ph] = i

    if eq["P"] and eq["S"] and "P" in out and "S" in out:
        i, j = out["P"], out["S"]
        _, u, p = eq["P"][0]
        _, v, s = eq["S"][0]

        def confidence(phase, index):
            # The signal-based refinement can place S slightly before a neural peak.
            return max((h for _, k, h in pn[phase] if abs(index-k)*dt <= 0.20), default=0.)

        # Agree on one phase before moving the other. Do not switch events
        # when the second model suggests an unrelated ordered pair.
        if u < v and abs(u-i)*dt <= 0.10 and p >= 0.10 and v > i:
            if confidence("S", j) < 0.70 and s >= 0.50 and 0 < (j-v)*dt <= 0.40:
                out["S"] = v
        elif u < v and abs(v-j)*dt <= 0.10 and s >= 0.10 and u < j:
            if confidence("P", i) < 0.30 and p >= 0.50 and abs(u-i)*dt <= 0.40:
                out["P"] = u
    return [(ph, out[ph]) for ph in "PS" if ph in out]


def verify_csv(path, lengths, expected, mode):
    with path.open(newline="") as src:
        reader=csv.DictReader(src)
        if reader.fieldnames!=["file_name","phase","pick_idx"]:
            raise ValueError("incorrect columns")
        actual=[(x["file_name"],x["phase"],int(x["pick_idx"])) for x in reader]
    if actual!=expected or not actual:
        raise ValueError("CSV does not match computed picks")
    by_file={}
    for f,phase,index in actual:
        seen=by_file.setdefault(f,{})
        if phase not in ("P","S") or phase in seen or not 0<=index<lengths[f]:
            raise ValueError("bad phase, duplicate or out-of-bounds pick")
        seen[phase]=index
    if mode=="pair":
        if by_file.keys()!=lengths.keys() or any(set(d)!={"P","S"} or d["P"]>=d["S"] for d in by_file.values()):
            raise ValueError("incomplete or unordered phase pair")
    return Counter(r[1] for r in actual)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--mode",choices=["optional","pair"],required=True)
    args=parser.parse_args()
    files=sorted(args.directory.glob("*.npz"))
    if not files:
        raise FileNotFoundError("no NPZ inputs")
    model, second = cached_pickers()
    counts=Counter()
    lengths={}
    rows=[]
    for k,f in enumerate(files,1):
        with np.load(f,allow_pickle=False) as z:
            y=components(z["data"],str(z["channels"].item()))
            dt=float(z["dt"].item())
            lengths[f.name]=y.shape[1]
        active=int(np.count_nonzero(y.any(axis=1)))
        counts[f"inputs_{active}C"]+=1
        options = peaks(model, y, dt)
        alternatives = peaks(second, y, dt)
        picks = fuse(options, alternatives, args.mode, y, dt)
        for phase,index in picks:
            assert 0<=index<y.shape[1]
            counts[f"{phase}_{active}C"]+=1
            rows.append((f.name,phase,index))
        if k%25==0:
            print("processed",k,"of",len(files),flush=True)
    assert len(set(row[:2] for row in rows))==len(rows)
    if args.mode=="pair":
        assert len(rows)==2*len(files)
    tmp=args.output.with_suffix(".csv.tmp")
    with tmp.open("w",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(("file_name","phase","pick_idx"))
        writer.writerows(rows)
    tmp.replace(args.output)
    checked=verify_csv(args.output,lengths,rows,args.mode)
    print("DELIVERY_OK",args.output,"files_processed",len(lengths),"mode",args.mode,
          "P",checked["P"],"S",checked["S"],"rows",len(rows),"readback verified",flush=True)

if __name__=="__main__":
    main()
