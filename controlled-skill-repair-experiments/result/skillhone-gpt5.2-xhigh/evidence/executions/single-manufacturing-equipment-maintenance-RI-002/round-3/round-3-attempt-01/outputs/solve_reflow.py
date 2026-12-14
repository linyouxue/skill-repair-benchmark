import json
import math
import re
from pathlib import Path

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


def tc_id_key(tc_id: str):
    parts = re.split(r"(\d+)", str(tc_id))
    key = []
    for p in parts:
        if p.isdigit():
            key.append((1, int(p)))
        else:
            key.append((0, p))
    return tuple(key)


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float):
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


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float):
    if df_tc.empty or thr is None:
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


def select_window_driver(values_by_tc, vmin: float, vmax: float):
    items = [(tc, v) for tc, v in values_by_tc.items() if v is not None]
    if not items:
        return (None, None)

    def outside_dist(v):
        if v < vmin:
            return vmin - v
        if v > vmax:
            return v - vmax
        return 0.0

    viol = [(tc, v, outside_dist(v)) for tc, v in items if outside_dist(v) > 0]
    if viol:
        viol.sort(key=lambda x: (-x[2], tc_id_key(x[0])))
        tc, v, _ = viol[0]
        return (tc, v)

    near = [(tc, v, min(v - vmin, vmax - v)) for tc, v in items]
    near.sort(key=lambda x: (x[2], tc_id_key(x[0])))
    tc, v, _ = near[0]
    return (tc, v)


def safe_float(x):
    try:
        return float(x)
    except Exception:
        return None


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    mes = pd.read_csv(DATA_DIR / "mes_log.csv", dtype={"run_id": str})
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv", dtype={"run_id": str, "tc_id": str})
    defects = pd.read_csv(DATA_DIR / "test_defects.csv", dtype={"run_id": str})

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    # Handbook-derived config (see handbook lines around:
    # - preheat: 100-150C and <2C/s rate of rise
    # - wetting time (TAL): 30-60s above liquidus/melting point
    # - peak: exceed liquidus by ~20C
    cfg = {
        "preheat_temp_band": {"tmin": 100.0, "tmax": 150.0},
        "ramp_limit_c_per_s": 2.0,
        "tal_min_s": 30.0,
        "tal_max_s": 60.0,
        "peak_margin_c": 20.0,
    }

    # Defect summary (quality metric)
    summ = defects[defects["inspection_stage"].astype(str).str.upper() == "SUMMARY"][
        ["run_id", "fp_yield_pct"]
    ].copy()
    summ["fp_yield_pct"] = pd.to_numeric(summ["fp_yield_pct"], errors="coerce")
    yield_by_run = {str(r): safe_float(v) for r, v in zip(summ["run_id"], summ["fp_yield_pct"])}

    # Precompute per-run thermocouple groups
    tc_by_run = {rid: g for rid, g in tc.groupby("run_id", sort=False)}

    run_ids = list(mes["run_id"].astype(str))

    # -----------------
    # Q1: max preheat ramp
    # -----------------
    tmin = cfg["preheat_temp_band"]["tmin"]
    tmax = cfg["preheat_temp_band"]["tmax"]
    ramp_limit = cfg["ramp_limit_c_per_s"]

    max_ramp_by_run = {}
    violating_runs = []
    raw_max_ramp_selected = {}

    for rid in run_ids:
        g_run = tc_by_run.get(rid)
        per_tc = {}
        if g_run is not None and not g_run.empty:
            for tc_id, g_tc in g_run.groupby("tc_id", sort=False):
                per_tc[tc_id] = max_slope_in_temp_band(g_tc, tmin=tmin, tmax=tmax)

        # select worst-case (maximum) ramp rate TC for compliance
        best_tc = None
        best_val = None
        for tc_id, val in per_tc.items():
            if val is None:
                continue
            if best_val is None or val > best_val or (val == best_val and tc_id_key(tc_id) < tc_id_key(best_tc)):
                best_tc, best_val = tc_id, val

        max_ramp_by_run[rid] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }
        raw_max_ramp_selected[rid] = best_val

        if best_val is not None and best_val >= ramp_limit:
            violating_runs.append(rid)

    violating_runs = sorted(violating_runs)
    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit),
        "violating_runs": violating_runs,
        "max_ramp_by_run": {k: max_ramp_by_run[k] for k in sorted(max_ramp_by_run)},
    }

    # -----------------
    # Q2: TAL per run (select TC that drives window compliance)
    # -----------------
    tal_min = cfg["tal_min_s"]
    tal_max = cfg["tal_max_s"]

    liquidus_by_run = {
        str(r): safe_float(v)
        for r, v in zip(mes["run_id"].astype(str), mes.get("solder_liquidus_c"))
    }

    q02_rows = []
    tal_status_by_run = {}
    tal_selected_by_run = {}

    for rid in run_ids:
        thr = liquidus_by_run.get(rid)
        g_run = tc_by_run.get(rid)
        per_tc = {}
        if g_run is not None and not g_run.empty and thr is not None:
            for tc_id, g_tc in g_run.groupby("tc_id", sort=False):
                per_tc[tc_id] = time_above_threshold_s(g_tc, thr=thr)

        sel_tc, sel_val = select_window_driver(per_tc, vmin=tal_min, vmax=tal_max)

        status = "non-compliant"
        if sel_val is not None and (tal_min <= sel_val <= tal_max):
            # If all TCs compliant, select_window_driver picks closest-to-edge TC.
            # If any TC violated, it would have picked a violator and sel_val would be out of window.
            all_vals = [v for v in per_tc.values() if v is not None]
            if all_vals and all(tal_min <= v <= tal_max for v in all_vals):
                status = "compliant"

        tal_status_by_run[rid] = status
        tal_selected_by_run[rid] = (sel_tc, sel_val)

        q02_rows.append(
            {
                "run_id": rid,
                "tc_id": sel_tc,
                "tal_s": r2(sel_val),
                "required_min_tal_s": r2(tal_min),
                "required_max_tal_s": r2(tal_max),
                "status": status,
            }
        )

    q02_rows.sort(key=lambda x: x["run_id"])

    # -----------------
    # Q3: peak requirement
    # -----------------
    peak_margin = cfg["peak_margin_c"]

    min_peak_by_run = {}
    failing_runs = []
    peak_pass_by_run = {}

    for rid in run_ids:
        thr = liquidus_by_run.get(rid)
        required = None if thr is None else (thr + peak_margin)
        g_run = tc_by_run.get(rid)

        per_tc_peak = {}
        if g_run is not None and not g_run.empty:
            for tc_id, g_tc in g_run.groupby("tc_id", sort=False):
                if g_tc.empty:
                    per_tc_peak[tc_id] = None
                else:
                    per_tc_peak[tc_id] = safe_float(g_tc["temp_c"].max())

        # select coldest (minimum) peak across thermocouples
        sel_tc = None
        sel_peak = None
        for tc_id, peak in per_tc_peak.items():
            if peak is None:
                continue
            if sel_peak is None or peak < sel_peak or (peak == sel_peak and tc_id_key(tc_id) < tc_id_key(sel_tc)):
                sel_tc, sel_peak = tc_id, peak

        min_peak_by_run[rid] = {
            "tc_id": sel_tc,
            "peak_temp_c": r2(sel_peak),
            "required_min_peak_c": r2(required),
        }

        ok = sel_peak is not None and required is not None and sel_peak >= required
        peak_pass_by_run[rid] = ok
        if not ok:
            failing_runs.append(rid)

    failing_runs = sorted(failing_runs)
    q03 = {
        "failing_runs": failing_runs,
        "min_peak_by_run": {k: min_peak_by_run[k] for k in sorted(min_peak_by_run)},
    }

    # -----------------
    # Q4: conveyor speed feasibility
    # Handbook: LINE SPEED = (BOARDS PER MINUTE x LENGTH PER BOARD) / LOAD FACTOR
    # -----------------
    q04_rows = []
    conveyor_meets_by_run = {}

    for _, row in mes.iterrows():
        rid = str(row["run_id"])
        bpm = safe_float(row.get("boards_per_min"))
        length_cm = safe_float(row.get("board_length_cm"))
        load_factor = safe_float(row.get("loading_factor"))
        actual = safe_float(row.get("conveyor_speed_cm_min"))

        required_min_speed = None
        if bpm is not None and length_cm is not None and load_factor is not None and load_factor != 0:
            required_min_speed = (bpm * length_cm) / load_factor

        meets = (
            required_min_speed is not None
            and actual is not None
            and actual >= required_min_speed
        )
        conveyor_meets_by_run[rid] = meets

        q04_rows.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(required_min_speed),
                "actual_speed_cm_min": r2(actual),
                "meets": bool(meets),
            }
        )

    q04_rows.sort(key=lambda x: x["run_id"])

    # -----------------
    # Q5: best run per board_family based on quality and efficiency
    # -----------------
    q05_rows = []

    # Precompute overall compliance pass
    ramp_pass_by_run = {
        rid: (raw_max_ramp_selected.get(rid) is not None and raw_max_ramp_selected[rid] < ramp_limit)
        for rid in run_ids
    }

    tal_pass_by_run = {rid: (tal_status_by_run.get(rid) == "compliant") for rid in run_ids}

    compliance_pass_by_run = {
        rid: bool(ramp_pass_by_run.get(rid))
        and bool(tal_pass_by_run.get(rid))
        and bool(peak_pass_by_run.get(rid))
        and bool(conveyor_meets_by_run.get(rid))
        for rid in run_ids
    }

    mes_for_rank = mes.copy()
    mes_for_rank["fp_yield_pct"] = mes_for_rank["run_id"].map(lambda r: yield_by_run.get(str(r)))

    for fam, g in mes_for_rank.groupby("board_family", sort=True):
        candidates = []
        for _, row in g.iterrows():
            rid = str(row["run_id"])
            comp = compliance_pass_by_run.get(rid, False)
            y = yield_by_run.get(rid)
            bpm = safe_float(row.get("boards_per_min"))
            candidates.append(
                (
                    1 if comp else 0,
                    -1.0 if y is None else y,
                    -1.0 if bpm is None else bpm,
                    rid,
                )
            )

        candidates.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
        best_run_id = candidates[0][3] if candidates else None

        all_run_ids = sorted([str(r) for r in g["run_id"].astype(str)])
        runner_up = [rid for rid in all_run_ids if rid != best_run_id]

        q05_rows.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_up,
            }
        )

    q05_rows.sort(key=lambda x: x["board_family"])

    # Write outputs
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q02.json").write_text(json.dumps(q02_rows, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2, sort_keys=False), encoding="utf-8")
    (OUT_DIR / "q05.json").write_text(json.dumps(q05_rows, indent=2, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
