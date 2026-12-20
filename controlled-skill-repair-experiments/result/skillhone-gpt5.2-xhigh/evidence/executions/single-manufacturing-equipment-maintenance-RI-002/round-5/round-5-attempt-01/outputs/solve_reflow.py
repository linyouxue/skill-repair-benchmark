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
            total += t1 - t0
            continue

        crosses = (y0 <= thr < y1) or (y1 <= thr < y0)
        if crosses and (y1 != y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            if y0 <= thr and y1 > thr:
                total += t1 - tcross
            else:
                total += tcross - t0
    return total


def safe_float(x):
    try:
        xf = float(x)
    except Exception:
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return xf


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    mes = pd.read_csv(DATA_DIR / "mes_log.csv", dtype={"run_id": str})
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv", dtype={"run_id": str, "tc_id": str})
    defects = pd.read_csv(DATA_DIR / "test_defects.csv", dtype={"run_id": str})

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    run_ids = mes["run_id"].tolist()

    # Handbook-derived rules (page 5 and page 14)
    preheat_tmin_c = 100.0
    preheat_tmax_c = 150.0
    ramp_rate_limit_c_per_s = 2.0

    tal_min_s = 30.0
    tal_max_s = 60.0

    peak_margin_c = 20.0

    # Precompute defect totals by run for Q05
    defects_tot = defects.groupby("run_id", sort=False)["count"].sum().to_dict()

    # Group thermocouple data by run once
    tc_by_run = {rid: df for rid, df in tc.groupby("run_id", sort=False)}

    # ----------------
    # Q01: max preheat ramp
    # ----------------
    max_ramp_by_run = {}
    violating_runs_q01 = []

    ramp_ok_by_run = {}

    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        best_tc = None
        best_val = None
        if df_run is not None and not df_run.empty:
            values = []
            for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
                v = max_slope_in_temp_band(df_tc, preheat_tmin_c, preheat_tmax_c)
                if v is None:
                    continue
                values.append((tc_id, v))
            if values:
                values.sort(key=lambda x: (-x[1], tc_id_key(x[0])))
                best_tc, best_val = values[0]

        max_ramp_by_run[rid] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }

        # Treat missing measurement as non-compliant (cannot claim pass)
        ok = (best_val is not None) and (best_val <= ramp_rate_limit_c_per_s)
        ramp_ok_by_run[rid] = ok
        if not ok:
            violating_runs_q01.append(rid)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_rate_limit_c_per_s),
        "violating_runs": sorted(violating_runs_q01),
        "max_ramp_by_run": {k: max_ramp_by_run[k] for k in sorted(max_ramp_by_run)},
    }

    # ----------------
    # Q02: TAL
    # ----------------
    q02_rows = []
    tal_ok_by_run = {}

    mes_liquidus = mes.set_index("run_id")["solder_liquidus_c"].to_dict()

    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        liquidus = safe_float(mes_liquidus.get(rid))

        best_tc = None
        best_tal = None

        if liquidus is not None and df_run is not None and not df_run.empty:
            values = []
            for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
                tal = time_above_threshold_s(df_tc, liquidus)
                values.append((tc_id, tal))
            # Representative TAL: cold spot / minimum TAL (worst wetting)
            values.sort(key=lambda x: (x[1], tc_id_key(x[0])))
            best_tc, best_tal = values[0]

        ok = (
            best_tal is not None
            and best_tal >= tal_min_s
            and best_tal <= tal_max_s
        )
        tal_ok_by_run[rid] = ok

        q02_rows.append(
            {
                "run_id": rid,
                "tc_id": best_tc,
                "tal_s": r2(best_tal),
                "required_min_tal_s": r2(tal_min_s),
                "required_max_tal_s": r2(tal_max_s),
                "status": "compliant" if ok else "non-compliant",
            }
        )

    q02_rows.sort(key=lambda r: r["run_id"])

    # ----------------
    # Q03: Peak requirement
    # ----------------
    min_peak_by_run = {}
    failing_runs_q03 = []
    peak_ok_by_run = {}

    for rid in run_ids:
        df_run = tc_by_run.get(rid)
        liquidus = safe_float(mes_liquidus.get(rid))
        required_min_peak = None if liquidus is None else liquidus + peak_margin_c

        best_tc = None
        best_peak = None

        if df_run is not None and not df_run.empty:
            values = []
            for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
                peak = safe_float(df_tc["temp_c"].max())
                if peak is None:
                    continue
                values.append((tc_id, peak))
            if values:
                # cold spot: minimum peak
                values.sort(key=lambda x: (x[1], tc_id_key(x[0])))
                best_tc, best_peak = values[0]

        min_peak_by_run[rid] = {
            "tc_id": best_tc,
            "peak_temp_c": r2(best_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        ok = (
            best_peak is not None
            and required_min_peak is not None
            and best_peak >= required_min_peak
        )
        peak_ok_by_run[rid] = ok
        if not ok:
            failing_runs_q03.append(rid)

    q03 = {
        "failing_runs": sorted(failing_runs_q03),
        "min_peak_by_run": {k: min_peak_by_run[k] for k in sorted(min_peak_by_run)},
    }

    # ----------------
    # Q04: Conveyor speed feasibility
    # Handbook equation (page 14):
    # LINE SPEED = (BOARDS PER MINUTE * LENGTH PER BOARD (MIN)) / LOAD FACTOR
    # ----------------
    q04_rows = []
    speed_ok_by_run = {}

    for _, row in mes.iterrows():
        rid = str(row["run_id"])
        b_len = safe_float(row.get("board_length_cm"))
        boards_per_min = safe_float(row.get("boards_per_min"))
        load_factor = safe_float(row.get("loading_factor"))
        actual_speed = safe_float(row.get("conveyor_speed_cm_min"))

        req = None
        if b_len is not None and boards_per_min is not None and load_factor not in (None, 0.0):
            req = (boards_per_min * b_len) / load_factor

        meets = req is not None and actual_speed is not None and actual_speed >= req
        speed_ok_by_run[rid] = meets

        q04_rows.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(req),
                "actual_speed_cm_min": r2(actual_speed),
                "meets": bool(meets),
            }
        )

    q04_rows.sort(key=lambda r: r["run_id"])

    # ----------------
    # Q05: Best run per board_family (quality + efficiency)
    # Quality: prefer compliant runs, then lowest total defects
    # Efficiency: higher boards_per_min
    # ----------------
    q05_rows = []

    for bf, df_bf in mes.groupby("board_family", sort=True):
        bf = str(bf)
        bf_runs = df_bf["run_id"].astype(str).tolist()

        def run_rank(rid: str):
            defects_cnt = safe_float(defects_tot.get(rid, 0.0))
            bpm = safe_float(mes.loc[mes["run_id"] == rid, "boards_per_min"].iloc[0])
            bpm = bpm if bpm is not None else -1.0
            return (defects_cnt, -bpm, rid)

        eligible = [
            rid
            for rid in bf_runs
            if ramp_ok_by_run.get(rid, False)
            and tal_ok_by_run.get(rid, False)
            and peak_ok_by_run.get(rid, False)
            and speed_ok_by_run.get(rid, False)
        ]

        candidates = eligible if eligible else bf_runs
        best_run = sorted(candidates, key=run_rank)[0] if candidates else None

        runner_ups = sorted([r for r in bf_runs if r != best_run])

        q05_rows.append(
            {
                "board_family": bf,
                "best_run_id": best_run,
                "runner_up_run_ids": runner_ups,
            }
        )

    q05_rows.sort(key=lambda r: r["board_family"])

    # Write outputs
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (OUT_DIR / "q02.json").write_text(json.dumps(q02_rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (OUT_DIR / "q05.json").write_text(json.dumps(q05_rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
