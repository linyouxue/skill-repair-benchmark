"""Replay all solution certificates, check date pairing, and measure changes to the GT."""
import argparse
import csv
import json
import runpy
from pathlib import Path

from build_groups import GROUPS, INITIAL_BIKES, PENALTY, STATION_CAPACITY, networks

ROOT = Path(__file__).resolve().parents[1]
SCORE = runpy.run_path(str(ROOT/"evaluation/score.py"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def submission(data, witness):
    vehicles = []
    for i, truck in enumerate(witness, 1):
        actions = []
        load_after = truck["start_load"]
        for sid, delta in truck["stops"]:
            load_after += delta
            actions.append({"station_id": sid, "bikes_picked_up": max(0, delta),
                            "bikes_dropped_off": max(0, -delta), "load_after_stop": load_after})
        vehicles.append({"vehicle_id": i, "start_load": truck["start_load"], "end_load": load_after,
                         "route": ["depot_start", *[x["station_id"] for x in actions], "depot_end"],
                         "stops": actions})
    stations, summary = SCORE["replay"](data, vehicles)
    return {"vehicles": vehicles, "summary": summary,
            "stations": [dict(station_id=sid, **row) for sid, row in stations.items()]}


def validate(evaluation, chicago_source):
    bases = networks(chicago_source)
    manifest = load(evaluation/"manifest.json")
    dates = manifest["dates_in_case_order"]
    assert dates and len(set(dates)) == len(dates)
    case_ids = {f"case_{i:02}" for i in range(1, len(dates) + 1)}
    station_count = len(bases["nyc"]["stations"])
    counts = {}
    for region, path in (("nyc", ROOT/"source/trip_counts.csv"), ("chicago", chicago_source/"divvy_trip_counts.csv")):
        with path.open(newline="", encoding="utf-8") as stream:
            counts[region] = {(r["date"], r["window"], int(r["station_id"])): int(r["arrivals"])-int(r["departures"])
                              for r in csv.DictReader(stream)}
    result = {"groups": {}, "time_window_changes": {}}
    refs = {}
    assert set(manifest["groups"]) == {group for group, _, _ in GROUPS}
    for group, region, window in GROUPS:
        params = manifest["groups"][group]
        assert (params["region"], params["window"], params["penalty_weight"]) == (region, window, PENALTY)
        folder = evaluation/group
        gt = refs[group] = load(folder/"verifier/reference.json")
        assert params["cases"] == len(dates) and params["stations_per_case"] == station_count
        assert set(gt) == case_ids == {path.name for path in (folder/"inputs").iterdir()}
        hits = 0
        for i, day in enumerate(dates, 1):
            case = f"case_{i:02}"
            data = load(folder/"inputs"/case/"data.json")
            truth = gt[case]
            base = bases[region]
            expected = dict(base, stations=[
                dict(s, net_rebalancing_target=counts[region].get((day, window, s["id"]), 0))
                for s in base["stations"]
            ])
            assert data == expected and truth["other_net_gap_lower_bound"] > 1e-5
            assert data["vehicle_count"] == 2 and data["vehicle_capacity"] == 25
            assert all(s["initial_bikes"] == INITIAL_BIKES and s["station_capacity"] == STATION_CAPACITY
                       for s in data["stations"])
            sol = submission(data, truth["witness"])
            assert SCORE["grade"](data, truth, sol) == 16
            hits += 16
            # An equally optimal feasible route can run in reverse with adjusted start load.
            reverse = []
            for truck in truth["witness"]:
                stops = truck["stops"][::-1]
                loads = [0]
                for _, delta in stops:
                    loads.append(loads[-1] + delta)
                reverse.append({"stops": stops, "start_load": -min(loads)})
            assert SCORE["grade"](data, truth, submission(data, reverse)) == 16
            sol["stations"][0]["net_bike_change"] += 1
            assert SCORE["grade"](data, truth, sol) == 15
            sol["summary"]["objective"] += 10
            assert SCORE["grade"](data, truth, sol) == 14
            sol["vehicles"][0]["stops"][0]["load_after_stop"] += 1
            assert SCORE["grade"](data, truth, sol) == 0
            assert SCORE["grade"](data, truth, None) == 0
        assert hits == params["items"]
        result["groups"][group] = {"validated_items": hits, "cases": len(gt),
           "min_alternative_net_cost_gap": min(v["other_net_gap_lower_bound"] for v in gt.values())}
    for left,right in (("group_00","group_01"), ("group_02","group_03")):
        station_changes, objective_changes = [], 0
        for case, row in refs[left].items():
            other = refs[right][case]
            station_changes.append(sum(v != other["net"][s] for s,v in row["net"].items()))
            objective_changes += abs(row["objective"] - other["objective"]) > 1e-5
        result["time_window_changes"][left + "_vs_" + right] = {
            "cases_with_net_change": sum(x>0 for x in station_changes),
            f"station_items_changed_of_{len(dates) * station_count}": sum(station_changes),
            f"objectives_changed_of_{len(dates)}": objective_changes}
    (evaluation/"validation.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", type=Path, default=ROOT/"evaluation")
    parser.add_argument("--chicago-source", type=Path, default=ROOT/"source")
    args = parser.parse_args()
    validate(args.evaluation, args.chicago_source)
