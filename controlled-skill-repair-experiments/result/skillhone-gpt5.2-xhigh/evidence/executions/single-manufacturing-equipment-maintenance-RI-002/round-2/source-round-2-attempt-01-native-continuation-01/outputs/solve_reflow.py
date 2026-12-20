import json
import math
import os
import re
from collections import OrderedDict
from pathlib import Path

import pandas as pd

DATA_DIR = "/app/data"
OUT_DIR = "/app/output"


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


def select_window_driver(values_by_tc: dict, vmin: float, vmax: float):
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


def load_inputs():
    mes = pd.read_csv(os.path.join(DATA_DIR, "mes_log.csv"))
    tc = pd.read_csv(os.path.join(DATA_DIR, "thermocouples.csv"))
    defects = pd.read_csv(os.path.join(DATA_DIR, "test_defects.csv"))

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    return mes, tc, defects


def handbook_cfg():
    # Extracted from handbook.pdf (Section I - Technology, page 3):
    # - Preheat section: 100°C to 150°C
    # - Preheat ramp-rate limit: < 2°C/second
    # - "Wetting time" (time above melting point / liquidus): 30 to 60 seconds
    # - Peak guidance: exceed melting point by ~20°C
    # Extracted from handbook.pdf (Section II - Equipment Selection, page 12):
    # - Minimum line speed: boards per minute × length per board ÷ load factor
    return {
        "preheat_temp_band_c": {"tmin": 100.0, "tmax": 150.0},
        "ramp_rate_limit_c_per_s": 2.0,
        "tal_window_s": {"min": 30.0, "max": 60.0},
        "peak_margin_c": 20.0,
        "conveyor_rule": {
            "type": "min_line_speed",
            "required_min_speed_cm_min_formula": "boards_per_min * board_length_cm / loading_factor",
        },
    }


def compute_q01(mes: pd.DataFrame, tc: pd.DataFrame, cfg: dict):
    tmin = cfg["preheat_temp_band_c"]["tmin"]
    tmax = cfg["preheat_temp_band_c"]["tmax"]
    limit = cfg["ramp_rate_limit_c_per_s"]

    max_ramp_by_run = OrderedDict()
    violating_runs = []

    for run_id in mes["run_id"].tolist():
        df_run = tc[tc["run_id"] == run_id]
        values = {}
        for tc_id, g in df_run.groupby("tc_id", sort=False):
            values[str(tc_id)] = max_slope_in_temp_band(g, tmin=tmin, tmax=tmax)

        chosen_tc, chosen_val = None, None
        items = [(tc_id, v) for tc_id, v in values.items() if v is not None]
        if items:
            items.sort(key=lambda x: (-x[1], tc_id_key(x[0])))
            chosen_tc, chosen_val = items[0]

        if chosen_val is None or chosen_val > limit:
            violating_runs.append(run_id)

        max_ramp_by_run[run_id] = {
            "tc_id": chosen_tc,
            "max_preheat_ramp_c_per_s": r2(chosen_val),
        }

    violating_runs = sorted(violating_runs)

    return {
        "ramp_rate_limit_c_per_s": r2(limit),
        "violating_runs": violating_runs,
        "max_ramp_by_run": max_ramp_by_run,
    }


def compute_q02(mes: pd.DataFrame, tc: pd.DataFrame, cfg: dict):
    vmin = cfg["tal_window_s"]["min"]
    vmax = cfg["tal_window_s"]["max"]

    liquidus_by_run = {
        r["run_id"]: (None if pd.isna(r["solder_liquidus_c"]) else float(r["solder_liquidus_c"]))
        for r in mes[["run_id", "solder_liquidus_c"]].to_dict("records")
    }

    out = []
    for run_id in mes["run_id"].tolist():
        thr = liquidus_by_run.get(run_id)
        df_run = tc[tc["run_id"] == run_id]

        values = {}
        if thr is not None:
            for tc_id, g in df_run.groupby("tc_id", sort=False):
                values[str(tc_id)] = time_above_threshold_s(g, thr=thr)

        chosen_tc, chosen_val = select_window_driver(values, vmin=vmin, vmax=vmax)
        status = "non-compliant"
        if chosen_val is not None and vmin <= chosen_val <= vmax:
            status = "compliant"

        out.append(
            {
                "run_id": run_id,
                "tc_id": chosen_tc,
                "tal_s": r2(chosen_val),
                "required_min_tal_s": r2(vmin),
                "required_max_tal_s": r2(vmax),
                "status": status,
            }
        )

    out.sort(key=lambda x: x["run_id"])
    return out


def compute_q03(mes: pd.DataFrame, tc: pd.DataFrame, cfg: dict):
    margin = cfg["peak_margin_c"]

    liquidus_by_run = {
        r["run_id"]: (None if pd.isna(r["solder_liquidus_c"]) else float(r["solder_liquidus_c"]))
        for r in mes[["run_id", "solder_liquidus_c"]].to_dict("records")
    }

    min_peak_by_run = OrderedDict()
    failing_runs = []

    for run_id in mes["run_id"].tolist():
        df_run = tc[tc["run_id"] == run_id]
        peaks = {}
        for tc_id, g in df_run.groupby("tc_id", sort=False):
            if g.empty:
                continue
            peaks[str(tc_id)] = float(g["temp_c"].max())

        chosen_tc, chosen_peak = None, None
        items = [(tc_id, v) for tc_id, v in peaks.items() if v is not None]
        if items:
            items.sort(key=lambda x: (x[1], tc_id_key(x[0])))
            chosen_tc, chosen_peak = items[0]

        liquidus = liquidus_by_run.get(run_id)
        required = None if liquidus is None else float(liquidus + margin)

        if chosen_peak is None or required is None or chosen_peak < required:
            failing_runs.append(run_id)

        min_peak_by_run[run_id] = {
            "tc_id": chosen_tc,
            "peak_temp_c": r2(chosen_peak),
            "required_min_peak_c": r2(required),
        }

    failing_runs = sorted(failing_runs)

    return {
        "failing_runs": failing_runs,
        "min_peak_by_run": min_peak_by_run,
    }


def compute_q04(mes: pd.DataFrame, cfg: dict):
    out = []
    for r in mes.to_dict("records"):
        run_id = str(r.get("run_id"))
        boards_per_min = r.get("boards_per_min")
        board_length_cm = r.get("board_length_cm")
        loading_factor = r.get("loading_factor")
        actual_speed = r.get("conveyor_speed_cm_min")

        required = None
        if (
            boards_per_min is not None
            and board_length_cm is not None
            and loading_factor is not None
            and not pd.isna(boards_per_min)
            and not pd.isna(board_length_cm)
            and not pd.isna(loading_factor)
        ):
            lf = float(loading_factor)
            if lf > 0:
                required = float(boards_per_min) * float(board_length_cm) / lf

        meets = False
        if required is not None and actual_speed is not None and not pd.isna(actual_speed):
            meets = float(actual_speed) >= float(required)

        out.append(
            {
                "run_id": run_id,
                "required_min_speed_cm_min": r2(required),
                "actual_speed_cm_min": r2(None if pd.isna(actual_speed) else actual_speed),
                "meets": bool(meets),
            }
        )

    out.sort(key=lambda x: x["run_id"])
    return out


def compute_q05(
    mes: pd.DataFrame,
    defects: pd.DataFrame,
    q01: dict,
    q02: list,
    q03: dict,
    q04: list,
):
    # Quality: fp_yield_pct from SUMMARY row in test_defects.csv
    summary = defects[defects["inspection_stage"].astype(str).str.upper() == "SUMMARY"].copy()
    summary["fp_yield_pct"] = pd.to_numeric(summary["fp_yield_pct"], errors="coerce")
    yield_by_run = summary.set_index("run_id")["fp_yield_pct"].to_dict()

    # Supplemental quality tie-break: total defect count excluding SUMMARY rows
    non_sum = defects[defects["inspection_stage"].astype(str).str.upper() != "SUMMARY"].copy()
    defect_count_by_run = non_sum.groupby("run_id")["count"].sum().to_dict()

    ramp_ok = {
        run_id: (
            q01["max_ramp_by_run"][run_id]["max_preheat_ramp_c_per_s"] is not None
            and q01["max_ramp_by_run"][run_id]["max_preheat_ramp_c_per_s"]
            <= q01["ramp_rate_limit_c_per_s"]
        )
        for run_id in q01["max_ramp_by_run"].keys()
    }
    tal_ok = {row["run_id"]: (row["status"] == "compliant") for row in q02}
    peak_ok = {
        run_id: (
            q03["min_peak_by_run"][run_id]["peak_temp_c"] is not None
            and q03["min_peak_by_run"][run_id]["required_min_peak_c"] is not None
            and q03["min_peak_by_run"][run_id]["peak_temp_c"]
            >= q03["min_peak_by_run"][run_id]["required_min_peak_c"]
        )
        for run_id in q03["min_peak_by_run"].keys()
    }
    speed_ok = {row["run_id"]: bool(row["meets"]) for row in q04}

    # Score and select per family
    base = mes[["run_id", "board_family", "boards_per_min", "downtime_s"]].copy()
    base["fp_yield_pct"] = base["run_id"].map(yield_by_run).astype(float)
    base["defect_count"] = base["run_id"].map(defect_count_by_run).fillna(0).astype(float)

    base["all_compliant"] = base["run_id"].map(
        lambda rid: bool(ramp_ok.get(rid, False) and tal_ok.get(rid, False) and peak_ok.get(rid, False) and speed_ok.get(rid, False))
    )

    def rank_key(row):
        # Prefer compliant runs; then higher yield; then fewer defects; then higher throughput; then lower downtime
        compliant_rank = 0 if bool(row["all_compliant"]) else 1
        y = row["fp_yield_pct"]
        b = row["boards_per_min"]
        d = row["downtime_s"]
        defects_ct = row["defect_count"]
        # ensure numeric fallbacks
        y = float(y) if not pd.isna(y) else -1e9
        b = float(b) if not pd.isna(b) else -1e9
        d = float(d) if not pd.isna(d) else 1e9
        defects_ct = float(defects_ct) if not pd.isna(defects_ct) else 1e9
        return (compliant_rank, -y, defects_ct, -b, d, str(row["run_id"]))

    out = []
    for fam, g in base.groupby("board_family", sort=True):
        rows = list(g.to_dict("records"))
        rows.sort(key=rank_key)
        best_run_id = str(rows[0]["run_id"])
        runner_ups = sorted([str(r["run_id"]) for r in rows[1:]])
        out.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_ups,
            }
        )

    out.sort(key=lambda x: x["board_family"])
    return out


def write_json(path: str, obj):
    Path(os.path.dirname(path)).mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def validate_outputs(mes: pd.DataFrame):
    out_dir = Path(OUT_DIR)
    required = [out_dir / f"q0{i}.json" for i in range(1, 6)]
    for p in required:
        assert p.is_file() and p.stat().st_size > 0, f"missing output: {p}"
        with p.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks
    run_ids = mes["run_id"].astype(str).tolist()

    with (out_dir / "q01.json").open("r", encoding="utf-8") as f:
        q01 = json.load(f)
    assert set(q01["max_ramp_by_run"].keys()) == set(run_ids)

    with (out_dir / "q02.json").open("r", encoding="utf-8") as f:
        q02 = json.load(f)
    assert [r["run_id"] for r in q02] == sorted(run_ids)

    with (out_dir / "q03.json").open("r", encoding="utf-8") as f:
        q03 = json.load(f)
    assert set(q03["min_peak_by_run"].keys()) == set(run_ids)

    with (out_dir / "q04.json").open("r", encoding="utf-8") as f:
        q04 = json.load(f)
    assert [r["run_id"] for r in q04] == sorted(run_ids)

    with (out_dir / "q05.json").open("r", encoding="utf-8") as f:
        q05 = json.load(f)
    fams = sorted(mes["board_family"].astype(str).unique().tolist())
    assert [r["board_family"] for r in q05] == fams


def main():
    mes, tc, defects = load_inputs()
    cfg = handbook_cfg()

    q01 = compute_q01(mes, tc, cfg)
    q02 = compute_q02(mes, tc, cfg)
    q03 = compute_q03(mes, tc, cfg)
    q04 = compute_q04(mes, cfg)
    q05 = compute_q05(mes, defects, q01, q02, q03, q04)

    write_json(os.path.join(OUT_DIR, "q01.json"), q01)
    write_json(os.path.join(OUT_DIR, "q02.json"), q02)
    write_json(os.path.join(OUT_DIR, "q03.json"), q03)
    write_json(os.path.join(OUT_DIR, "q04.json"), q04)
    write_json(os.path.join(OUT_DIR, "q05.json"), q05)

    validate_outputs(mes)


if __name__ == "__main__":
    main()
