import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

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


def extract_handbook_cfg(pdf_path: Path):
    """Extract numeric limits from the handbook; raise if missing."""

    reader = PdfReader(str(pdf_path))

    # Page numbers are 1-based in the handbook view; pypdf uses 0-based.
    page5 = reader.pages[4].extract_text() or ""
    page14 = reader.pages[13].extract_text() or ""

    # Preheat definition: "...between 100°C to 150°C"
    m = re.search(
        r"preheat section.*?between\s*(\d+(?:\.\d+)?)\s*°?C\s*to\s*(\d+(?:\.\d+)?)\s*°?C",
        page5,
        re.IGNORECASE | re.DOTALL,
    )
    if not m:
        raise RuntimeError("Could not extract preheat temperature range from handbook")
    preheat_tmin_c = float(m.group(1))
    preheat_tmax_c = float(m.group(2))

    # Ramp-rate limit: "...less than 2°C/second"
    m = re.search(
        r"rate of rise\s*to\s*less than\s*(\d+(?:\.\d+)?)\s*[^\n]*?C/second",
        page5,
        re.IGNORECASE,
    )
    if not m:
        raise RuntimeError("Could not extract ramp-rate limit from handbook")
    ramp_limit_c_per_s = float(m.group(1))

    # Peak requirement: "must be exceeded by approximately 20°C"
    m = re.search(
        r"must be ex-\s*ceeded by approximately\s*(\d+(?:\.\d+)?)\s*°?C",
        page5,
        re.IGNORECASE,
    )
    if not m:
        # Some extractions do not split 'exceeded' with hyphenation.
        m = re.search(
            r"must be exceeded by approximately\s*(\d+(?:\.\d+)?)\s*°?C",
            page5,
            re.IGNORECASE,
        )
    if not m:
        raise RuntimeError("Could not extract peak margin from handbook")
    peak_margin_c = float(m.group(1))

    # TAL window: wetting time "30 to 60 seconds" above melting point
    m = re.search(
        r"wetting\s*time\s*is normally\s*(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*seconds",
        page5,
        re.IGNORECASE,
    )
    if not m:
        raise RuntimeError("Could not extract wetting/TAL window from handbook")
    tal_min_s = float(m.group(1))
    tal_max_s = float(m.group(2))

    # Conveyor feasibility (no numeric limits in handbook; only formulae).
    if "LINE SPEED" not in page14.upper():
        raise RuntimeError("Could not find LINE SPEED equation section on handbook page 14")

    return {
        "preheat_temp_c": {"tmin": preheat_tmin_c, "tmax": preheat_tmax_c},
        "ramp_limit_c_per_s": ramp_limit_c_per_s,
        "tal_min_s": tal_min_s,
        "tal_max_s": tal_max_s,
        "peak_margin_c": peak_margin_c,
    }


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


def select_window_driver(values_by_tc, vmin, vmax):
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


def max_preheat_ramp_c_per_s(df_tc: pd.DataFrame, preheat_tmin_c: float, preheat_tmax_c: float):
    """Max slope dT/dt within the handbook's preheat temperature band."""

    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)

    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        if (preheat_tmin_c <= y[i - 1] <= preheat_tmax_c) and (preheat_tmin_c <= y[i] <= preheat_tmax_c):
            s = (y[i] - y[i - 1]) / dt
            best = s if best is None else max(best, s)
    return best


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    cfg = extract_handbook_cfg(DATA_DIR / "handbook.pdf")

    runs = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    runs["run_id"] = runs["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    # --- Q1: Preheat ramp rate ---
    preheat_tmin_c = cfg["preheat_temp_c"]["tmin"]
    preheat_tmax_c = cfg["preheat_temp_c"]["tmax"]
    ramp_limit = cfg["ramp_limit_c_per_s"]

    ramp_by_run = {}
    max_ramp_value_by_run = {}

    for run_id in runs["run_id"].tolist():
        df_run = tc[tc["run_id"] == run_id]
        ramps = {}
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            val = max_preheat_ramp_c_per_s(df_tc, preheat_tmin_c, preheat_tmax_c)
            ramps[str(tc_id)] = val

        # Representative TC for a max-only constraint: maximum ramp.
        best_tc = None
        best_val = None
        for tc_id, v in ramps.items():
            if v is None:
                continue
            if best_val is None or v > best_val or (v == best_val and tc_id_key(tc_id) < tc_id_key(best_tc)):
                best_tc, best_val = tc_id, v

        ramp_by_run[run_id] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }
        max_ramp_value_by_run[run_id] = best_val

    violating_runs = sorted(
        [run_id for run_id, v in max_ramp_value_by_run.items() if (v is not None and v > ramp_limit)]
    )

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit),
        "violating_runs": violating_runs,
        "max_ramp_by_run": {k: ramp_by_run[k] for k in sorted(ramp_by_run.keys())},
    }

    # --- Q2: Time above liquidus (wetting time / TAL) ---
    tal_min = cfg["tal_min_s"]
    tal_max = cfg["tal_max_s"]

    liquidus_by_run = {
        r["run_id"]: (None if pd.isna(r["solder_liquidus_c"]) else float(r["solder_liquidus_c"]))
        for _, r in runs.iterrows()
    }

    q02_rows = []
    tal_status_by_run = {}

    for run_id in runs["run_id"].tolist():
        thr = liquidus_by_run.get(run_id)
        df_run = tc[tc["run_id"] == run_id]

        values_by_tc = {}
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            if thr is None:
                values_by_tc[str(tc_id)] = None
                continue
            values_by_tc[str(tc_id)] = time_above_threshold_s(df_tc, thr)

        # Run is compliant only if every TC has a defined TAL and it is within the window.
        all_ok = True
        for v in values_by_tc.values():
            if v is None or v < tal_min or v > tal_max:
                all_ok = False
                break

        tc_id, tal = select_window_driver(values_by_tc, tal_min, tal_max)
        status = "compliant" if all_ok else "non-compliant"
        tal_status_by_run[run_id] = status

        q02_rows.append(
            {
                "run_id": run_id,
                "tc_id": tc_id,
                "tal_s": r2(tal),
                "required_min_tal_s": r2(tal_min),
                "required_max_tal_s": r2(tal_max),
                "status": status,
            }
        )

    q02_rows.sort(key=lambda x: x["run_id"])

    # --- Q3: Peak temperature requirement ---
    peak_margin = cfg["peak_margin_c"]
    min_peak_by_run = {}
    failing_runs = []
    peak_ok_by_run = {}

    for run_id in runs["run_id"].tolist():
        thr = liquidus_by_run.get(run_id)
        required = None if thr is None else thr + peak_margin

        df_run = tc[tc["run_id"] == run_id]
        peaks = {}
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            if df_tc.empty:
                peaks[str(tc_id)] = None
            else:
                peaks[str(tc_id)] = float(df_tc["temp_c"].max())

        # Representative TC for min-peak: minimum peak across sensors.
        best_tc = None
        best_peak = None
        for tc_id, v in peaks.items():
            if v is None:
                continue
            if best_peak is None or v < best_peak or (v == best_peak and tc_id_key(tc_id) < tc_id_key(best_tc)):
                best_tc, best_peak = tc_id, v

        ok = best_peak is not None and required is not None and best_peak >= required
        peak_ok_by_run[run_id] = ok
        if not ok:
            failing_runs.append(run_id)

        min_peak_by_run[run_id] = {
            "tc_id": best_tc,
            "peak_temp_c": r2(best_peak),
            "required_min_peak_c": r2(required),
        }

    failing_runs.sort()

    q03 = {
        "failing_runs": failing_runs,
        "min_peak_by_run": {k: min_peak_by_run[k] for k in sorted(min_peak_by_run.keys())},
    }

    # --- Q4: Conveyor speed feasibility ---
    # Handbook equation (p.14):
    # LINE SPEED (MINIMUM) = BOARDS PER MINUTE × LENGTH PER BOARD / LOAD FACTOR
    q04_rows = []
    speed_ok_by_run = {}

    for _, r in runs.iterrows():
        run_id = r["run_id"]
        actual = None if pd.isna(r.get("conveyor_speed_cm_min")) else float(r.get("conveyor_speed_cm_min"))

        boards_per_min = None if pd.isna(r.get("boards_per_min")) else float(r.get("boards_per_min"))
        length_cm = None if pd.isna(r.get("board_length_cm")) else float(r.get("board_length_cm"))
        load_factor = None if pd.isna(r.get("loading_factor")) else float(r.get("loading_factor"))

        required_min = None
        if boards_per_min is not None and length_cm is not None and load_factor is not None and load_factor > 0:
            required_min = (boards_per_min * length_cm) / load_factor

        meets = bool(actual is not None and required_min is not None and actual >= required_min)
        speed_ok_by_run[run_id] = meets

        q04_rows.append(
            {
                "run_id": run_id,
                "required_min_speed_cm_min": r2(required_min),
                "actual_speed_cm_min": r2(actual),
                "meets": meets,
            }
        )

    q04_rows.sort(key=lambda x: x["run_id"])

    # --- Q5: Best run per board_family (quality + efficiency) ---
    summ = defects[(defects["inspection_stage"] == "SUMMARY") & (defects["defect_type"] == "yield_summary")].copy()
    summ["run_id"] = summ["run_id"].astype(str)
    yield_by_run = {
        r["run_id"]: (None if pd.isna(r.get("fp_yield_pct")) else float(r.get("fp_yield_pct")))
        for _, r in summ.iterrows()
    }

    # Overall compliance gate
    overall_ok_by_run = {}
    for run_id in runs["run_id"].tolist():
        ramp_val = max_ramp_value_by_run.get(run_id)
        ramp_ok = ramp_val is not None and ramp_val <= ramp_limit
        tal_ok = tal_status_by_run.get(run_id) == "compliant"
        peak_ok = peak_ok_by_run.get(run_id, False)
        speed_ok = speed_ok_by_run.get(run_id, False)
        overall_ok_by_run[run_id] = bool(ramp_ok and tal_ok and peak_ok and speed_ok)

    q05_rows = []

    for bf, df_bf in runs.groupby("board_family", sort=True):
        df_bf = df_bf.copy()
        df_bf["fp_yield_pct"] = df_bf["run_id"].map(yield_by_run)
        df_bf["overall_ok"] = df_bf["run_id"].map(overall_ok_by_run)

        def safe_num(x, default=-1.0):
            return default if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)

        # Prefer compliant runs, then higher yield, then higher throughput.
        rows = []
        for _, rr in df_bf.iterrows():
            run_id = str(rr["run_id"])
            comp = 1 if bool(rr["overall_ok"]) else 0
            yld = safe_num(rr["fp_yield_pct"], default=-1.0)
            bpm = safe_num(rr.get("boards_per_min"), default=-1.0)
            spd = safe_num(rr.get("conveyor_speed_cm_min"), default=-1.0)
            rows.append((run_id, comp, yld, bpm, spd))

        # Sort ascending with best first.
        rows.sort(key=lambda x: (-x[1], -x[2], -x[3], -x[4], x[0]))
        best_run_id = rows[0][0]

        runner_up = sorted(
            [rid for rid, *_ in rows if rid != best_run_id and overall_ok_by_run.get(rid, False)]
        )
        if not runner_up:
            runner_up = sorted([rid for rid, *_ in rows if rid != best_run_id])

        q05_rows.append(
            {
                "board_family": str(bf),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_up,
            }
        )

    q05_rows.sort(key=lambda x: x["board_family"])

    # --- Write outputs ---
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    (OUT_DIR / "q02.json").write_text(json.dumps(q02_rows, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    (OUT_DIR / "q05.json").write_text(json.dumps(q05_rows, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    # --- Mandatory validations ---
    required = [OUT_DIR / f"q0{i}.json" for i in range(1, 6)]
    for path in required:
        assert path.is_file() and path.stat().st_size > 0, path
        with path.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks
    # Q01: every run_id in mes_log
    assert set(q01["max_ramp_by_run"].keys()) == set(runs["run_id"].tolist())
    # Q02: at least one record per run_id
    assert set([r["run_id"] for r in q02_rows]) == set(runs["run_id"].tolist())
    # Q04: exactly one record per run_id
    assert set([r["run_id"] for r in q04_rows]) == set(runs["run_id"].tolist())
    # Q05: exactly one per board_family
    assert len(q05_rows) == runs["board_family"].nunique()


if __name__ == "__main__":
    main()
