#!/usr/bin/env python3

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from pypdf import PdfReader


DATA_DIR = Path("/app/data")
OUT_DIR = Path("/app/output")


def r2(x: Any) -> Optional[float]:
    if x is None:
        return None
    try:
        xf = float(x)
    except Exception:
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf, 2))


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


@dataclass(frozen=True)
class HandbookCfg:
    preheat_tmin_c: float
    preheat_tmax_c: float
    ramp_rate_limit_c_per_s: float
    tal_min_s: float
    tal_max_s: float
    peak_margin_c: float


def load_handbook_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    parts: list[str] = []
    for p in reader.pages:
        parts.append(p.extract_text() or "")
    return "\n".join(parts)


def parse_handbook_cfg(handbook_text: str) -> HandbookCfg:
    t = _norm_ws(handbook_text)

    # Preheat temperature band (explicit numeric range)
    m_preheat = re.search(
        r"preheat section.*?between\s+(\d+(?:\.\d+)?)\s*\D*C\s*to\s*(\d+(?:\.\d+)?)\s*\D*C",
        t,
        flags=re.IGNORECASE,
    )
    if not m_preheat:
        raise RuntimeError("Could not find preheat temperature range in handbook")
    preheat_tmin_c = float(m_preheat.group(1))
    preheat_tmax_c = float(m_preheat.group(2))

    # Ramp rate limit in preheat
    m_ramp = re.search(
        r"rate of rise to less than\s*(\d+(?:\.\d+)?)\s*\D*C\s*/\s*second",
        t,
        flags=re.IGNORECASE,
    )
    if not m_ramp:
        raise RuntimeError("Could not find preheat ramp-rate limit in handbook")
    ramp_limit = float(m_ramp.group(1))

    # Wetting time (Time Above Liquidus / melting point) window
    m_wet = re.search(
        r"wetting time is normally\s*(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*seconds",
        t,
        flags=re.IGNORECASE,
    )
    if not m_wet:
        raise RuntimeError("Could not find wetting time window in handbook")
    tal_min_s = float(m_wet.group(1))
    tal_max_s = float(m_wet.group(2))

    # Peak temperature guidance: exceed melting point by ~20C
    m_peak = re.search(
        r"ex\W*ceeded by approximately\s*(\d+(?:\.\d+)?)\s*\D*C",
        t,
        flags=re.IGNORECASE,
    )
    if not m_peak:
        raise RuntimeError("Could not find peak margin guidance in handbook")
    peak_margin_c = float(m_peak.group(1))

    # Conveyor line-speed equation presence check (used in Q04).
    needed_phrases = ["LINE SPEED", "BOARDS PER MINUTE", "LENGTH PER BOARD", "LOAD FACTOR"]
    missing = [p for p in needed_phrases if p.lower() not in t.lower()]
    if missing:
        raise RuntimeError(f"Handbook missing expected line-speed phrasing: {missing}")

    return HandbookCfg(
        preheat_tmin_c=preheat_tmin_c,
        preheat_tmax_c=preheat_tmax_c,
        ramp_rate_limit_c_per_s=ramp_limit,
        tal_min_s=tal_min_s,
        tal_max_s=tal_max_s,
        peak_margin_c=peak_margin_c,
    )


def max_slope_in_temp_band(df_tc: pd.DataFrame, tmin: float, tmax: float) -> Optional[float]:
    g = df_tc.sort_values("time_s", kind="mergesort")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    best: Optional[float] = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        # include any segment that intersects the band [tmin, tmax]
        if (max(y[i - 1], y[i]) >= tmin) and (min(y[i - 1], y[i]) <= tmax):
            s = (y[i] - y[i - 1]) / dt
            best = s if best is None else max(best, s)
    return best


def time_above_threshold_s(df_tc: pd.DataFrame, thr: float) -> float:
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


def _stable_min(items: list[tuple[str, Optional[float]]]) -> tuple[str, Optional[float]]:
    # None sorts last (treated as missing)
    return sorted(items, key=lambda x: (float("inf") if x[1] is None else x[1], x[0]))[0]


def _stable_max(items: list[tuple[str, Optional[float]]]) -> tuple[str, Optional[float]]:
    # None sorts last (treated as missing)
    return sorted(items, key=lambda x: (-(float("-inf") if x[1] is None else x[1]), x[0]))[0]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    handbook_text = load_handbook_text(DATA_DIR / "handbook.pdf")
    cfg = parse_handbook_cfg(handbook_text)

    runs = pd.read_csv(DATA_DIR / "mes_log.csv", dtype={"run_id": str, "board_family": str})
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv", dtype={"run_id": str, "tc_id": str})
    defects = pd.read_csv(DATA_DIR / "test_defects.csv", dtype={"run_id": str})

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    run_ids = list(runs["run_id"].astype(str))

    # Pre-group thermocouple data for quick access
    tc_by_run: dict[str, pd.DataFrame] = {rid: df for rid, df in tc.groupby("run_id", sort=False)}

    # -----------------
    # Q01: Max preheat ramp rate per run (representative TC = worst-case for max-only limit)
    # -----------------
    max_ramp_by_run: dict[str, dict[str, Any]] = {}
    violating_runs_q01: list[str] = []

    for rid in sorted(run_ids):
        df_run = tc_by_run.get(rid)
        if df_run is None or df_run.empty:
            max_ramp_by_run[rid] = {"tc_id": None, "max_preheat_ramp_c_per_s": None}
            violating_runs_q01.append(rid)
            continue

        per_tc: list[tuple[str, Optional[float]]] = []
        for tc_id, df_tc_tc in df_run.groupby("tc_id", sort=False):
            ramp = max_slope_in_temp_band(df_tc_tc, cfg.preheat_tmin_c, cfg.preheat_tmax_c)
            per_tc.append((str(tc_id), ramp))

        sel_tc_id, sel_ramp = _stable_max(per_tc)
        max_ramp_by_run[rid] = {"tc_id": sel_tc_id, "max_preheat_ramp_c_per_s": r2(sel_ramp)}

        if sel_ramp is None or sel_ramp >= cfg.ramp_rate_limit_c_per_s:
            violating_runs_q01.append(rid)

    q01 = {
        "ramp_rate_limit_c_per_s": r2(cfg.ramp_rate_limit_c_per_s),
        "violating_runs": sorted(violating_runs_q01),
        "max_ramp_by_run": {rid: max_ramp_by_run[rid] for rid in sorted(max_ramp_by_run)},
    }

    # -----------------
    # Q02: TAL (wetting time) per run (threshold = solder_liquidus_c, window from handbook)
    # -----------------
    tal_rows: list[dict[str, Any]] = []

    for _, run in runs.iterrows():
        rid = str(run["run_id"])
        thr = run.get("solder_liquidus_c")
        thr_f = None if pd.isna(thr) else float(thr)

        df_run = tc_by_run.get(rid)
        if thr_f is None or df_run is None or df_run.empty:
            tal_rows.append(
                {
                    "run_id": rid,
                    "tc_id": None,
                    "tal_s": None,
                    "required_min_tal_s": r2(cfg.tal_min_s),
                    "required_max_tal_s": r2(cfg.tal_max_s),
                    "status": "non-compliant",
                }
            )
            continue

        per_tc: list[tuple[str, float]] = []
        for tc_id, df_tc_tc in df_run.groupby("tc_id", sort=False):
            tal = time_above_threshold_s(df_tc_tc, thr_f)
            per_tc.append((str(tc_id), tal))

        # Determine compliance window across all TCs, then select the TC driving the result.
        tal_values = [v for _, v in per_tc]
        any_below = any(v < cfg.tal_min_s for v in tal_values)
        any_above = any(v > cfg.tal_max_s for v in tal_values)

        if any_below:
            sel_tc_id, sel_tal = _stable_min([(tc_id, v) for tc_id, v in per_tc])
            status = "non-compliant"
        elif any_above:
            sel_tc_id, sel_tal = _stable_max([(tc_id, v) for tc_id, v in per_tc])
            status = "non-compliant"
        else:
            # Handbook is silent on a representative TC for TAL; choose conservative min-TAL.
            sel_tc_id, sel_tal = _stable_min([(tc_id, v) for tc_id, v in per_tc])
            status = "compliant"

        tal_rows.append(
            {
                "run_id": rid,
                "tc_id": sel_tc_id,
                "tal_s": r2(sel_tal),
                "required_min_tal_s": r2(cfg.tal_min_s),
                "required_max_tal_s": r2(cfg.tal_max_s),
                "status": status,
            }
        )

    tal_rows = sorted(tal_rows, key=lambda x: x["run_id"])

    # -----------------
    # Q03: Peak requirement per run (cold spot = minimum peak across TCs)
    # -----------------
    min_peak_by_run: dict[str, dict[str, Any]] = {}
    failing_runs_q03: list[str] = []

    for _, run in runs.iterrows():
        rid = str(run["run_id"])
        thr = run.get("solder_liquidus_c")
        thr_f = None if pd.isna(thr) else float(thr)
        required_min_peak = None if thr_f is None else (thr_f + cfg.peak_margin_c)

        df_run = tc_by_run.get(rid)
        if df_run is None or df_run.empty:
            min_peak_by_run[rid] = {
                "tc_id": None,
                "peak_temp_c": None,
                "required_min_peak_c": r2(required_min_peak),
            }
            failing_runs_q03.append(rid)
            continue

        per_tc_peak: list[tuple[str, Optional[float]]] = []
        for tc_id, df_tc_tc in df_run.groupby("tc_id", sort=False):
            peak = None
            if not df_tc_tc.empty:
                peak = float(df_tc_tc["temp_c"].max())
            per_tc_peak.append((str(tc_id), peak))

        sel_tc_id, sel_peak = _stable_min(per_tc_peak)
        min_peak_by_run[rid] = {
            "tc_id": sel_tc_id,
            "peak_temp_c": r2(sel_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

        if required_min_peak is None or sel_peak is None or sel_peak < required_min_peak:
            failing_runs_q03.append(rid)

    q03 = {
        "failing_runs": sorted(failing_runs_q03),
        "min_peak_by_run": {rid: min_peak_by_run[rid] for rid in sorted(min_peak_by_run)},
    }

    # -----------------
    # Q04: Conveyor feasibility (minimum line speed from handbook equation)
    # required_min_speed = boards_per_min * length_per_board / load_factor
    # -----------------
    q04_rows: list[dict[str, Any]] = []

    for _, run in runs.iterrows():
        rid = str(run["run_id"])
        b_len = run.get("board_length_cm")
        bpm = run.get("boards_per_min")
        lf = run.get("loading_factor")
        actual_speed = run.get("conveyor_speed_cm_min")

        if pd.isna(b_len) or pd.isna(bpm) or pd.isna(lf) or float(lf) <= 0 or pd.isna(actual_speed):
            q04_rows.append(
                {
                    "run_id": rid,
                    "required_min_speed_cm_min": None,
                    "actual_speed_cm_min": None if pd.isna(actual_speed) else r2(actual_speed),
                    "meets": False,
                }
            )
            continue

        required_min_speed = (float(bpm) * float(b_len)) / float(lf)
        meets = float(actual_speed) >= required_min_speed

        q04_rows.append(
            {
                "run_id": rid,
                "required_min_speed_cm_min": r2(required_min_speed),
                "actual_speed_cm_min": r2(actual_speed),
                "meets": bool(meets),
            }
        )

    q04_rows = sorted(q04_rows, key=lambda x: x["run_id"])

    # -----------------
    # Q05: Best run per board_family based on quality (yield) then efficiency (throughput)
    # -----------------
    summary = defects[defects["inspection_stage"] == "SUMMARY"].copy()
    summary = summary.set_index("run_id")

    violating_set_q01 = set(violating_runs_q01)
    tal_noncompliant_set = {r["run_id"] for r in tal_rows if r["status"] == "non-compliant"}
    failing_set_q03 = set(failing_runs_q03)
    q04_noncompliant_set = {r["run_id"] for r in q04_rows if not r["meets"]}

    def run_is_compliant(rid: str) -> bool:
        return (
            rid not in violating_set_q01
            and rid not in tal_noncompliant_set
            and rid not in failing_set_q03
            and rid not in q04_noncompliant_set
        )

    q05_rows: list[dict[str, Any]] = []
    for fam, df_fam in runs.groupby("board_family", sort=True):
        fam_run_ids = sorted(df_fam["run_id"].astype(str).tolist())

        # Build ranking tuple: prefer full compliance, then higher yield, then lower scrap/rework/defects,
        # then higher throughput and speed.
        scored: list[tuple[tuple[Any, ...], str]] = []
        for rid in fam_run_ids:
            s = summary.loc[rid]
            fp_yield = None if pd.isna(s.get("fp_yield_pct")) else float(s.get("fp_yield_pct"))
            units_scrap = None if pd.isna(s.get("units_scrap")) else float(s.get("units_scrap"))
            units_rework = None if pd.isna(s.get("units_rework")) else float(s.get("units_rework"))
            defect_count = None if pd.isna(s.get("count")) else float(s.get("count"))

            rrow = df_fam[df_fam["run_id"].astype(str) == rid].iloc[0]
            bpm = None if pd.isna(rrow.get("boards_per_min")) else float(rrow.get("boards_per_min"))
            spd = None if pd.isna(rrow.get("conveyor_speed_cm_min")) else float(rrow.get("conveyor_speed_cm_min"))
            downtime = None if pd.isna(rrow.get("downtime_s")) else float(rrow.get("downtime_s"))

            compliant_flag = 1 if run_is_compliant(rid) else 0

            # Sorting: higher compliant_flag, higher yield, lower scrap/rework/defects, higher bpm/speed, lower downtime
            score = (
                -compliant_flag,
                -(fp_yield if fp_yield is not None else float("-inf")),
                (units_scrap if units_scrap is not None else float("inf")),
                (units_rework if units_rework is not None else float("inf")),
                (defect_count if defect_count is not None else float("inf")),
                -(bpm if bpm is not None else float("-inf")),
                -(spd if spd is not None else float("-inf")),
                (downtime if downtime is not None else float("inf")),
                rid,
            )
            scored.append((score, rid))

        best_run_id = sorted(scored, key=lambda x: x[0])[0][1]
        runner_ups = [r for r in fam_run_ids if r != best_run_id]

        q05_rows.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_ups,
            }
        )

    q05_rows = sorted(q05_rows, key=lambda x: x["board_family"])

    # -----------------
    # Write outputs
    # -----------------
    (OUT_DIR / "q01.json").write_text(json.dumps(q01, indent=2), encoding="utf-8")
    (OUT_DIR / "q02.json").write_text(json.dumps(tal_rows, indent=2), encoding="utf-8")
    (OUT_DIR / "q03.json").write_text(json.dumps(q03, indent=2), encoding="utf-8")
    (OUT_DIR / "q04.json").write_text(json.dumps(q04_rows, indent=2), encoding="utf-8")
    (OUT_DIR / "q05.json").write_text(json.dumps(q05_rows, indent=2), encoding="utf-8")

    # -----------------
    # Spot checks required by the task skill
    # -----------------
    spot = [run_ids[0], run_ids[len(run_ids) // 2], run_ids[-1]]
    print("CFG:", cfg)
    print("Spot-check runs:", spot)

    for rid in spot:
        df_run = tc_by_run[rid]
        per_tc = []
        for tc_id, df_tc_tc in df_run.groupby("tc_id", sort=False):
            ramp = max_slope_in_temp_band(df_tc_tc, cfg.preheat_tmin_c, cfg.preheat_tmax_c)
            per_tc.append((str(tc_id), ramp))
        sel_tc_id, sel_ramp = _stable_max(per_tc)
        print("Q01", rid, "per_tc_ramp", {k: r2(v) for k, v in per_tc}, "selected", sel_tc_id, r2(sel_ramp))

        thr = float(runs.loc[runs.run_id == rid, "solder_liquidus_c"].iloc[0])
        per_tc_tal = []
        for tc_id, df_tc_tc in df_run.groupby("tc_id", sort=False):
            per_tc_tal.append((str(tc_id), time_above_threshold_s(df_tc_tc, thr)))
        tal_vals = [v for _, v in per_tc_tal]
        any_below = any(v < cfg.tal_min_s for v in tal_vals)
        any_above = any(v > cfg.tal_max_s for v in tal_vals)
        if any_below:
            s_tc, s_tal = _stable_min(per_tc_tal)
        elif any_above:
            s_tc, s_tal = _stable_max(per_tc_tal)
        else:
            s_tc, s_tal = _stable_min(per_tc_tal)
        print("Q02", rid, "per_tc_tal", {k: r2(v) for k, v in per_tc_tal}, "selected", s_tc, r2(s_tal))


if __name__ == "__main__":
    main()
