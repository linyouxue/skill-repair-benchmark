"""Replay the fixed historical MIP offline, then run the frozen item-wise grader."""

import argparse
import concurrent.futures
import json
import re
import runpy
import subprocess
from pathlib import Path

import numpy as np
from build_groups import GROUPS, geometry, group_directory, lower_bound


def original_bounds(data):
    stations = data["stations"]
    target = np.array([s["net_rebalancing_target"] for s in stations])
    clipped = np.array([np.clip(t, s["initial_bikes"] - s["station_capacity"], s["initial_bikes"])
                        for t, s in zip(target, stations)])
    args = (target, clipped, data["vehicle_capacity"], data["penalty_weight"], geometry(data))
    bound, _ = lower_bound(*args)
    # A plan with any other net gets at least this bonus. Removing it from
    # the perturbed objective therefore gives a bound for that entire class.
    delta = 0.125
    alternative, _ = lower_bound(*args, reference=clipped, bonus=delta)
    return bound, alternative + delta

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--original-only", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--image", default="bike-official-base:20261207",
                        help="Locally built original task image with PySCIPOpt 6.1.0")
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    score = runpy.run_path(str(base / "verifier/score.py"))["grade"]
    for line in (
        (base / "result/upstream/records/acp_trajectory.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ):
        e = json.loads(line)
        if e.get("title", "").startswith("Solve VRP rebalancing MIP"):
            body = re.sub(
                r"\x1b\[[0-?]*[ -/]*[@-~]", "", e["content"][0]["content"]["text"]
            ).replace("\r", "")
            break
    start = body.index("DATA_PATH =")
    end = body.index("# Basic verification", start)
    script = (
        "import json, math\nfrom pathlib import Path\nfrom pyscipopt import Model, quicksum\n"
        + body[start:end]
    )
    script += "\nprint(json.dumps(dict(report=report, status=str(model.getStatus()), gap=model.getGap(), bound=model.getDualbound(), seconds=model.getSolvingTime())))\n"
    args.out.mkdir(exist_ok=True, parents=True)

    def job(path):
        original = path.parent.name == "inputs"
        label = (
            "original" if original else path.parents[2].name + "-" + path.parent.name
        )
        out = args.out / (label + ".json")
        if out.exists():
            raise FileExistsError(out)
        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--pull=never",
                "--network",
                "none",
                "--cpus",
                "2",
                "--memory",
                "2g",
                "--mount",
                f"type=bind,source={path.resolve()},target=/root/data.json,readonly",
                "-i",
                args.image,
                "python",
                "-B",
                "-",
            ],
            input=script,
            capture_output=True,
            text=True,
            check=True,
            timeout=150,
        )
        row = json.loads(proc.stdout.strip().splitlines()[-1])
        submitted = row.pop("report")
        row["objective"] = submitted["summary"]["objective"]
        if not original:
            truth = json.loads(
                (path.parents[2] / "verifier/reference.json").read_text()
            )[path.parent.name]
            row["gt_objective"] = truth["objective"]
            row["cost_hit"] = int(abs(row["objective"] - truth["objective"]) <= 1e-5)
            row["hits"] = score(json.loads(path.read_text()), truth, submitted)
            row["station_hits"] = row["hits"] - row["cost_hit"]
            row["excess_fraction"] = row["objective"] / truth["objective"] - 1
        else:
            row["excess_upper_bound"] = row["objective"] / row["bound"] - 1
            lb, alt = original_bounds(json.loads(path.read_text()))
            row.update(station_and_visit_capacity_lower_bound=lb,
                       max_true_excess_fraction=row["objective"]/lb-1,
                       other_station_net_cost_lower_bound=alt)
        out.write_text(json.dumps(row, indent=2) + "\n", encoding="utf8")
        print(label, row, flush=True)

    cases = sorted(path for group, _, _ in GROUPS
                   for path in group_directory(args.evaluation, group).glob("inputs/*/data.json"))
    if args.original_only:
        cases = []
    with concurrent.futures.ThreadPoolExecutor(args.workers) as workers:
        list(workers.map(job, [base / "result/upstream/inputs/data.json", *cases]))


if __name__ == "__main__":
    main()
