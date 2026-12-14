import json
import math
import re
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


def extract_handbook_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    parts = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(parts)


def _must_find(pattern: str, text: str, label: str) -> re.Match:
    m = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        raise RuntimeError(f"Could not find {label} in handbook via pattern: {pattern}")
    return m


def extract_cfg_from_handbook(text: str) -> dict:
    m_preheat = _must_find(
        r"preheat\s+section.*?between\s*(\d+(?:\.\d+)?)\s*°?\s*c\s*to\s*(\d+(?:\.\d+)?)\s*°?\s*c",
        text,
        "preheat temperature range",
    )

    m_ramp = _must_find(
        r"rate\s+of\s+rise\s+to\s+less\s+than\s*(\d+(?:\.\d+)?)\s*[^0-9a-zA-Z]{0,3}\s*c\s*/\s*second",
        text,
        "preheat ramp-rate limit",
    )

    m_wetting = _must_find(
        r"wetting\s*time\s+is\s+normally\s*(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*seconds",
        text,
        "wetting/TAL time window",
    )

    m_peak_margin = _must_find(
        r"ex\s*-?\s*ceeded\s+by\s+approximately\s*(\d+(?:\.\d+)?)\s*°?\s*c",
        text,
        "peak margin above liquidus",
    )

    return {
        "preheat_region": {
            "type": "temp_band",
            "tmin": float(m_preheat.group(1)),
            "tmax": float(m_preheat.group(2)),
        },
        "ramp_limit_c_per_s": float(m_ramp.group(1)),
        "tal_min_s": float(m_wetting.group(1)),
        "tal_max_s": float(m_wetting.group(2)),
        "peak_margin_c": float(m_peak_margin.group(1)),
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


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    handbook_text = extract_handbook_text(DATA_DIR / "handbook.pdf")
    cfg = extract_cfg_from_handbook(handbook_text)

    mes = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    mes["run_id"] = mes["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    mes = mes.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    run_ids = mes["run_id"].astype(str).tolist()

    preheat_tmin = cfg["preheat_region"]["tmin"]
    preheat_tmax = cfg["preheat_region"]["tmax"]
    ramp_limit = cfg["ramp_limit_c_per_s"]
    tal_min = cfg["tal_min_s"]
    tal_max = cfg["tal_max_s"]
    peak_margin = cfg["peak_margin_c"]

    # Q01
    max_ramp_by_run = {}
    violating_runs = []

    for run_id in run_ids:
        df_run = tc[tc["run_id"] == run_id]
        best_val = None
        best_tc = None
        for tc_id, g in df_run.groupby("tc_id", sort=True):
            val = max_slope_in_temp_band(g, preheat_tmin, preheat_tmax)
            if val is None:
                continue
            if best_val is None or (val > best_val) or (val == best_val and tc_id < best_tc):
                best_val = val
                best_tc = tc_id

        max_ramp_by_run[run_id] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }
        if best_val is not None and best_val > ramp_limit:
            violating_runs.append(run_id)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit),
        "violating_runs": sorted(violating_runs),
        "max_ramp_by_run": {k: max_ramp_by_run[k] for k in sorted(max_ramp_by_run)},
    }

    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2), encoding="utf-8")

    # Q02
    liquidus_by_run = mes.set_index("run_id")["solder_liquidus_c"].to_dict()
    tal_rows = []
    for run_id in run_ids:
        thr = liquidus_by_run.get(run_id)
        thr = None if pd.isna(thr) else float(thr)

        df_run = tc[tc["run_id"] == run_id]
        best_val = None
        best_tc = None
        if thr is not None and len(df_run) > 0:
            for tc_id, g in df_run.groupby("tc_id", sort=True):
                val = time_above_threshold_s(g, thr)
                if best_val is None or (val < best_val) or (val == best_val and tc_id < best_tc):
                    best_val = val
                    best_tc = tc_id

        status = "non-compliant"
        if best_val is not None and thr is not None and (tal_min <= best_val <= tal_max):
            status = "compliant"

        tal_rows.append(
            {
                "run_id": run_id,
                "tc_id": best_tc,
                "tal_s": r2(best_val),
                "required_min_tal_s": r2(tal_min),
                "required_max_tal_s": r2(tal_max),
                "status": status,
            }
        )

    tal_rows = sorted(tal_rows, key=lambda x: x["run_id"])
    (OUT_DIR / "q02.json").write_text(json.dumps(tal_rows, indent=2), encoding="utf-8")

    # Q03
    min_peak_by_run = {}
    failing_runs = []
    for run_id in run_ids:
        thr = liquidus_by_run.get(run_id)
        thr = None if pd.isna(thr) else float(thr)
        required_min_peak = None if thr is None else thr + peak_margin

        df_run = tc[tc["run_id"] == run_id]
        best_peak = None
        best_tc = None
        for tc_id, g in df_run.groupby("tc_id", sort=True):
            peak = g["temp_c"].max()
            peak = None if pd.isna(peak) else float(peak)
            if peak is None:
                continue
            if best_peak is None or (peak < best_peak) or (peak == best_peak and tc_id < best_tc):
                best_peak = peak
                best_tc = tc_id

        min_peak_by_run[run_id] = {
            "tc_id": best_tc,
            "peak_temp_c": r2(best_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        fails = False
        if best_peak is None or required_min_peak is None:
            fails = True
        elif best_peak < required_min_peak:
            fails = True

        if fails:
            failing_runs.append(run_id)

    q03 = {
        "failing_runs": sorted(failing_runs),
        "min_peak_by_run": {k: min_peak_by_run[k] for k in sorted(min_peak_by_run)},
    }
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2), encoding="utf-8")

    # Q04
    q04_rows = []
    for _, row in mes.iterrows():
        run_id = str(row["run_id"])
        boards_per_min = row.get("boards_per_min")
        board_length_cm = row.get("board_length_cm")
        load_factor = row.get("loading_factor")
        actual_speed = row.get("conveyor_speed_cm_min")

        def _f(v):
            return None if pd.isna(v) else float(v)

        boards_per_min = _f(boards_per_min)
        board_length_cm = _f(board_length_cm)
        load_factor = _f(load_factor)
        actual_speed = _f(actual_speed)

        required_min_speed = None
        if boards_per_min is not None and board_length_cm is not None and load_factor not in (None, 0.0):
            required_min_speed = (boards_per_min * board_length_cm) / load_factor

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
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2), encoding="utf-8")

    # Q05
    defects_summary = defects[defects["inspection_stage"] == "SUMMARY"][
        ["run_id", "fp_yield_pct", "count", "units_tested", "units_scrap"]
    ]

    run_metrics = mes[["run_id", "board_family", "boards_per_min", "conveyor_speed_cm_min"]].merge(
        defects_summary, on="run_id", how="left"
    )

    tal_status = {r["run_id"]: r["status"] for r in tal_rows}
    conveyor_meets = {r["run_id"]: r["meets"] for r in q04_rows}

    overall_compliant = {}
    for run_id in run_ids:
        ramp_val = max_ramp_by_run[run_id]["max_preheat_ramp_c_per_s"]
        tal_ok = tal_status.get(run_id) == "compliant"
        peak_val = min_peak_by_run[run_id]["peak_temp_c"]
        req_peak = min_peak_by_run[run_id]["required_min_peak_c"]
        peak_ok = peak_val is not None and req_peak is not None and peak_val >= req_peak
        conveyor_ok = conveyor_meets.get(run_id, False)
        ramp_ok = ramp_val is not None and ramp_val <= r2(ramp_limit)
        overall_compliant[run_id] = bool(ramp_ok and tal_ok and peak_ok and conveyor_ok)

    q05_rows = []
    for family, g in run_metrics.groupby("board_family", sort=True):
        g = g.copy()
        g["run_id"] = g["run_id"].astype(str)

        def _key(rec):
            rid = rec["run_id"]
            qual = rec["fp_yield_pct"]
            eff = rec["boards_per_min"]
            qual = -1e9 if pd.isna(qual) else float(qual)
            eff = -1e9 if pd.isna(eff) else float(eff)
            return (-qual, -eff, rid)

        runs_all = sorted(g.to_dict("records"), key=lambda r: r["run_id"])
        candidates = [r for r in runs_all if overall_compliant.get(r["run_id"], False)]
        if not candidates:
            candidates = runs_all

        best = sorted(candidates, key=_key)[0]["run_id"]
        runner_ups = sorted([r["run_id"] for r in runs_all if r["run_id"] != best])

        q05_rows.append(
            {
                "board_family": str(family),
                "best_run_id": str(best),
                "runner_up_run_ids": runner_ups,
            }
        )

    q05_rows = sorted(q05_rows, key=lambda x: x["board_family"])
    (OUT_DIR / "q05.json").write_text(json.dumps(q05_rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
