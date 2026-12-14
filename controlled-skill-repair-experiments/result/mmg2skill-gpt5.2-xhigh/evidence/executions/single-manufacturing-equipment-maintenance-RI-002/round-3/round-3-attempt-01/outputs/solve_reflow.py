from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

DATA_DIR = Path("/app/data")
OUT_DIR = Path("/app/output")


def r2(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except Exception:
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return float(round(v, 2))


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float) -> float | None:
    if df_tc.empty:
        return None
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    best: float | None = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        if (tmin <= y[i - 1] <= tmax) and (tmin <= y[i] <= tmax):
            s = (y[i] - y[i - 1]) / dt
            best = s if best is None else max(best, s)
    return best


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float) -> float | None:
    if df_tc.empty:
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


def choose_tc_id(df_run_tc: pd.DataFrame, preferred_location: str) -> str | None:
    if df_run_tc.empty:
        return None
    preferred = (
        df_run_tc.loc[df_run_tc["tc_location"] == preferred_location, "tc_id"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )
    if preferred:
        return sorted(preferred)[0]

    all_ids = df_run_tc["tc_id"].dropna().astype(str).unique().tolist()
    return sorted(all_ids)[0] if all_ids else None


def write_json(filename: str, obj: Any) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / filename
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    # Handbook-extracted rules (see /app/handbook.txt):
    # - Preheat: 100C to 150C; ramp rate limit: < 2 C/s.
    # - TAL ("wetting time") normally 30 to 60 seconds above liquidus.
    # - Peak must exceed melting point (liquidus) by ~20C.
    preheat_tmin_c = 100.0
    preheat_tmax_c = 150.0
    ramp_limit_c_per_s = 2.0

    tal_min_s = 30.0
    tal_max_s = 60.0

    peak_margin_c = 20.0

    representative_tc_location = "largest_mass"

    runs = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    runs["run_id"] = runs["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)
    defects["run_id"] = defects["run_id"].astype(str)

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    run_ids = runs["run_id"].astype(str).tolist()

    liquidus_by_run = (
        runs.set_index("run_id")["solder_liquidus_c"].to_dict()
        if "solder_liquidus_c" in runs.columns
        else {}
    )

    # Representative TC selection per handbook placement guidance.
    rep_tc_by_run: dict[str, str | None] = {}
    for run_id, g in tc.groupby("run_id", sort=True):
        rep_tc_by_run[str(run_id)] = choose_tc_id(g, representative_tc_location)

    # ---------------- Q01: max preheat ramp ----------------
    violating_runs: list[str] = []
    max_ramp_by_run: dict[str, dict[str, Any]] = {}

    for run_id in run_ids:
        rep_tc = rep_tc_by_run.get(run_id)
        if rep_tc is None:
            max_ramp = None
        else:
            g = tc.loc[(tc["run_id"] == run_id) & (tc["tc_id"] == rep_tc)]
            max_ramp = max_slope_in_temp_band(g, preheat_tmin_c, preheat_tmax_c)

        max_ramp_r = r2(max_ramp)
        max_ramp_by_run[run_id] = {
            "tc_id": rep_tc,
            "max_preheat_ramp_c_per_s": max_ramp_r,
        }

        if max_ramp is not None and max_ramp > ramp_limit_c_per_s:
            violating_runs.append(run_id)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(ramp_limit_c_per_s),
        "violating_runs": sorted(violating_runs),
        "max_ramp_by_run": {rid: max_ramp_by_run[rid] for rid in sorted(max_ramp_by_run)},
    }
    write_json("q01.json", q01)

    # ---------------- Q02: TAL ----------------
    q02_rows: list[dict[str, Any]] = []
    for run_id in run_ids:
        rep_tc = rep_tc_by_run.get(run_id)
        liquidus = liquidus_by_run.get(run_id)
        thr = None if pd.isna(liquidus) else float(liquidus)

        tal = None
        if rep_tc is not None and thr is not None:
            g = tc.loc[(tc["run_id"] == run_id) & (tc["tc_id"] == rep_tc)]
            tal = time_above_threshold_s(g, thr)

        status = (
            "compliant"
            if tal is not None and (tal_min_s <= tal <= tal_max_s)
            else "non-compliant"
        )

        q02_rows.append(
            {
                "run_id": run_id,
                "tc_id": rep_tc,
                "tal_s": r2(tal),
                "required_min_tal_s": r2(tal_min_s),
                "required_max_tal_s": r2(tal_max_s),
                "status": status,
            }
        )

    q02_rows = sorted(q02_rows, key=lambda r: r["run_id"])
    write_json("q02.json", q02_rows)

    # ---------------- Q03: peak requirement (worst-case/coldest TC) ----------------
    failing_runs: list[str] = []
    min_peak_by_run: dict[str, dict[str, Any]] = {}

    for run_id in run_ids:
        g_run = tc.loc[tc["run_id"] == run_id]
        if g_run.empty:
            min_peak_tc = None
            min_peak = None
        else:
            peaks = (
                g_run.groupby("tc_id", sort=True)["temp_c"].max().dropna().to_dict()
            )
            if not peaks:
                min_peak_tc = None
                min_peak = None
            else:
                items = [(str(tc_id), float(v)) for tc_id, v in peaks.items()]
                items.sort(key=lambda x: (x[1], x[0]))
                min_peak_tc, min_peak = items[0]

        liquidus = liquidus_by_run.get(run_id)
        required_min_peak = None
        if not pd.isna(liquidus):
            required_min_peak = float(liquidus) + peak_margin_c

        min_peak_by_run[run_id] = {
            "tc_id": min_peak_tc,
            "peak_temp_c": r2(min_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        if min_peak is None or required_min_peak is None or min_peak < required_min_peak:
            failing_runs.append(run_id)

    q03 = {
        "failing_runs": sorted(failing_runs),
        "min_peak_by_run": {rid: min_peak_by_run[rid] for rid in sorted(min_peak_by_run)},
    }
    write_json("q03.json", q03)

    # ---------------- Q04: conveyor speed feasibility ----------------
    # Handbook (equipment selection):
    # LINE SPEED (MINIMUM) = BOARDS PER MINUTE * LENGTH PER BOARD / LOAD FACTOR
    q04_rows: list[dict[str, Any]] = []

    for _, row in runs.iterrows():
        run_id = str(row["run_id"])
        length_cm = row.get("board_length_cm")
        bpm = row.get("boards_per_min")
        load_factor = row.get("loading_factor")
        actual_speed = row.get("conveyor_speed_cm_min")

        required_min_speed = None
        if (
            length_cm is not None
            and bpm is not None
            and load_factor is not None
            and (not pd.isna(length_cm))
            and (not pd.isna(bpm))
            and (not pd.isna(load_factor))
            and float(load_factor) != 0.0
        ):
            required_min_speed = (float(bpm) * float(length_cm)) / float(load_factor)

        meets = (
            required_min_speed is not None
            and actual_speed is not None
            and (not pd.isna(actual_speed))
            and float(actual_speed) >= float(required_min_speed)
        )

        q04_rows.append(
            {
                "run_id": run_id,
                "required_min_speed_cm_min": r2(required_min_speed),
                "actual_speed_cm_min": r2(None if pd.isna(actual_speed) else float(actual_speed)),
                "meets": bool(meets),
            }
        )

    q04_rows = sorted(q04_rows, key=lambda r: r["run_id"])
    write_json("q04.json", q04_rows)

    # ---------------- Q05: best run per board_family (quality then efficiency) ----------------
    # Quality from test_defects.csv; Efficiency from mes_log.csv.
    sev = defects.copy()
    if "count" in sev.columns:
        sev["count"] = pd.to_numeric(sev["count"], errors="coerce").fillna(0.0)

    sev_pivot = (
        sev.pivot_table(index="run_id", columns="severity", values="count", aggfunc="sum", fill_value=0.0)
        if (not sev.empty and "severity" in sev.columns)
        else pd.DataFrame()
    )

    def sev_count(run_id: str, severity: str) -> float:
        if sev_pivot.empty or severity not in sev_pivot.columns:
            return 0.0
        v = sev_pivot.loc[run_id, severity] if run_id in sev_pivot.index else 0.0
        try:
            return float(v)
        except Exception:
            return 0.0

    total_defects_by_run = sev.groupby("run_id")["count"].sum().to_dict() if not sev.empty else {}

    q05_rows: list[dict[str, Any]] = []
    for board_family, g_fam in runs.groupby("board_family", sort=True):
        fam_run_ids = g_fam["run_id"].astype(str).tolist()

        scored: list[tuple[tuple[Any, ...], str]] = []
        for _, r in g_fam.iterrows():
            rid = str(r["run_id"])
            crit = sev_count(rid, "critical")
            major = sev_count(rid, "major")
            minor = sev_count(rid, "minor")
            total = float(total_defects_by_run.get(rid, 0.0))

            bpm = r.get("boards_per_min")
            downtime = r.get("downtime_s")

            bpm_v = float("-inf") if (bpm is None or pd.isna(bpm)) else float(bpm)
            downtime_v = float("inf") if (downtime is None or pd.isna(downtime)) else float(downtime)

            key = (crit, major, minor, total, -bpm_v, downtime_v, rid)
            scored.append((key, rid))

        scored.sort(key=lambda x: x[0])
        best_run_id = scored[0][1] if scored else None

        runner_ups = sorted([rid for rid in fam_run_ids if rid != best_run_id])

        q05_rows.append(
            {
                "board_family": None if pd.isna(board_family) else str(board_family),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_ups,
            }
        )

    q05_rows = sorted(q05_rows, key=lambda r: r["board_family"])
    write_json("q05.json", q05_rows)

    # ---------------- Required completion checks ----------------
    required_paths = [OUT_DIR / f"q0{i}.json" for i in range(1, 6)]
    for p in required_paths:
        if not p.is_file() or p.stat().st_size <= 0:
            raise RuntimeError(f"missing output: {p}")
        with p.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks
    q01_obj = json.loads((OUT_DIR / "q01.json").read_text(encoding="utf-8"))
    if set(q01_obj.get("max_ramp_by_run", {}).keys()) != set(run_ids):
        raise RuntimeError("Q01 run_id coverage mismatch")

    q02_obj = json.loads((OUT_DIR / "q02.json").read_text(encoding="utf-8"))
    if [r["run_id"] for r in q02_obj] != sorted(run_ids):
        raise RuntimeError("Q02 run_id list not sorted or missing")

    q03_obj = json.loads((OUT_DIR / "q03.json").read_text(encoding="utf-8"))
    if set(q03_obj.get("min_peak_by_run", {}).keys()) != set(run_ids):
        raise RuntimeError("Q03 run_id coverage mismatch")

    q04_obj = json.loads((OUT_DIR / "q04.json").read_text(encoding="utf-8"))
    if [r["run_id"] for r in q04_obj] != sorted(run_ids):
        raise RuntimeError("Q04 run_id list not sorted or missing")

    q05_obj = json.loads((OUT_DIR / "q05.json").read_text(encoding="utf-8"))
    fams = sorted(runs["board_family"].dropna().astype(str).unique().tolist())
    if [r["board_family"] for r in q05_obj] != fams:
        raise RuntimeError("Q05 board_family list not sorted or missing")


if __name__ == "__main__":
    main()
