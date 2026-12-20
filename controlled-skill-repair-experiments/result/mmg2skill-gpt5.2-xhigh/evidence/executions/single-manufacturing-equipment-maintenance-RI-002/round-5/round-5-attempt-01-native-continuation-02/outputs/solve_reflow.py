#!/usr/bin/env python3

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

DATA_DIR = Path("/app/data")
OUT_DIR = Path("/app/output")


def r2(x: Any) -> Optional[float]:
    if x is None:
        return None
    try:
        v = float(x)
    except Exception:
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return float(round(v, 2))


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float) -> Optional[float]:
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    best: Optional[float] = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        y0, y1 = y[i - 1], y[i]
        if (max(y0, y1) >= tmin) and (min(y0, y1) <= tmax):
            s = (y1 - y0) / dt
            best = s if best is None else max(best, s)
    return best


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float) -> Optional[float]:
    if thr is None or (isinstance(thr, float) and (math.isnan(thr) or math.isinf(thr))):
        return None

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


def _best_max(items: List[Tuple[str, float]]) -> Tuple[Optional[str], Optional[float]]:
    valid = [(tc_id, v) for tc_id, v in items if v is not None]
    if not valid:
        return None, None
    tc_id, v = sorted(valid, key=lambda x: (-x[1], x[0]))[0]
    return tc_id, v


def _best_min(items: List[Tuple[str, float]]) -> Tuple[Optional[str], Optional[float]]:
    valid = [(tc_id, v) for tc_id, v in items if v is not None]
    if not valid:
        return None, None
    tc_id, v = sorted(valid, key=lambda x: (x[1], x[0]))[0]
    return tc_id, v


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    runs = pd.read_csv(DATA_DIR / "mes_log.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")

    runs["run_id"] = runs["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    # Handbook-derived rules (see /app/output/handbook.txt, Section I - Technology, Typical Profile)
    preheat_band_c = (100.0, 150.0)
    ramp_rate_limit_c_per_s = 2.0
    tal_min_s = 30.0
    tal_max_s = 60.0
    peak_margin_c = 20.0

    liquidus_by_run: Dict[str, Optional[float]] = {}
    for r in runs.itertuples(index=False):
        v = getattr(r, "solder_liquidus_c", None)
        liquidus_by_run[str(getattr(r, "run_id"))] = None if pd.isna(v) else float(v)

    # Summary-quality metrics from defects table
    summary = defects[defects["inspection_stage"] == "SUMMARY"].copy()
    fp_yield_by_run: Dict[str, Optional[float]] = {}
    units_scrap_by_run: Dict[str, Optional[float]] = {}
    units_rework_by_run: Dict[str, Optional[float]] = {}
    for r in summary.itertuples(index=False):
        run_id = str(getattr(r, "run_id"))
        y = getattr(r, "fp_yield_pct", None)
        fp_yield_by_run[run_id] = None if pd.isna(y) else float(y)
        us = getattr(r, "units_scrap", None)
        units_scrap_by_run[run_id] = None if pd.isna(us) else float(us)
        ur = getattr(r, "units_rework", None)
        units_rework_by_run[run_id] = None if pd.isna(ur) else float(ur)

    # Compute per-(run,tc) metrics
    ramp_by_run_tc: Dict[Tuple[str, str], Optional[float]] = {}
    peak_by_run_tc: Dict[Tuple[str, str], Optional[float]] = {}
    tal_by_run_tc: Dict[Tuple[str, str], Optional[float]] = {}

    for (run_id, tc_id), g in tc.groupby(["run_id", "tc_id"], sort=False):
        run_id = str(run_id)
        tc_id = str(tc_id)

        ramp_by_run_tc[(run_id, tc_id)] = max_slope_in_temp_band(g, preheat_band_c[0], preheat_band_c[1])

        peak = g["temp_c"].max()
        peak_by_run_tc[(run_id, tc_id)] = None if pd.isna(peak) else float(peak)

        thr = liquidus_by_run.get(run_id)
        tal_by_run_tc[(run_id, tc_id)] = None if thr is None else time_above_threshold_s(g, float(thr))

    run_ids = sorted(runs["run_id"].astype(str).unique())
    tc_ids = sorted(tc["tc_id"].astype(str).unique())

    # Q01: Max preheat ramp per run (max-only metric => choose TC with max ramp)
    max_ramp_by_run: Dict[str, Dict[str, Any]] = {}
    violating_runs: List[str] = []
    for run_id in run_ids:
        items = [(tc_id, ramp_by_run_tc.get((run_id, tc_id))) for tc_id in tc_ids]
        best_tc, best_ramp = _best_max([(tc_id, v) for tc_id, v in items if v is not None])
        # If all ramps are None (missing/insufficient data), keep nulls.
        max_ramp_by_run[run_id] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_ramp),
        }
        if best_ramp is not None and best_ramp > ramp_rate_limit_c_per_s:
            violating_runs.append(run_id)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_rate_limit_c_per_s),
        "violating_runs": sorted(violating_runs),
        "max_ramp_by_run": {k: max_ramp_by_run[k] for k in run_ids},
    }

    # Q03: Peak requirement (min-only => cold spot is min peak TC)
    min_peak_by_run: Dict[str, Dict[str, Any]] = {}
    failing_runs_q03: List[str] = []

    for run_id in run_ids:
        peak_items = [(tc_id, peak_by_run_tc.get((run_id, tc_id))) for tc_id in tc_ids]
        min_peak_tc, min_peak = _best_min([(tc_id, v) for tc_id, v in peak_items if v is not None])

        liquidus = liquidus_by_run.get(run_id)
        required_min_peak = None if liquidus is None else float(liquidus + peak_margin_c)

        min_peak_by_run[run_id] = {
            "tc_id": min_peak_tc,
            "peak_temp_c": r2(min_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        if min_peak is None or required_min_peak is None or min_peak < required_min_peak:
            failing_runs_q03.append(run_id)

    q03 = {
        "failing_runs": sorted(failing_runs_q03),
        "min_peak_by_run": {k: min_peak_by_run[k] for k in run_ids},
    }

    # Q02: TAL based on handbook wetting-time window (use cold-spot TC = min-peak TC)
    q02_rows: List[Dict[str, Any]] = []
    for run_id in run_ids:
        min_peak_tc = min_peak_by_run[run_id]["tc_id"]
        tal = None
        if min_peak_tc is not None:
            tal = tal_by_run_tc.get((run_id, str(min_peak_tc)))

        status = "compliant" if (tal is not None and tal_min_s <= tal <= tal_max_s) else "non-compliant"
        q02_rows.append(
            {
                "run_id": run_id,
                "tc_id": min_peak_tc,
                "tal_s": r2(tal),
                "required_min_tal_s": r2(tal_min_s),
                "required_max_tal_s": r2(tal_max_s),
                "status": status,
            }
        )

    q02_rows = sorted(q02_rows, key=lambda x: x["run_id"])

    # Q04: Conveyor speed feasibility (handbook sizing equation)
    q04_rows: List[Dict[str, Any]] = []
    for r in runs.itertuples(index=False):
        run_id = str(getattr(r, "run_id"))
        actual_speed = getattr(r, "conveyor_speed_cm_min", None)
        actual_speed = None if pd.isna(actual_speed) else float(actual_speed)

        boards_per_min = getattr(r, "boards_per_min", None)
        board_len_cm = getattr(r, "board_length_cm", None)
        load_factor = getattr(r, "loading_factor", None)

        if pd.isna(boards_per_min) or pd.isna(board_len_cm) or pd.isna(load_factor) or float(load_factor) <= 0:
            required_min_speed = None
        else:
            required_min_speed = (float(boards_per_min) * float(board_len_cm)) / float(load_factor)

        meets = bool(
            required_min_speed is not None
            and actual_speed is not None
            and actual_speed >= required_min_speed
        )

        q04_rows.append(
            {
                "run_id": run_id,
                "required_min_speed_cm_min": r2(required_min_speed),
                "actual_speed_cm_min": r2(actual_speed),
                "meets": meets,
            }
        )

    q04_rows = sorted(q04_rows, key=lambda x: x["run_id"])

    # Q05: Best run per board_family using quality (fp_yield_pct) and efficiency (boards_per_min)
    # Prefer runs that meet all compliance checks from Q01-Q04.
    ramp_by_run = {rid: max_ramp_by_run[rid]["max_preheat_ramp_c_per_s"] for rid in run_ids}
    tal_status_by_run = {row["run_id"]: row["status"] for row in q02_rows}
    peak_by_run = {rid: min_peak_by_run[rid]["peak_temp_c"] for rid in run_ids}
    req_peak_by_run = {rid: min_peak_by_run[rid]["required_min_peak_c"] for rid in run_ids}
    speed_meets_by_run = {row["run_id"]: row["meets"] for row in q04_rows}

    boards_per_min_by_run: Dict[str, Optional[float]] = {}
    downtime_by_run: Dict[str, Optional[float]] = {}
    actual_speed_by_run: Dict[str, Optional[float]] = {}
    for r in runs.itertuples(index=False):
        run_id = str(getattr(r, "run_id"))
        bpm = getattr(r, "boards_per_min", None)
        boards_per_min_by_run[run_id] = None if pd.isna(bpm) else float(bpm)
        dt = getattr(r, "downtime_s", None)
        downtime_by_run[run_id] = None if pd.isna(dt) else float(dt)
        spd = getattr(r, "conveyor_speed_cm_min", None)
        actual_speed_by_run[run_id] = None if pd.isna(spd) else float(spd)

    def _is_compliant(run_id: str) -> bool:
        ramp = ramp_by_run.get(run_id)
        if ramp is None or ramp > ramp_rate_limit_c_per_s:
            return False
        if tal_status_by_run.get(run_id) != "compliant":
            return False
        peak = peak_by_run.get(run_id)
        req = req_peak_by_run.get(run_id)
        if peak is None or req is None or peak < req:
            return False
        if not speed_meets_by_run.get(run_id, False):
            return False
        return True

    def _neg_inf(x: Optional[float]) -> float:
        return -1e18 if x is None else float(x)

    def _pos_inf(x: Optional[float]) -> float:
        return 1e18 if x is None else float(x)

    best_rows: List[Dict[str, Any]] = []
    for family in sorted(runs["board_family"].astype(str).unique()):
        fam_runs = sorted(runs.loc[runs["board_family"].astype(str) == family, "run_id"].astype(str).unique())

        def sort_key(rid: str):
            compliant = _is_compliant(rid)
            return (
                0 if compliant else 1,
                -_neg_inf(fp_yield_by_run.get(rid)),
                -_neg_inf(boards_per_min_by_run.get(rid)),
                -_neg_inf(actual_speed_by_run.get(rid)),
                _pos_inf(downtime_by_run.get(rid)),
                rid,
            )

        best_run_id = sorted(fam_runs, key=sort_key)[0] if fam_runs else None
        runner_ups = [rid for rid in fam_runs if rid != best_run_id]
        best_rows.append(
            {
                "board_family": family,
                "best_run_id": best_run_id,
                "runner_up_run_ids": sorted(runner_ups),
            }
        )

    # Write outputs
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q02.json").write_text(json.dumps(q02_rows, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q05.json").write_text(json.dumps(best_rows, indent=2, sort_keys=False), encoding="utf-8")

    # Coverage checks
    assert set(q01["max_ramp_by_run"].keys()) == set(run_ids)
    assert len(q02_rows) == len(run_ids)
    assert set(r["run_id"] for r in q02_rows) == set(run_ids)
    assert set(q03["min_peak_by_run"].keys()) == set(run_ids)
    assert len(q04_rows) == len(run_ids)


if __name__ == "__main__":
    main()
