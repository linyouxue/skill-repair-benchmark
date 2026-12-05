"""Generate paired synthetic profiles and grade the observations with SkillsBench rules."""
import json
import random
import runpy
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "environment/data"
SEED = 20261205
END_S = 360
LOCATIONS = ("largest_mass", "smallest_mass", "board_edge", "center_BGA",
             "connector_shield", "near_heatsink", "under_inductor", "edge_connector",
             "bottom_center", "power_pad", "board_corner", "near_crystal")
SPLITS = ((8, False), (12, False), (8, True), (12, True))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def generate_profiles(runs):
    """Generate each curve once on the dense grid and mark its baseline observations."""
    base_times = np.arange(0, END_S, 9)
    # Insert a reading four seconds into alternating nine-second intervals.
    time = np.sort(np.concatenate([base_times, base_times[::2] + 4]))
    batches = []
    for run in runs.sort_values("run_id").itertuples():
        rng = random.Random(f"{SEED}/{run.run_id}")
        preheat_start = rng.uniform(47, 60)
        ramp = rng.uniform(1.35, 2.45)
        peak_at = rng.uniform(204, 222)
        dwell = rng.uniform(24, 78)
        liquidus = run.solder_liquidus_c
        zones = int(run.oven_model.split("Z")[0])
        table = pd.DataFrame({"run_id": run.run_id, "machine_id": run.machine_id,
                              "board_id": run.board_id, "time_s": time, "baseline": np.isin(time, base_times),
                              "zone_id": np.minimum(zones, 1 + time * zones // END_S)})
        for n, location in enumerate(LOCATIONS, 1):
            probe = random.Random(f"{SEED}/{run.run_id}/TC{n}")
            start = preheat_start + probe.uniform(-4, 4)
            fast_slope = ramp + probe.uniform(-0.30, 0.30)
            fast_width = probe.uniform(5.8, 10.5)
            center = peak_at + probe.uniform(-3, 3)
            half = (dwell + probe.uniform(-8, 8)) / 2
            up, down = center-half, center+half
            # Knots span preheat, soak, reflow, and cooling. No oracle fields are exported.
            knots = [0, start, start+12, start+12+fast_width, start+47,
                     150, up-9, up+5, center, down-5, down+8, 303, END_S]
            temperatures = [run.ambient_c, 96, 112, 112+fast_width*fast_slope, 153,
                            liquidus-18, liquidus-10, liquidus+5,
                            liquidus+probe.uniform(16, 28), liquidus+7, liquidus-8,
                            103+probe.uniform(-4, 4), 49+probe.uniform(-4, 4)]
            assert all(a < b for a,b in zip(knots, knots[1:]))
            batches.append(table.assign(tc_id=f"TC{n}", tc_location=location,
                                        temp_c=np.interp(time, knots, temperatures).round(2)))
    return pd.concat(batches, ignore_index=True)


def reference(frame, runs, upstream):
    answer = {}
    for rid, liquidus in zip(runs.run_id, runs.solder_liquidus_c):
        subset = frame.loc[frame.run_id == rid]
        probe, ramp = upstream["max_preheat_ramp_for_run"](subset, rid)
        tal_probe, tal = upstream["min_tal_for_run"](subset, rid, liquidus)
        answer[rid] = {"ramp_probe": probe, "ramp": ramp, "violation": ramp > 2.0,
                       "tal_probe": tal_probe, "tal": tal,
                       "status": "compliant" if 30 <= tal <= 60 else "non-compliant"}
    return answer


def main():
    runs = pd.read_csv(DATA / "mes_log.csv")
    base = generate_profiles(runs)
    upstream = runpy.run_path(str(ROOT / "source/upstream/verifier/test_outputs.py"))
    groups = {}
    answers = []
    columns = pd.read_csv(DATA / "thermocouples.csv", nrows=0).columns
    for i, (count, dense) in enumerate(SPLITS):
        split = f"group_{i:02}"
        path = ROOT / "evaluation" / split
        probes = [f"TC{n}" for n in range(1, count+1)]
        frame = base.loc[base.tc_id.isin(probes) & (dense | base.baseline), columns]
        samples = 60 if dense else 40
        assert len(frame) == len(runs) * count * samples
        csv_path = path / "inputs/thermocouples.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(csv_path, index=False, lineterminator="\n")
        public = pd.read_csv(csv_path)
        ref = reference(public, runs, upstream)
        write_json(path / "verifier/reference.json", ref)
        answers.append(ref)
        groups[split] = {"probes": count, "sampling": "dense" if dense else "baseline",
                         "format": "upstream_long", "batches": len(ref),
                         "samples_per_probe": samples,
                         "csv_data_rows": len(public), "items": len(ref)*6}
    changed = {}
    for left, right in ((0, 1), (0, 2), (1, 3), (2, 3)):
        changed[f"group_{left:02}_vs_group_{right:02}"] = {
            k: sum(row[k] != answers[right][rid][k] for rid, row in answers[left].items())
            for k in next(iter(answers[left].values()))}
    write_json(ROOT / "evaluation/manifest.json", {"source_task": "manufacturing-equipment-maintenance",
               "upstream_commit": "b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af",
               "curve_source": "synthetic, using original batch metadata and liquidus thresholds",
               "sampling_rule": "All batches use 0,9,...,351 s. Dense adds 4,22,...,346 s to the same base times.",
               "seed": SEED, "window_s_half_open": [0, END_S], "groups": groups, "changed_fields": changed})
    print(groups, changed)


if __name__ == "__main__":
    main()
