#!/usr/bin/env python3
"""Self-test for the repair and validation scripts of this skill.

Builds a tiny, self-contained synthetic instance in a temporary directory, runs
the repair, validates the result, and then checks that the validator rejects a
hand-made bad schedule (an operation moved before its baseline start).

The instance below is deliberately unrelated to any particular benchmark case: it
only exercises the contract (right shift, downtime for every operation, freeze on
completed work, budgets, makespan guard, local minimal placement).

Usage:
    python selftest.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import repair_fjsp  # noqa: E402
import validate_schedule  # noqa: E402

INSTANCE = """2 2
2
1 0 2
2 0 2 1 3
2
1 1 2
1 1 2
"""

DOWNTIME = """machine,start,end,reason
0,2,5,maintenance
"""

POLICY = {
    "freeze": {"enabled": True, "freeze_until": 2, "lock_fields": ["machine", "start", "end"]},
    "change_budget": {"max_machine_changes": 1, "max_total_start_shift_L1": 10},
    "guards": {"max_makespan_ratio": 2.5},
}

BASELINE = {
    "status": "FEASIBLE_BASELINE",
    "makespan": 4,
    "schedule": [
        {"job": 0, "op": 0, "machine": 0, "start": 0, "end": 2, "dur": 2},
        {"job": 1, "op": 0, "machine": 1, "start": 0, "end": 2, "dur": 2},
        {"job": 0, "op": 1, "machine": 0, "start": 2, "end": 4, "dur": 2},
        {"job": 1, "op": 1, "machine": 1, "start": 2, "end": 4, "dur": 2},
    ],
}

METRICS = {
    "case_id": "selftest",
    "baseline": {"makespan": 4, "downtime_violations": 1},
    "thresholds": {"max_downtime_violations": 0},
}


def write_inputs(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "instance.txt"), "w") as f:
        f.write(INSTANCE)
    with open(os.path.join(data_dir, "downtime.csv"), "w") as f:
        f.write(DOWNTIME)
    with open(os.path.join(data_dir, "policy.json"), "w") as f:
        json.dump(POLICY, f, indent=2)
    with open(os.path.join(data_dir, "baseline_solution.json"), "w") as f:
        json.dump(BASELINE, f, indent=2)
    with open(os.path.join(data_dir, "baseline_metrics.json"), "w") as f:
        json.dump(METRICS, f, indent=2)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = os.path.join(tmp, "data")
        out_dir = os.path.join(tmp, "out")
        write_inputs(data_dir)

        rc = repair_fjsp.main(["--data", data_dir, "--out", out_dir])
        assert rc == 0, "repair reported failure (exit %d)" % rc

        solution_path = os.path.join(out_dir, "solution.json")
        csv_path = os.path.join(out_dir, "schedule.csv")
        rc = validate_schedule.main(
            ["--data", data_dir, "--solution", solution_path, "--csv", csv_path]
        )
        assert rc == 0, "validator rejected the repaired schedule"

        with open(solution_path) as f:
            sol = json.load(f)
        base = {(r["job"], r["op"]): r for r in BASELINE["schedule"]}
        rows = {(r["job"], r["op"]): r for r in sol["schedule"]}
        assert len(rows) == len(base) == 4
        for k, r in rows.items():
            assert r["start"] >= base[k]["start"], "operation %s moved left" % (k,)
            assert r["end"] - r["start"] == r["dur"]
        assert sol["makespan"] == max(r["end"] for r in rows.values())
        # The repair must clear the baseline's downtime violation.
        assert all(
            not (r["start"] < 5 and 2 < r["end"])
            for r in rows.values()
            if r["machine"] == 0
        ), "downtime window [2,5) on machine 0 is still violated"

        # And the validator must reject a schedule that moves work to the left.
        bad = json.loads(json.dumps(sol))
        for r in bad["schedule"]:
            if (r["job"], r["op"]) == (1, 1):
                r["start"] = 1
                r["end"] = 3
        bad_path = os.path.join(out_dir, "bad_solution.json")
        with open(bad_path, "w") as f:
            json.dump(bad, f)
        rc = validate_schedule.main(
            ["--data", data_dir, "--solution", bad_path, "--csv", csv_path]
        )
        assert rc != 0, "validator accepted a left-shifted schedule"

    print("selftest OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
