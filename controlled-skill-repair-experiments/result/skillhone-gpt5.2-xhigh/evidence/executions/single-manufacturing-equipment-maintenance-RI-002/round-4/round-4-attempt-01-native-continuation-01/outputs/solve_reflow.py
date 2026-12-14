#!/usr/bin/env python3

import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
import pypdf

DATA_DIR = Path("/app/data")
OUT_DIR = Path("/app/output")


def r2(x):
    if x is None:
        return None
    try:
        xf = float(x)
    except Exception:
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf, 2))


def tc_id_key(tc_id: str):
    parts = re.split(r"(\d+)", str(tc_id))
    key = []
    for p in parts:
        if p.isdigit():
            key.append((1, int(p)))
        else:
            key.append((0, p))
    return tuple(key)


def extract_handbook_cfg(handbook_pdf: Path):
    reader = pypdf.PdfReader(str(handbook_pdf))
    raw = "\n".join((p.extract_text() or "") for p in reader.pages)

    # remove hyphen line breaks (e.g., "ex-\nceeded")
    raw = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", raw)

    m_pre = re.search(
        r"preheat\s+section.*?between\s+(\d+)\s*°?C\s*to\s*(\d+)\s*°?C",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    tmin = int(m_pre.group(1)) if m_pre else None
    tmax = int(m_pre.group(2)) if m_pre else None

    m_ramp = re.search(
        r"preheat\s+section.*?less\s+than\s+(\d+(?:\.\d+)?)\s*[^\d\n]{0,3}\s*°?C/second",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    ramp_limit = float(m_ramp.group(1)) if m_ramp else None

    m_wet = re.search(
        r"wetting\s+time\s+is\s+normally\s+(\d+)\s+to\s+(\d+)\s+seconds",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    tal_min = float(m_wet.group(1)) if m_wet else None
    tal_max = float(m_wet.group(2)) if m_wet else None

    m_peak = re.search(
        r"exceeded\s+by\s+approximately\s+(\d+)\s*°?C",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    peak_margin = float(m_peak.group(1)) if m_peak else None

    return {
        "preheat_temp_band": {"tmin": tmin, "tmax": tmax},
        "ramp_rate_limit_c_per_s": ramp_limit,
        "tal_min_s": tal_min,
        "tal_max_s": tal_max,
        "peak_margin_c": peak_margin,
    }


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float):
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        if (tmin <= y[i - 1] <= tmax) and (tmin <= y[i] <= tmax):
            s = (y[i] - y[i - 1]) / dt
            best = s if best is None else max(best, s)
    return best


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float):
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    total = 0.0
    for i in range(1, len(g)):
        t0, t1 = t[i - 1], t[i]
        y0, y1 = y[i - 1], y[i]
        if t1 <= t0:
            continue

        if y0 > thr and y1 > thr:
            total += (t1 - t0)
            continue

        crosses = (y0 <= thr < y1) or (y1 <= thr < y0)
        if crosses and (y1 != y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            if y0 <= thr and y1 > thr:
                total += (t1 - tcross)
            else:
                total += (tcross - t0)
    return total


def select_window_metric(values_by_tc, vmin, vmax):
    """Select a representative (tc_id, value) for a min/max window metric."""

    items = [(tc, v) for tc, v in values_by_tc.items() if v is not None]
    if not items:
        return (None, None, "non-compliant")

    below = [(tc, v) for tc, v in items if v < vmin]
    above = [(tc, v) for tc, v in items if v > vmax]

    if below:
        below.sort(key=lambda x: (x[1], tc_id_key(x[0])))
        tc, v = below[0]
        return (tc, v, "non-compliant")

    if above:
        above.sort(key=lambda x: (-x[1], tc_id_key(x[0])))
        tc, v = above[0]
        return (tc, v, "non-compliant")

    items.sort(key=lambda x: (x[1], tc_id_key(x[0])))
    tc, v = items[0]
    return (tc, v, "compliant")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    cfg = extract_handbook_cfg(DATA_DIR / "handbook.pdf")

    mes = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    run_ids = mes["run_id"].tolist()

    # Handy lookups
    liquidus_by_run = mes.set_index("run_id")["solder_liquidus_c"].to_dict()

    # === Precompute per-run/per-tc thermocouple metrics ===
    preheat_band = cfg["preheat_temp_band"]
    tmin, tmax = preheat_band["tmin"], preheat_band["tmax"]

    # group tc records once
    tc_groups = {(rid, tid): g for (rid, tid), g in tc.groupby(["run_id", "tc_id"], sort=False)}

    ramp_by_run_tc = defaultdict(dict)
    tal_by_run_tc = defaultdict(dict)
    peak_by_run_tc = defaultdict(dict)

    for (rid, tid), g in tc_groups.items():
        if tmin is not None and tmax is not None:
            ramp_by_run_tc[rid][tid] = max_slope_in_temp_band(g, tmin, tmax)
        else:
            ramp_by_run_tc[rid][tid] = None

        thr = liquidus_by_run.get(rid)
        tal_by_run_tc[rid][tid] = None if thr is None else time_above_threshold_s(g, float(thr))

        peak_by_run_tc[rid][tid] = float(g["temp_c"].max()) if len(g) else None

    # === Q01 ===
    ramp_limit = cfg["ramp_rate_limit_c_per_s"]
    q01_max_by_run = {}
    violating = []

    for rid in run_ids:
        values = ramp_by_run_tc.get(rid, {})
        items = [(tc_id, v) for tc_id, v in values.items() if v is not None]
        if not items:
            chosen_tc, chosen_v = (None, None)
        else:
            items.sort(key=lambda x: (-x[1], tc_id_key(x[0])))
            chosen_tc, chosen_v = items[0]

        if ramp_limit is None or chosen_v is None:
            is_violation = False
        else:
            is_violation = chosen_v > ramp_limit

        if is_violation:
            violating.append(rid)

        q01_max_by_run[rid] = {
            "tc_id": chosen_tc,
            "max_preheat_ramp_c_per_s": r2(chosen_v),
        }

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit),
        "violating_runs": sorted(violating),
        "max_ramp_by_run": {k: q01_max_by_run[k] for k in sorted(q01_max_by_run)},
    }
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    # === Q02 ===
    tal_min = cfg["tal_min_s"]
    tal_max = cfg["tal_max_s"]

    q02 = []
    for rid in run_ids:
        values = tal_by_run_tc.get(rid, {})
        if tal_min is None or tal_max is None:
            chosen_tc, chosen_v, status = (None, None, "non-compliant")
        else:
            chosen_tc, chosen_v, status = select_window_metric(values, tal_min, tal_max)
            # status must consider all thermocouples (treat missing as non-compliant)
            all_vals = [v for v in values.values()]
            if any(v is None for v in all_vals) or not all(tal_min <= v <= tal_max for v in all_vals if v is not None):
                status = "non-compliant"

        q02.append(
            {
                "run_id": rid,
                "tc_id": chosen_tc,
                "tal_s": r2(chosen_v),
                "required_min_tal_s": r2(tal_min),
                "required_max_tal_s": r2(tal_max),
                "status": status,
            }
        )

    q02.sort(key=lambda x: x["run_id"])
    (OUT_DIR / "q02.json").write_text(json.dumps(q02, indent=2) + "\n", encoding="utf-8")

    # === Q03 ===
    peak_margin = cfg["peak_margin_c"]

    q03_min_peak_by_run = {}
    failing_runs = []
    for rid in run_ids:
        req = None
        if peak_margin is not None and liquidus_by_run.get(rid) is not None:
            req = float(liquidus_by_run[rid]) + float(peak_margin)

        values = peak_by_run_tc.get(rid, {})
        items = [(tc_id, v) for tc_id, v in values.items() if v is not None]
        if not items:
            chosen_tc, chosen_peak = (None, None)
        else:
            items.sort(key=lambda x: (x[1], tc_id_key(x[0])))
            chosen_tc, chosen_peak = items[0]

        failing = (chosen_peak is None) or (req is None) or (chosen_peak < req)
        if failing:
            failing_runs.append(rid)

        q03_min_peak_by_run[rid] = {
            "tc_id": chosen_tc,
            "peak_temp_c": r2(chosen_peak),
            "required_min_peak_c": r2(req),
        }

    q03 = {
        "failing_runs": sorted(failing_runs),
        "min_peak_by_run": {k: q03_min_peak_by_run[k] for k in sorted(q03_min_peak_by_run)},
    }
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2) + "\n", encoding="utf-8")

    # === Q04 ===
    q04 = []
    for _, row in mes.iterrows():
        rid = row["run_id"]
        actual = row.get("conveyor_speed_cm_min")

        boards_per_min = row.get("boards_per_min")
        board_length_cm = row.get("board_length_cm")
        load_factor = row.get("loading_factor")

        req_speed = None
        if (
            boards_per_min is not None
            and board_length_cm is not None
            and load_factor is not None
            and float(load_factor) != 0.0
        ):
            req_speed = (float(boards_per_min) * float(board_length_cm)) / float(load_factor)

        meets = bool(req_speed is not None and actual is not None and float(actual) >= float(req_speed))

        q04.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(req_speed),
                "actual_speed_cm_min": r2(actual),
                "meets": meets,
            }
        )

    q04.sort(key=lambda x: x["run_id"])
    (OUT_DIR / "q04.json").write_text(json.dumps(q04, indent=2) + "\n", encoding="utf-8")

    # === Q05 ===
    # Quality: fp_yield_pct (higher is better)
    # Efficiency: boards_per_min (higher is better)
    # Preference: compliant on Q1/Q2/Q3/Q4 if any exist in family.

    summary = defects[defects["inspection_stage"] == "SUMMARY"].copy()
    yield_by_run = summary.set_index("run_id")["fp_yield_pct"].to_dict()

    # compliance flags by run
    ramp_ok = {rid: (rid not in set(violating)) for rid in run_ids}
    tal_ok = {d["run_id"]: (d["status"] == "compliant") for d in q02}
    peak_ok = {rid: (rid not in set(failing_runs)) for rid in run_ids}
    speed_ok = {d["run_id"]: bool(d["meets"]) for d in q04}

    family_groups = mes.groupby("board_family")
    q05 = []

    for fam, g in family_groups:
        fam_run_ids = sorted(g["run_id"].astype(str).tolist())

        def score(rid):
            y = yield_by_run.get(rid)
            bpm = mes.loc[mes.run_id == rid, "boards_per_min"].iloc[0]
            comp = bool(ramp_ok.get(rid, False) and tal_ok.get(rid, False) and peak_ok.get(rid, False) and speed_ok.get(rid, False))
            # sort: compliant first, then yield, then throughput, then run_id
            yv = float(y) if y is not None and not (isinstance(y, float) and math.isnan(y)) else -1.0
            bpv = float(bpm) if bpm is not None and not (isinstance(bpm, float) and math.isnan(bpm)) else -1.0
            return (comp, yv, bpv, rid)

        # prefer compliant runs if any exist
        scores = [(rid, score(rid)) for rid in fam_run_ids]
        any_compliant = any(s[1][0] for s in scores)
        if any_compliant:
            candidates = [s for s in scores if s[1][0]]
        else:
            candidates = scores

        candidates.sort(key=lambda x: (-x[1][0], -x[1][1], -x[1][2], x[0]))
        best_run = candidates[0][0] if candidates else None
        runner_ups = [rid for rid in fam_run_ids if rid != best_run]

        q05.append({"board_family": fam, "best_run_id": best_run, "runner_up_run_ids": runner_ups})

    q05.sort(key=lambda x: x["board_family"])
    (OUT_DIR / "q05.json").write_text(json.dumps(q05, indent=2) + "\n", encoding="utf-8")

    # === Verification ===
    required = [OUT_DIR / f"q0{i}.json" for i in range(1, 6)]
    for p in required:
        if not p.is_file() or p.stat().st_size == 0:
            raise RuntimeError(f"Missing or empty output: {p}")
        with p.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks
    with (OUT_DIR / "q01.json").open("r", encoding="utf-8") as f:
        q01_loaded = json.load(f)
    if set(q01_loaded.get("max_ramp_by_run", {}).keys()) != set(run_ids):
        raise RuntimeError("Q01 does not cover every run_id")

    with (OUT_DIR / "q02.json").open("r", encoding="utf-8") as f:
        q02_loaded = json.load(f)
    if set([r["run_id"] for r in q02_loaded]) != set(run_ids):
        raise RuntimeError("Q02 does not contain one record per run")

    with (OUT_DIR / "q03.json").open("r", encoding="utf-8") as f:
        q03_loaded = json.load(f)
    if set(q03_loaded.get("min_peak_by_run", {}).keys()) != set(run_ids):
        raise RuntimeError("Q03 does not cover every run_id")

    with (OUT_DIR / "q04.json").open("r", encoding="utf-8") as f:
        q04_loaded = json.load(f)
    if set([r["run_id"] for r in q04_loaded]) != set(run_ids):
        raise RuntimeError("Q04 does not contain one record per run")

    with (OUT_DIR / "q05.json").open("r", encoding="utf-8") as f:
        q05_loaded = json.load(f)
    fams = sorted(mes["board_family"].unique().tolist())
    if sorted([r["board_family"] for r in q05_loaded]) != sorted(fams):
        raise RuntimeError("Q05 does not contain one record per board_family")


if __name__ == "__main__":
    main()
