import json
import math
import os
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
            if best is None or s > best:
                best = float(s)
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

    return float(total)


def select_max(items):
    best_tc, best_val = None, None
    for tc_id, val in items:
        if val is None:
            continue
        if best_val is None or (val > best_val) or (val == best_val and tc_id < best_tc):
            best_tc, best_val = tc_id, val
    return best_tc, best_val


def select_min(items):
    best_tc, best_val = None, None
    for tc_id, val in items:
        if val is None:
            continue
        if best_val is None or (val < best_val) or (val == best_val and tc_id < best_tc):
            best_tc, best_val = tc_id, val
    return best_tc, best_val


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    mes = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    # Handbook-derived configuration (from /app/data/handbook.pdf extracted text):
    # - Preheat: 100°C to 150°C; ramp rate < 2°C/second (handbook page 5, lines 149-156 in /app/handbook.txt)
    # - Wetting time (TAL): 30-60 seconds above melting point/liquidus (handbook page 5, lines 169-172)
    # - Peak: exceed melting point/liquidus by ~20°C (handbook page 5, lines 166-168)
    cfg = {
        "preheat_region": {"type": "temp_band", "tmin": 100.0, "tmax": 150.0},
        "ramp_limit_c_per_s": 2.0,
        "tal_min_s": 30.0,
        "tal_max_s": 60.0,
        "peak_margin_c": 20.0,
    }

    tc_by_run = {rid: g for rid, g in tc.groupby("run_id", sort=False)}

    # -----------------
    # Q01: Max ramp during preheat per run (select worst-case TC = maximum ramp)
    # -----------------
    max_ramp_by_run = {}
    violating_runs = []

    for rid in mes["run_id"].tolist():
        df_run = tc_by_run.get(rid)
        if df_run is None or df_run.empty:
            max_ramp_by_run[rid] = {"tc_id": None, "max_preheat_ramp_c_per_s": None}
            violating_runs.append(rid)
            continue

        items = []
        for tc_id, g in df_run.groupby("tc_id", sort=True):
            val = max_slope_in_temp_band(g, cfg["preheat_region"]["tmin"], cfg["preheat_region"]["tmax"])
            items.append((str(tc_id), val))

        best_tc, best_val = select_max(items)
        max_ramp_by_run[rid] = {"tc_id": best_tc, "max_preheat_ramp_c_per_s": r2(best_val)}

        if best_val is None or best_val > cfg["ramp_limit_c_per_s"]:
            violating_runs.append(rid)

    q01 = {
        "ramp_rate_limit_c_per_s": cfg["ramp_limit_c_per_s"],
        "violating_runs": sorted(violating_runs),
        "max_ramp_by_run": max_ramp_by_run,
    }

    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=False), encoding="utf-8")

    # -----------------
    # Q02: TAL per run (select worst-case TC = minimum TAL)
    # -----------------
    tal_rows = []
    mes_by_run = {r["run_id"]: r for r in mes.to_dict(orient="records")}

    for rid in mes["run_id"].tolist():
        df_run = tc_by_run.get(rid)
        liquidus = mes_by_run.get(rid, {}).get("solder_liquidus_c")
        thr = None
        try:
            thr = float(liquidus)
        except Exception:
            thr = None

        best_tc, best_tal = None, None
        if df_run is not None and not df_run.empty and thr is not None:
            items = []
            for tc_id, g in df_run.groupby("tc_id", sort=True):
                tal = time_above_threshold_s(g, thr)
                items.append((str(tc_id), tal))
            best_tc, best_tal = select_min(items)

        tal_s = r2(best_tal)
        status = "non-compliant"
        if tal_s is not None and cfg["tal_min_s"] <= float(tal_s) <= cfg["tal_max_s"]:
            status = "compliant"

        tal_rows.append(
            {
                "run_id": rid,
                "tc_id": best_tc,
                "tal_s": tal_s,
                "required_min_tal_s": cfg["tal_min_s"],
                "required_max_tal_s": cfg["tal_max_s"],
                "status": status,
            }
        )

    tal_rows = sorted(tal_rows, key=lambda r: r["run_id"])
    (OUT_DIR / "q02.json").write_text(json.dumps(tal_rows, indent=2, sort_keys=False), encoding="utf-8")

    # -----------------
    # Q03: Peak temperature per run (select worst-case TC = minimum peak)
    # -----------------
    min_peak_by_run = {}
    failing_runs = []

    for rid in mes["run_id"].tolist():
        df_run = tc_by_run.get(rid)
        liquidus = mes_by_run.get(rid, {}).get("solder_liquidus_c")

        required_min_peak = None
        try:
            required_min_peak = float(liquidus) + cfg["peak_margin_c"]
        except Exception:
            required_min_peak = None

        best_tc, best_peak = None, None
        if df_run is not None and not df_run.empty:
            items = []
            for tc_id, g in df_run.groupby("tc_id", sort=True):
                peak = g["temp_c"].max()
                try:
                    peak = float(peak)
                except Exception:
                    peak = None
                items.append((str(tc_id), peak))
            best_tc, best_peak = select_min(items)

        min_peak_by_run[rid] = {
            "tc_id": best_tc,
            "peak_temp_c": r2(best_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        if best_peak is None or required_min_peak is None or best_peak < required_min_peak:
            failing_runs.append(rid)

    q03 = {
        "failing_runs": sorted(failing_runs),
        "min_peak_by_run": min_peak_by_run,
    }
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2, sort_keys=False), encoding="utf-8")

    # -----------------
    # Q04: Conveyor speed feasibility
    # Handbook formula (page 14, /app/handbook.txt lines 749-753):
    #   LINE SPEED (MINIMUM) = (BOARDS PER MINUTE × LENGTH PER BOARD) / LOADING FACTOR
    # Check that actual conveyor speed is >= required minimum line speed.
    # -----------------
    q04_rows = []
    for r in mes.to_dict(orient="records"):
        rid = str(r.get("run_id"))

        boards_per_min = r.get("boards_per_min")
        board_length_cm = r.get("board_length_cm")
        loading_factor = r.get("loading_factor")
        actual_speed = r.get("conveyor_speed_cm_min")

        req = None
        try:
            b = float(boards_per_min)
            L = float(board_length_cm)
            lf = float(loading_factor)
            if lf > 0:
                req = (b * L) / lf
        except Exception:
            req = None

        meets = False
        try:
            if req is not None and actual_speed is not None and float(actual_speed) >= float(req):
                meets = True
        except Exception:
            meets = False

        q04_rows.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(req),
                "actual_speed_cm_min": r2(actual_speed),
                "meets": bool(meets),
            }
        )

    q04_rows = sorted(q04_rows, key=lambda r: r["run_id"])
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2, sort_keys=False), encoding="utf-8")

    # -----------------
    # Q05: Best run per board_family (quality + efficiency)
    # Quality: higher first-pass yield (from test_defects SUMMARY rows)
    # Efficiency: higher boards_per_min (from MES)
    # We prefer fully compliant runs (Q01/Q02/Q03/Q04) first.
    # -----------------
    summ = defects[(defects["inspection_stage"] == "SUMMARY") & (defects["defect_type"] == "yield_summary")].copy()
    summ = summ[["run_id", "fp_yield_pct", "units_tested", "units_pass", "units_rework", "units_scrap"]]
    summ_by_run = {r["run_id"]: r for r in summ.to_dict(orient="records")}

    # Precompute compliance flags per run
    tal_by_run = {r["run_id"]: r for r in tal_rows}
    ramp_by_run = q01["max_ramp_by_run"]
    peak_by_run = q03["min_peak_by_run"]
    conv_by_run = {r["run_id"]: r for r in q04_rows}

    def is_ramp_ok(run_id: str) -> bool:
        v = ramp_by_run.get(run_id, {}).get("max_preheat_ramp_c_per_s")
        if v is None:
            return False
        return float(v) <= cfg["ramp_limit_c_per_s"]

    def is_tal_ok(run_id: str) -> bool:
        return tal_by_run.get(run_id, {}).get("status") == "compliant"

    def is_peak_ok(run_id: str) -> bool:
        rec = peak_by_run.get(run_id, {})
        peak = rec.get("peak_temp_c")
        req = rec.get("required_min_peak_c")
        if peak is None or req is None:
            return False
        return float(peak) >= float(req)

    def is_conv_ok(run_id: str) -> bool:
        return bool(conv_by_run.get(run_id, {}).get("meets"))

    def quality_yield(run_id: str):
        y = summ_by_run.get(run_id, {}).get("fp_yield_pct")
        try:
            return float(y)
        except Exception:
            return None

    def efficiency_bpm(run_id: str):
        bpm = mes_by_run.get(run_id, {}).get("boards_per_min")
        try:
            return float(bpm)
        except Exception:
            return None

    def downtime_s(run_id: str):
        d = mes_by_run.get(run_id, {}).get("downtime_s")
        try:
            return float(d)
        except Exception:
            return None

    best_rows = []

    for fam, g in mes.groupby("board_family", sort=True):
        run_ids = sorted(g["run_id"].astype(str).tolist())

        def rank_key(rid: str):
            ok = is_ramp_ok(rid) and is_tal_ok(rid) and is_peak_ok(rid) and is_conv_ok(rid)
            y = quality_yield(rid)
            bpm = efficiency_bpm(rid)
            d = downtime_s(rid)
            # Higher is better for ok/y/bpm; lower is better for downtime.
            return (
                0 if ok else 1,
                -(y if y is not None else -1e9),
                -(bpm if bpm is not None else -1e9),
                (d if d is not None else 1e9),
                rid,
            )

        best_run = sorted(run_ids, key=rank_key)[0] if run_ids else None
        runner_ups = [rid for rid in run_ids if rid != best_run]

        best_rows.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run,
                "runner_up_run_ids": sorted(runner_ups),
            }
        )

    best_rows = sorted(best_rows, key=lambda r: r["board_family"])
    (OUT_DIR / "q05.json").write_text(json.dumps(best_rows, indent=2, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
