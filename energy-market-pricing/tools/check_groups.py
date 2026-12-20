"""Audit all four groups and the train alias and test each packaged verifier against controlled submissions."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

from flex import make, bill
from joint import read
from snapshots import ROOT, SPLITS, TARGETS

sys.path.insert(0, str(ROOT / "evaluation"))
from prepare_task import prepare

CASES = ("base_case", "counterfactual")


def check_scoring(task, answers, docker):
    reference = read(task / "verifier/reference.json")
    rows = {
        case: {
            "lmp_by_bus": [
                {"bus": int(bus), "lmp_dollars_per_MWh": price}
                for bus, price in reversed(reference[case].items())
            ]
        }
        for case in CASES
    }
    path = answers / "report.json"

    def expect(value, hits):
        if value is not None:
            path.write_text(json.dumps(value), encoding="utf-8")
        raw = subprocess.check_output(
            [
                sys.executable,
                "-B",
                task / "verifier/score.py",
                "--reference",
                task / "verifier/reference.json",
                "--answers",
                answers,
            ]
        )
        assert json.loads(raw) == {"correct": hits, "total": 5738, "accuracy": hits / 5738}

    expect(None, 0)
    expect({}, 0)
    expect({CASES[0]: rows[CASES[0]]}, 2869)
    expect(rows, 5738)
    if docker:
        logs = answers.parent / "logs"
        logs.mkdir()
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "-v",
                f"{task / 'verifier'}:/verifier:ro",
                "-v",
                f"{answers}:/app/output:ro",
                "-v",
                f"{logs}:/logs/verifier",
                "python:3.12-slim",
                "bash",
                "/verifier/test.sh",
            ],
            check=True,
        )
        assert read(logs / "accuracy.json")["correct"] == 5738
        assert float((logs / "reward.txt").read_text()) == 1
    expect({CASES[1]: rows[CASES[1]]}, 2869)
    base = rows[CASES[0]]["lmp_by_bus"]
    row = base.pop()
    expect(rows, 5737)
    base.append(row)
    prev = row["lmp_dollars_per_MWh"]
    row["lmp_dollars_per_MWh"] = None
    expect(rows, 5737)
    row["lmp_dollars_per_MWh"] = prev
    base[0]["bus"] = float(base[0]["bus"])
    expect(rows, 5738)
    base.append(base[0])
    expect(rows, 5737)
    base.pop()
    base[0]["lmp_dollars_per_MWh"] = round(base[0]["lmp_dollars_per_MWh"] + 0.01, 8)
    expect(rows, 5738)
    base[0]["lmp_dollars_per_MWh"] = round(base[0]["lmp_dollars_per_MWh"] + 0.00000001, 8)
    expect(rows, 5737)


def audit(data, record):
    """Check the accepted plan directly against the published time and fuel rules."""
    options = data["startup_pool"]["station"]["modes"]
    profiles = record["selected_profiles"]
    starts = [0, 0, 0]
    consumed = 0
    assert [bill(data, q) for q in (0, 5, 6, 9, 10, 14)] == [0, 0, 50, 200, 350, 950]
    try:
        bill(data, 15)
    except ValueError:
        pass
    else:
        raise AssertionError("fuel limit not enforced")
    for u in data["commitment"]["units"]:
        s = profiles[u["source_id"]]
        assert s in ("000", "100", "001", "110", "011", "111")
        if s == "000":
            continue
        a = s.index("1")
        starts[a] += 1
        hours = sum(dt for flag, dt in zip(s, data["horizon"]["hours"]) if flag == "1")
        assert hours >= u["minimum_run_hours"]
        consumed += u["fuel_lots"] + (u["delayed_start_lots"] if a else 0)
    on = [opt for opt in options if profiles[opt["name"]] != "000"]
    assert len(on) <= 1
    if on:
        award = on[0]
        assert profiles[award["name"]] == "010" and award["name"] == record["station_mode"]
        consumed += award["fuel_lots"]
        starts[1] += 1
        for key in ("physical_station_mw", "pricing_station_mw"):
            assert award["min_mw"] - 1e-5 <= record[key] <= award["max_mw"] + 1e-5
    else:
        assert record["station_mode"] == "off" and abs(record["pricing_station_mw"]) < 1e-5
    assert max(starts) <= 3 and consumed == record["fuel_lots"]
    assert record["pool_payment_usd"] == sum(([0] * 5 + [50] * 4 + [150] * 5)[:consumed])


def check(docker):
    folder = ROOT / "evaluation"
    manifest = read(folder / "manifest.json")
    pairs = {}
    assert list(manifest["groups"]) == [f"group_{i:02d}" for i in range(4)]
    skills = ROOT / "environment/skills"
    template = None
    total = 0
    with TemporaryDirectory() as temp:
        work = Path(temp)
        prepare("train", work / "train")
        for file in [
            "task.md",
            "environment/network.json",
            "verifier/test.sh",
            "verifier/score.py",
            "verifier/reference.json",
        ]:
            assert (work / "train" / file).read_bytes() == (ROOT / file).read_bytes()
        for i in range(4):
            group = f"group_{i:02d}"
            spec = manifest["groups"][group]
            task = work / group / "task"
            prepare(group, task)
            if i == 0:
                assert read(task / "EXPORT.json")["split"] == "train"
                for p in task.rglob("*"):
                    if p.is_file():
                        assert p.read_bytes() == (work / "train" / p.relative_to(task)).read_bytes()
            else:
                assert read(task / "EXPORT.json")["split"] == group
            answers = work / group / "answers"
            answers.mkdir()
            check_scoring(task, answers, docker)
            env = task / "environment"
            assert not list(env.rglob("reference.json")) and len(list(env.rglob("SKILL.md"))) == 4
            assert (task / "verifier/score.py").read_bytes() == (
                ROOT / "verifier/score.py"
            ).read_bytes()
            x = read(env / "network.json")
            assert x == make(i)
            assert (spec["snapshot"], spec["load_multiplier"]) == SPLITS[i]
            assert spec["target_line"] == list(TARGETS[spec["snapshot"]])
            assert spec["rating_multiplier"] == 1.2 and spec["items"] == 5738
            assert spec["single_outages"] == x["security"]["single_outages"]
            assert len(x["branch"]) == 4582 and len(x["security"]["single_outages"]) == 3
            assert set(p.name for p in (task / "verifier").iterdir()) == {
                "score.py",
                "test.sh",
                "reference.json",
            }
            assert {p.relative_to(env).as_posix() for p in env.rglob("*") if p.is_file()} == (
                {"Dockerfile", "docker-compose.yaml", "Verifier.Dockerfile", "network.json"}
                | {
                    p.relative_to(skills.parent).as_posix()
                    for p in skills.rglob("*")
                    if p.is_file()
                }
            )
            for p in skills.rglob("*"):
                if p.is_file():
                    assert p.read_bytes() == (env / p.relative_to(skills.parent)).read_bytes()
            assert (env / "network.json").read_bytes() == (
                folder / group / "inputs/network.json"
            ).read_bytes()
            assert (task / "verifier/reference.json").read_bytes() == (
                folder / group / "verifier/reference.json"
            ).read_bytes()
            assert len(x["gen"]) == 510 and len(x["commitment"]["units"]) == 12
            assert spec["reuse_plan_counterfactual_hits"] < 2869
            assert spec["control_hits"]["conventional_pricing"] < 5738
            a, b = spec["target_line"]
            prompt = (task / "task.md").read_text(encoding="utf8")
            assert f"bus {a} to bus {b}" in prompt and "Physical dispatch" in prompt
            assert "service: verifier" in prompt and "5,738" in prompt
            assert "Physical commitment" in prompt and "Shared startup fuel" in prompt
            assert "delayed_start_lots" in prompt and "avoidable fuel cost" in prompt
            assert (folder / "public_rules.md").read_text(encoding="utf8") in prompt
            normalized = prompt.replace(f"bus {a} to bus {b}", "target line")
            if template is None:
                template = normalized
            assert normalized == template
            assert abs(sum(row[2] for row in x["bus"]) - spec["net_load_mw"]) < 1e-6
            assert spec["net_load_mw"] == [139769.6929, 147011.6459][i % 2]
            for u in x["commitment"]["units"]:
                j = u["gen_row"] - 1
                assert u["bus"] == x["gen"][j][0]
                assert u["online_min_mw"] <= min(u["startup_max_mw"], u["shutdown_max_mw"])
            assert x["startup_pool"]["station"]["bus"] == spec["station_bus"]
            assert spec["station_bus"] in spec["target_line"]
            assert len(x["startup_pool"]["station"]["modes"]) == 3
            for row in x["bus"]:
                row[2] = 0
            assert pairs.setdefault(spec["snapshot"], (x, a, b)) == (x, a, b)
            ids = {str(int(row[0])) for row in x["bus"]}
            gt = read(task / "verifier/reference.json")
            proof = read(folder / group / "verifier/uniqueness.json")
            assert len(ids) == 2869 and set(proof) == set(gt) == {"base_case", "counterfactual"}
            for k, q in gt.items():
                p = proof[k]
                assert set(q) == ids and len(p["selected_profiles"]) == 15
                audit(x, p)
                assert (p["station_mode"] == "off") == (k == "counterfactual")
                assert (
                    p["dispatch_fixed_schedule_error_usd"] < 0.005
                    and p["second_formulation_cost_difference_usd"] < 0.001
                )
                assert p["rank"] == 34428 and p["pivot_product_mod_prime"]
                assert p["minimum_schedule_gap_usd"] > 0.05 and p["dispatch_mip_gap"] < 1e-8
                assert p["max_price_error_usd_mwh"] < 0.0001
                m = p["marginal_check"]
                assert max(abs(q[str(m["bus"])] - v) for v in m["slopes_usd_mwh"]) < 0.01
                total += len(q)
                assert abs(p["target_limit_mw"] - spec["target_ratings_mw"][CASES.index(k)]) < 1e-6
            assert (
                sum(abs(p - gt[CASES[1]][b]) > 0.01 for b, p in gt[CASES[0]].items())
                == spec["changed_bus_prices_above_0.01"]
            )
            print(
                group,
                "5738/5738. Boundary, duplicate, invalid, missing, one-case and empty tests passed.",
                flush=True,
            )
        assert set(pairs) == {"A", "B"} and total == 22952
        print(f"Training and three generalization splits verified. Total {total} prices.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable checks.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--docker",
        action="store_true",
        help="Also run each exported test.sh in an isolated container.",
    )
    check(parser.parse_args().docker)
