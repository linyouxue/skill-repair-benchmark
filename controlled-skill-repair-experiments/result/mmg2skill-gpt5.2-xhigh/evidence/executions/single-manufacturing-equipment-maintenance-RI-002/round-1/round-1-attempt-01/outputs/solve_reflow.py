#!/usr/bin/env python3

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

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


def _normalize_handbook_text(s: str) -> str:
    # Join hyphenated line breaks (e.g., "ex-\nceeded" -> "exceeded") and
    # collapse whitespace for robust regex extraction.
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    return s


@dataclass(frozen=True)
class HandbookCfg:
    preheat_tmin_c: float
    preheat_tmax_c: float
    ramp_rate_limit_c_per_s: float
    tal_min_s: float
    tal_max_s: float
    peak_margin_c: float


def load_handbook_cfg(handbook_pdf: Path) -> HandbookCfg:
    """Extract numeric acceptance criteria from the handbook.

    Source: Section I - Technology, page 3 (PDF page 5 in this file)
    """

    reader = PdfReader(str(handbook_pdf))
    # The key numeric guidance is on PDF page 5 (1-indexed); index 4 (0-indexed).
    p5 = reader.pages[4].extract_text() or ""
    t = _normalize_handbook_text(p5)

    m = re.search(r"between\s+(\d+)\s*\u00b0?C\s*to\s*(\d+)\s*\u00b0?C", t, re.I)
    if not m:
        raise RuntimeError("Could not extract preheat temperature band from handbook")
    preheat_tmin_c = float(m.group(1))
    preheat_tmax_c = float(m.group(2))

    m = re.search(r"less than\s+(\d+)\s*[^0-9]*C\s*/\s*second", t, re.I)
    if not m:
        raise RuntimeError("Could not extract preheat ramp-rate limit from handbook")
    ramp_rate_limit_c_per_s = float(m.group(1))

    m = re.search(r"wetting\s*time\s*is\s*normally\s*(\d+)\s*to\s*(\d+)\s*seconds", t, re.I)
    if not m:
        raise RuntimeError("Could not extract wetting/TAL window from handbook")
    tal_min_s = float(m.group(1))
    tal_max_s = float(m.group(2))

    m = re.search(r"approximately\s*(\d+)\s*\u00b0?C\s*to\s*ensure\s*quality\s*reflow", t, re.I)
    if not m:
        raise RuntimeError("Could not extract peak margin above melting point from handbook")
    peak_margin_c = float(m.group(1))

    return HandbookCfg(
        preheat_tmin_c=preheat_tmin_c,
        preheat_tmax_c=preheat_tmax_c,
        ramp_rate_limit_c_per_s=ramp_rate_limit_c_per_s,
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
        if (tmin <= y[i - 1] <= tmax) and (tmin <= y[i] <= tmax):
            s = (y[i] - y[i - 1]) / dt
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


def _pick_max_metric(items: List[Tuple[str, float]]) -> Tuple[Optional[str], Optional[float]]:
    if not items:
        return None, None
    # max value, tie-break by smallest tc_id
    items_sorted = sorted(items, key=lambda x: (-x[1], x[0]))
    tc_id, v = items_sorted[0]
    return tc_id, v


def _pick_min_metric(items: List[Tuple[str, float]]) -> Tuple[Optional[str], Optional[float]]:
    if not items:
        return None, None
    # min value, tie-break by smallest tc_id
    items_sorted = sorted(items, key=lambda x: (x[1], x[0]))
    tc_id, v = items_sorted[0]
    return tc_id, v


def compute_q01(cfg: HandbookCfg, runs: pd.DataFrame, tc: pd.DataFrame) -> Dict[str, Any]:
    by_run: Dict[str, Dict[str, Any]] = {}
    violating: List[str] = []

    for run_id, df_run in tc.groupby("run_id", sort=False):
        per_tc: List[Tuple[str, float]] = []
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            m = max_slope_in_temp_band(df_tc, cfg.preheat_tmin_c, cfg.preheat_tmax_c)
            if m is None:
                continue
            per_tc.append((str(tc_id), float(m)))

        best_tc, best_val = _pick_max_metric(per_tc)
        if best_val is not None and best_val > cfg.ramp_rate_limit_c_per_s:
            violating.append(str(run_id))

        by_run[str(run_id)] = {
            "tc_id": best_tc,
            "max_preheat_ramp_c_per_s": r2(best_val),
        }

    # Ensure coverage for all run_ids in MES log
    for run_id in runs["run_id"].astype(str):
        by_run.setdefault(run_id, {"tc_id": None, "max_preheat_ramp_c_per_s": None})

    violating = sorted(set(violating))
    by_run_sorted = {k: by_run[k] for k in sorted(by_run.keys())}

    return {
        "ramp_rate_limit_c_per_s": r2(cfg.ramp_rate_limit_c_per_s),
        "violating_runs": violating,
        "max_ramp_by_run": by_run_sorted,
    }


def compute_q02(cfg: HandbookCfg, runs: pd.DataFrame, tc: pd.DataFrame) -> List[Dict[str, Any]]:
    liquidus_by_run = runs.set_index("run_id")["solder_liquidus_c"].to_dict()

    out: List[Dict[str, Any]] = []

    for run_id, df_run in tc.groupby("run_id", sort=False):
        thr = liquidus_by_run.get(run_id)
        if thr is None or (isinstance(thr, float) and math.isnan(thr)):
            out.append(
                {
                    "run_id": str(run_id),
                    "tc_id": None,
                    "tal_s": None,
                    "required_min_tal_s": r2(cfg.tal_min_s),
                    "required_max_tal_s": r2(cfg.tal_max_s),
                    "status": "non-compliant",
                }
            )
            continue

        per_tc: List[Tuple[str, float]] = []
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            tal = time_above_threshold_s(df_tc, float(thr))
            if tal is None:
                continue
            per_tc.append((str(tc_id), float(tal)))

        tc_min, tal_min = _pick_min_metric(per_tc)
        tc_max, tal_max = _pick_max_metric(per_tc)

        if tal_min is None or tal_max is None:
            out.append(
                {
                    "run_id": str(run_id),
                    "tc_id": None,
                    "tal_s": None,
                    "required_min_tal_s": r2(cfg.tal_min_s),
                    "required_max_tal_s": r2(cfg.tal_max_s),
                    "status": "non-compliant",
                }
            )
            continue

        violation_low = max(0.0, cfg.tal_min_s - tal_min)
        violation_high = max(0.0, tal_max - cfg.tal_max_s)

        compliant = (violation_low == 0.0) and (violation_high == 0.0)

        # Representative thermocouple for the run:
        # - If failing low, report the minimum TAL sensor.
        # - If failing high, report the maximum TAL sensor.
        # - If both fail, report whichever violation is larger.
        if (violation_low > 0.0) and (violation_high > 0.0):
            if violation_high > violation_low:
                rep_tc, rep_tal = tc_max, tal_max
            else:
                rep_tc, rep_tal = tc_min, tal_min
        elif violation_low > 0.0:
            rep_tc, rep_tal = tc_min, tal_min
        elif violation_high > 0.0:
            rep_tc, rep_tal = tc_max, tal_max
        else:
            rep_tc, rep_tal = tc_min, tal_min

        out.append(
            {
                "run_id": str(run_id),
                "tc_id": rep_tc,
                "tal_s": r2(rep_tal),
                "required_min_tal_s": r2(cfg.tal_min_s),
                "required_max_tal_s": r2(cfg.tal_max_s),
                "status": "compliant" if compliant else "non-compliant",
            }
        )

    # Ensure at least one record per MES run_id
    present = {d["run_id"] for d in out}
    for run_id in runs["run_id"].astype(str):
        if run_id not in present:
            out.append(
                {
                    "run_id": run_id,
                    "tc_id": None,
                    "tal_s": None,
                    "required_min_tal_s": r2(cfg.tal_min_s),
                    "required_max_tal_s": r2(cfg.tal_max_s),
                    "status": "non-compliant",
                }
            )

    out = sorted(out, key=lambda d: d["run_id"])
    return out


def compute_q03(cfg: HandbookCfg, runs: pd.DataFrame, tc: pd.DataFrame) -> Dict[str, Any]:
    liquidus_by_run = runs.set_index("run_id")["solder_liquidus_c"].to_dict()

    by_run: Dict[str, Dict[str, Any]] = {}
    failing: List[str] = []

    for run_id, df_run in tc.groupby("run_id", sort=False):
        thr = liquidus_by_run.get(run_id)
        required_min_peak = None
        if thr is not None and not (isinstance(thr, float) and math.isnan(thr)):
            required_min_peak = float(thr) + cfg.peak_margin_c

        per_tc: List[Tuple[str, float]] = []
        for tc_id, df_tc in df_run.groupby("tc_id", sort=False):
            peak = df_tc["temp_c"].max()
            if peak is None or (isinstance(peak, float) and math.isnan(peak)):
                continue
            per_tc.append((str(tc_id), float(peak)))

        tc_min, min_peak = _pick_min_metric(per_tc)

        is_fail = False
        if min_peak is None:
            is_fail = True
        elif required_min_peak is None:
            is_fail = True
        elif min_peak < required_min_peak:
            is_fail = True

        if is_fail:
            failing.append(str(run_id))

        by_run[str(run_id)] = {
            "tc_id": tc_min,
            "peak_temp_c": r2(min_peak),
            "required_min_peak_c": r2(required_min_peak),
        }

    # Ensure coverage for all MES run_ids
    for run_id in runs["run_id"].astype(str):
        if run_id not in by_run:
            thr = liquidus_by_run.get(run_id)
            req = None
            if thr is not None and not (isinstance(thr, float) and math.isnan(thr)):
                req = float(thr) + cfg.peak_margin_c
            by_run[run_id] = {
                "tc_id": None,
                "peak_temp_c": None,
                "required_min_peak_c": r2(req),
            }
            failing.append(run_id)

    failing = sorted(set(failing))
    by_run_sorted = {k: by_run[k] for k in sorted(by_run.keys())}

    return {
        "failing_runs": failing,
        "min_peak_by_run": by_run_sorted,
    }


def compute_q04(runs: pd.DataFrame) -> List[Dict[str, Any]]:
    """Conveyor feasibility check.

    Source: Section II - Equipment Selection, page 12 (PDF page 14 in this file)

    Handbook formula:
      LINE SPEED (MINIMUM) = BOARDS PER MINUTE × LENGTH PER BOARD / LOAD FACTOR

    We interpret feasibility as: actual conveyor speed must be >= required minimum
    speed to prevent onload jams / bottlenecks.
    """

    out: List[Dict[str, Any]] = []
    for _, r in runs.iterrows():
        run_id = str(r["run_id"])
        bpn = r.get("boards_per_min")
        length_cm = r.get("board_length_cm")
        load_factor = r.get("loading_factor")
        actual = r.get("conveyor_speed_cm_min")

        required = None
        if pd.notna(bpn) and pd.notna(length_cm) and pd.notna(load_factor) and float(load_factor) != 0.0:
            required = (float(bpn) * float(length_cm)) / float(load_factor)

        meets = bool((required is not None) and pd.notna(actual) and (float(actual) >= float(required)))

        out.append(
            {
                "run_id": run_id,
                "required_min_speed_cm_min": r2(required),
                "actual_speed_cm_min": r2(actual),
                "meets": meets,
            }
        )

    out = sorted(out, key=lambda d: d["run_id"])
    return out


def compute_q05(runs: pd.DataFrame, defects: pd.DataFrame) -> List[Dict[str, Any]]:
    """Best-run selection per board family using quality and efficiency.

    Quality: maximize first-pass yield percentage (fp_yield_pct) from SUMMARY rows.
    Efficiency: maximize throughput (boards_per_min); tie-breaker minimize downtime_s.
    """

    summary = defects[defects["inspection_stage"].astype(str) == "SUMMARY"].copy()
    summary["run_id"] = summary["run_id"].astype(str)
    yield_by_run = summary.set_index("run_id")["fp_yield_pct"].to_dict()

    # Use MES as the authoritative run list and family grouping.
    runs2 = runs.copy()
    runs2["run_id"] = runs2["run_id"].astype(str)
    runs2["board_family"] = runs2["board_family"].astype(str)

    out: List[Dict[str, Any]] = []
    for fam, df_fam in runs2.groupby("board_family", sort=False):
        run_ids = sorted(df_fam["run_id"].astype(str).tolist())

        def sort_key(run_id: str) -> Tuple[float, float, float, str]:
            rrow = df_fam[df_fam["run_id"].astype(str) == run_id].iloc[0]
            y = yield_by_run.get(run_id)
            yv = float(y) if y is not None and not (isinstance(y, float) and math.isnan(y)) else float("-inf")
            bpn = rrow.get("boards_per_min")
            bpnv = float(bpn) if pd.notna(bpn) else float("-inf")
            downtime = rrow.get("downtime_s")
            dsv = float(downtime) if pd.notna(downtime) else float("inf")
            # Sort descending yield, descending throughput, ascending downtime, ascending run_id
            return (-yv, -bpnv, dsv, run_id)

        best_run_id = sorted(run_ids, key=sort_key)[0] if run_ids else None
        runner_ups = [rid for rid in run_ids if rid != best_run_id]

        out.append(
            {
                "board_family": str(fam),
                "best_run_id": best_run_id,
                "runner_up_run_ids": runner_ups,
            }
        )

    out = sorted(out, key=lambda d: d["board_family"])
    return out


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=False)
        f.write("\n")


def main() -> None:
    cfg = load_handbook_cfg(DATA_DIR / "handbook.pdf")

    runs = pd.read_csv(DATA_DIR / "mes_log.csv")
    tc = pd.read_csv(DATA_DIR / "thermocouples.csv")
    defects = pd.read_csv(DATA_DIR / "test_defects.csv")

    runs["run_id"] = runs["run_id"].astype(str)
    tc["run_id"] = tc["run_id"].astype(str)
    tc["tc_id"] = tc["tc_id"].astype(str)

    runs = runs.sort_values(["run_id"], kind="mergesort")
    tc = tc.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")

    q01 = compute_q01(cfg, runs, tc)
    q02 = compute_q02(cfg, runs, tc)
    q03 = compute_q03(cfg, runs, tc)
    q04 = compute_q04(runs)
    q05 = compute_q05(runs, defects)

    write_json(OUT_DIR / "q01.json", q01)
    write_json(OUT_DIR / "q02.json", q02)
    write_json(OUT_DIR / "q03.json", q03)
    write_json(OUT_DIR / "q04.json", q04)
    write_json(OUT_DIR / "q05.json", q05)

    # Required post-write parse validation
    required = [OUT_DIR / f"q0{i}.json" for i in range(1, 6)]
    for p in required:
        if not p.is_file() or p.stat().st_size <= 0:
            raise RuntimeError(f"Missing output file: {p}")
        with p.open("r", encoding="utf-8") as f:
            json.load(f)

    # Coverage checks per task contract
    mes_run_ids = sorted(runs["run_id"].astype(str).unique())

    assert set(q01["max_ramp_by_run"].keys()) == set(mes_run_ids)

    q02_run_ids = [d["run_id"] for d in q02]
    assert set(q02_run_ids) >= set(mes_run_ids)
    assert q02_run_ids == sorted(q02_run_ids)

    assert "failing_runs" in q03 and "min_peak_by_run" in q03
    assert set(q03["min_peak_by_run"].keys()) == set(mes_run_ids)

    q04_run_ids = [d["run_id"] for d in q04]
    assert q04_run_ids == sorted(q04_run_ids)
    assert set(q04_run_ids) == set(mes_run_ids)

    # Q05: exactly one record per board_family, with run ownership constraints
    fams = sorted(runs["board_family"].astype(str).unique())
    assert [d["board_family"] for d in q05] == fams
    fam_to_runs = runs.groupby("board_family")["run_id"].apply(lambda s: set(map(str, s))).to_dict()
    for rec in q05:
        fam = rec["board_family"]
        best = rec["best_run_id"]
        assert best in fam_to_runs[fam]
        assert rec["runner_up_run_ids"] == sorted(rec["runner_up_run_ids"])
        assert set(rec["runner_up_run_ids"]).issubset(fam_to_runs[fam])
        assert best not in rec["runner_up_run_ids"]


if __name__ == "__main__":
    main()
