#!/usr/bin/env python3
import json
import math
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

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


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float) -> Optional[float]:
    if df_tc.empty:
        return None
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    total = 0.0
    used = False
    for i in range(1, len(g)):
        t0, t1 = t[i - 1], t[i]
        y0, y1 = y[i - 1], y[i]
        if t1 <= t0:
            continue
        used = True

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
    if not used:
        return None
    return total


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float) -> Optional[float]:
    if df_tc.empty:
        return None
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


def safe_float(v) -> Optional[float]:
    if v is None:
        return None
    try:
        x = float(v)
    except Exception:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return x


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    runs = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    runs["run_id"] = runs["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    # Handbook-derived rules (extracted from /app/data/handbook.pdf text):
    # - Preheat: assembly typically heated to 100C-150C.
    # - Preheat ramp critical parameter: rate of rise < 2 C/s.
    # - Wetting time (TAL): time above solder melting point (liquidus) normally 30-60 s.
    # - Peak requirement: solder melting point must be exceeded by approximately 20C.
    preheat_band = (100.0, 150.0)
    ramp_limit_c_per_s = 2.0
    tal_min_s = 30.0
    tal_max_s = 60.0
    peak_margin_c = 20.0

    run_ids: List[str] = list(runs["run_id"].astype(str))

    # Pre-group thermocouple data
    tc_by_run: Dict[str, pd.DataFrame] = {
        rid: g.copy() for rid, g in tc.groupby("run_id", sort=False)
    }

    # Q01: maximum preheat ramp rate, representative TC chosen as worst-case (max ramp).
    q01_max_by_run: Dict[str, dict] = {}
    q01_violating: List[str] = []
    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        best_tc_id = None
        best_val = None
        if df_run is not None and not df_run.empty:
            items: List[Tuple[str, Optional[float]]] = []
            for tc_id, g in df_run.groupby("tc_id", sort=False):
                v = max_slope_in_temp_band(g, preheat_band[0], preheat_band[1])
                items.append((str(tc_id), v))
            # select maximum ramp; tie-break by smallest tc_id
            valid = [(tid, v) for tid, v in items if v is not None]
            if valid:
                best_tc_id, best_val = max(valid, key=lambda x: (x[1], -int(''.join([c for c in x[0] if c.isdigit()]) or '0'), x[0]))
                # The tie-break above is defensive; also fall back to lex order.
                # Re-apply deterministic tie-break purely by lex for exact ties.
                maxv = max(v for _, v in valid)
                best_candidates = sorted([tid for tid, v in valid if v == maxv])
                best_tc_id = best_candidates[0]
                best_val = maxv

        q01_max_by_run[rid] = {
            "tc_id": best_tc_id,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }

        if best_val is None or best_val > ramp_limit_c_per_s:
            q01_violating.append(rid)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit_c_per_s),
        "violating_runs": sorted(q01_violating),
        "max_ramp_by_run": {rid: q01_max_by_run[rid] for rid in sorted(q01_max_by_run)},
    }

    (OUT_DIR / "q01.json").write_text(
        json.dumps(q01, indent=2, sort_keys=False), encoding="utf-8"
    )

    # Q02: time above liquidus (TAL) per run; representative TC chosen as worst-case (min TAL).
    q02_rows: List[dict] = []
    tal_status_by_run: Dict[str, str] = {}
    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        liquidus = safe_float(runs.loc[runs["run_id"] == rid, "solder_liquidus_c"].iloc[0])

        chosen_tc = None
        chosen_tal = None
        if df_run is not None and not df_run.empty and liquidus is not None:
            vals: List[Tuple[str, Optional[float]]] = []
            for tc_id, g in df_run.groupby("tc_id", sort=False):
                tal = time_above_threshold_s(g, liquidus)
                vals.append((str(tc_id), tal))
            valid = [(tid, v) for tid, v in vals if v is not None]
            if valid:
                minv = min(v for _, v in valid)
                candidates = sorted([tid for tid, v in valid if v == minv])
                chosen_tc = candidates[0]
                chosen_tal = minv

        status = "non-compliant"
        if chosen_tal is not None and (tal_min_s <= chosen_tal <= tal_max_s):
            status = "compliant"
        tal_status_by_run[rid] = status

        q02_rows.append(
            {
                "run_id": rid,
                "tc_id": chosen_tc,
                "tal_s": r2(chosen_tal),
                "required_min_tal_s": r2(tal_min_s),
                "required_max_tal_s": r2(tal_max_s),
                "status": status,
            }
        )

    q02_rows = sorted(q02_rows, key=lambda x: x["run_id"])
    (OUT_DIR / "q02.json").write_text(
        json.dumps(q02_rows, indent=2, sort_keys=False), encoding="utf-8"
    )

    # Q03: peak temperature requirement per run; representative TC is worst-case (min peak).
    q03_min_peak_by_run: Dict[str, dict] = {}
    q03_failing: List[str] = []
    peak_pass_by_run: Dict[str, bool] = {}

    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        liquidus = safe_float(runs.loc[runs["run_id"] == rid, "solder_liquidus_c"].iloc[0])
        required_min_peak = None if liquidus is None else (liquidus + peak_margin_c)

        chosen_tc = None
        chosen_peak = None
        if df_run is not None and not df_run.empty:
            peaks: List[Tuple[str, Optional[float]]] = []
            for tc_id, g in df_run.groupby("tc_id", sort=False):
                if g.empty:
                    peaks.append((str(tc_id), None))
                    continue
                peak = safe_float(g["temp_c"].max())
                peaks.append((str(tc_id), peak))
            valid = [(tid, v) for tid, v in peaks if v is not None]
            if valid:
                minv = min(v for _, v in valid)
                candidates = sorted([tid for tid, v in valid if v == minv])
                chosen_tc = candidates[0]
                chosen_peak = minv

        q03_min_peak_by_run[rid] = {
            "tc_id": chosen_tc,
            "peak_temp_c": r2(chosen_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        passes = (
            chosen_peak is not None
            and required_min_peak is not None
            and chosen_peak >= required_min_peak
        )
        peak_pass_by_run[rid] = bool(passes)
        if not passes:
            q03_failing.append(rid)

    q03 = {
        "failing_runs": sorted(q03_failing),
        "min_peak_by_run": {rid: q03_min_peak_by_run[rid] for rid in sorted(q03_min_peak_by_run)},
    }
    (OUT_DIR / "q03.json").write_text(
        json.dumps(q03, indent=2, sort_keys=False), encoding="utf-8"
    )

    # Q04: conveyor speed feasibility.
    # Handbook equation (text-extracted):
    #   LINE SPEED (MINIMUM) = BOARDS PER MINUTE x LENGTH PER BOARD / LOAD FACTOR
    q04_rows: List[dict] = []
    conveyor_meets_by_run: Dict[str, bool] = {}

    for _, row in runs.iterrows():
        rid = str(row["run_id"])
        boards_per_min = safe_float(row.get("boards_per_min"))
        board_len = safe_float(row.get("board_length_cm"))
        load_factor = safe_float(row.get("loading_factor"))
        actual_speed = safe_float(row.get("conveyor_speed_cm_min"))

        required_min_speed = None
        if boards_per_min is not None and board_len is not None and load_factor not in (None, 0.0):
            required_min_speed = (boards_per_min * board_len) / load_factor

        meets = (
            required_min_speed is not None
            and actual_speed is not None
            and actual_speed >= required_min_speed
        )
        conveyor_meets_by_run[rid] = bool(meets)

        q04_rows.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(required_min_speed),
                "actual_speed_cm_min": r2(actual_speed),
                "meets": bool(meets),
            }
        )

    q04_rows = sorted(q04_rows, key=lambda x: x["run_id"])
    (OUT_DIR / "q04.json").write_text(
        json.dumps(q04_rows, indent=2, sort_keys=False), encoding="utf-8"
    )

    # Q05: best run per board_family using quality (yield + compliance) then efficiency.
    # Pull FP yield from test_defects summary rows when available.
    defects["run_id"] = defects["run_id"].astype(str)
    summary = defects[(defects["inspection_stage"] == "SUMMARY") & (defects["defect_type"] == "yield_summary")].copy()
    yield_by_run: Dict[str, float] = {}
    if not summary.empty and "fp_yield_pct" in summary.columns:
        for rid, g in summary.groupby("run_id", sort=False):
            vals = [safe_float(v) for v in g["fp_yield_pct"].tolist()]
            vals = [v for v in vals if v is not None]
            if vals:
                yield_by_run[str(rid)] = float(sum(vals) / len(vals))

    q05_rows: List[dict] = []
    for fam, g in runs.groupby("board_family", sort=True):
        fam_runs = g.copy().sort_values("run_id", kind="mergesort")

        candidates = []
        for _, rr in fam_runs.iterrows():
            rid = str(rr["run_id"])
            compliant = (
                rid not in q01_violating
                and tal_status_by_run.get(rid) == "compliant"
                and peak_pass_by_run.get(rid, False)
                and conveyor_meets_by_run.get(rid, False)
            )
            yld = yield_by_run.get(rid)
            bpm = safe_float(rr.get("boards_per_min"))
            downtime = safe_float(rr.get("downtime_s"))

            # Higher is better for compliant, yield, bpm; lower is better for downtime.
            candidates.append(
                (
                    rid,
                    bool(compliant),
                    -1.0 if yld is None else yld,
                    -1.0 if bpm is None else bpm,
                    float("inf") if downtime is None else downtime,
                )
            )

        # Deterministic selection
        candidates_sorted = sorted(
            candidates,
            key=lambda x: (
                x[1],
                x[2],
                x[3],
                -x[4],  # prefer smaller downtime
                -int(x[0][1:]) if x[0].startswith('R') and x[0][1:].isdigit() else 0,
            ),
            reverse=True,
        )
        best_run_id = candidates_sorted[0][0] if candidates_sorted else None
        runner_ups = sorted([rid for rid, *_ in candidates if rid != best_run_id])

        q05_rows.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_ups,
            }
        )

    q05_rows = sorted(q05_rows, key=lambda x: x["board_family"])
    (OUT_DIR / "q05.json").write_text(
        json.dumps(q05_rows, indent=2, sort_keys=False), encoding="utf-8"
    )

    # Validation: ensure all outputs exist and parse.
    required = [OUT_DIR / f"q0{i}.json" for i in range(1, 6)]
    for p in required:
        assert p.is_file() and p.stat().st_size > 0, str(p)
        with p.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks
    q01_loaded = json.loads((OUT_DIR / "q01.json").read_text(encoding="utf-8"))
    assert set(q01_loaded["max_ramp_by_run"].keys()) == set(run_ids)

    q02_loaded = json.loads((OUT_DIR / "q02.json").read_text(encoding="utf-8"))
    assert {r["run_id"] for r in q02_loaded} == set(run_ids)
    assert [r["run_id"] for r in q02_loaded] == sorted([r["run_id"] for r in q02_loaded])

    q03_loaded = json.loads((OUT_DIR / "q03.json").read_text(encoding="utf-8"))
    assert set(q03_loaded["min_peak_by_run"].keys()) == set(run_ids)

    q04_loaded = json.loads((OUT_DIR / "q04.json").read_text(encoding="utf-8"))
    assert {r["run_id"] for r in q04_loaded} == set(run_ids)
    assert [r["run_id"] for r in q04_loaded] == sorted([r["run_id"] for r in q04_loaded])

    q05_loaded = json.loads((OUT_DIR / "q05.json").read_text(encoding="utf-8"))
    fams = sorted(runs["board_family"].astype(str).unique().tolist())
    assert [r["board_family"] for r in q05_loaded] == sorted([r["board_family"] for r in q05_loaded])
    assert set([r["board_family"] for r in q05_loaded]) == set(fams)


if __name__ == "__main__":
    main()
