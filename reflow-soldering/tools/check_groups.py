"""Independently recompute Q1/Q2 with the public tables, then test field-level scoring."""
import csv
import json
import runpy
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRADE = runpy.run_path(str(ROOT/"verifier/score.py"))["grade"]


def rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        yield from csv.DictReader(stream)


def calculate(path, thresholds):
    probes = defaultdict(list)
    for row in rows(path):
        probes[row["run_id"], row["tc_id"]].append((int(row["time_s"]), Decimal(row["temp_c"])))
    slopes, times = defaultdict(list), defaultdict(list)
    for (rid, probe), points in probes.items():
        points.sort()
        eligible, total = [], Decimal(0)
        threshold = thresholds[rid]
        for (a,x), (b,y) in zip(points, points[1:]):
            if 100 <= min(x,y) and max(x,y) <= 150:
                eligible.append((y-x)/(b-a))
            if min(x,y) > threshold:
                total += b-a
            elif max(x,y) > threshold:
                total += (b-a) * (max(x,y)-threshold)/abs(x-y)
        if eligible:
            slopes[rid].append((-max(eligible), probe))
        times[rid].append((round(total,2), probe))
    answer = {}
    for rid in thresholds:
        slope, probe = min(slopes[rid])
        tal, tal_probe = min(times[rid])
        ramp = round(-slope, 2)
        answer[rid] = {"ramp_probe": probe, "ramp": float(ramp), "violation": ramp > 2,
                       "tal_probe": tal_probe, "tal": float(tal), "status": "compliant" if 30 <= tal <= 60 else "non-compliant"}
    return answer


def main():
    thresholds = {r["run_id"]: Decimal(r["solder_liquidus_c"]) for r in rows(ROOT/"environment/data/mes_log.csv")}
    evaluation = ROOT/"evaluation"
    manifest = json.loads((evaluation/"manifest.json").read_text(encoding="utf-8"))
    profiles = {}
    header = list(next(rows(ROOT/"environment/data/thermocouples.csv")))
    for i, (count, dense) in enumerate(((8, False), (12, False), (8, True), (12, True))):
        folder = ROOT/"evaluation"/f"group_{i:02}"
        path = folder/"inputs/thermocouples.csv"
        assert list(next(rows(path))) == header
        profiles[i] = {(r["run_id"], r["tc_id"], int(r["time_s"])): tuple(r.values()) for r in rows(path)}
        times = list(range(0,360,9))
        if dense:
            times.extend(range(4,352,18))
        expected_keys = {(rid,f"TC{n}",t) for rid in thresholds for n in range(1,count+1) for t in times}
        assert profiles[i].keys() == expected_keys
        assert len(expected_keys) == (19200, 28800, 28800, 43200)[i]
        assert len(times) == manifest["groups"][folder.name]["samples_per_probe"]
        assert sum(1 for _ in rows(path)) == len(expected_keys) == manifest["groups"][folder.name]["csv_data_rows"]
        ref = json.loads((folder/"verifier/reference.json").read_text(encoding="utf-8"))
        with localcontext() as context:
            context.prec = 50
            context.rounding = ROUND_HALF_EVEN
            independently = calculate(path, thresholds)
        assert ref == independently
        if dense:
            # Guards the tie and midpoint regressions introduced in PR #98.
            assert ref["R0047"]["ramp_probe"] == "TC2"
            assert ref["R0034"]["ramp"] == 2.06
        q1 = {"violating_runs": [rid for rid,s in ref.items() if s["violation"]],
              "max_ramp_by_run": {rid: {"tc_id": r["ramp_probe"], "max_preheat_ramp_c_per_s": r["ramp"]}
                                  for rid,r in ref.items()}}
        q2 = [{"run_id": rid, "tc_id": r["tal_probe"], "tal_s": r["tal"], "status": r["status"]}
              for rid,r in ref.items()]
        assert GRADE(ref,q1,q2) == 360 and GRADE(ref,None,None) == 0
        listed = q1["violating_runs"]
        assert GRADE(ref, dict(q1, violating_runs=listed + [listed[0]]), q2) == 360
        assert GRADE(ref, dict(q1, violating_runs=listed[1:] + ["unknown"]), q2) == 359
        other_ramps = q1["max_ramp_by_run"].copy()
        del other_ramps[listed[0]]
        assert GRADE(ref, dict(q1, max_ramp_by_run=other_ramps), q2) == 358
        assert GRADE(ref, q1, q2 + [q2[0]]) == 357
        q2[0]["tal_s"] += 1
        assert GRADE(ref,q1,q2) == 359
        q2.pop(0)
        assert GRADE(ref,q1,q2) == 357
        print(folder.name, "360 independently verified fields; full/one-error/missing checks passed")
    for i, left in profiles.items():
        for j in range(i+1, 4):
            right = profiles[j]
            assert all(left[k] == right[k] for k in left.keys() & right.keys())
    for small, large in ((0,1),(0,2),(1,3),(2,3)):
        assert profiles[small].keys() < profiles[large].keys()
    assert profiles[1].keys() & profiles[2].keys() == profiles[0].keys()
    print("Original header, nested probes and time grids, row counts and shared observations verified.")


if __name__ == "__main__":
    main()
