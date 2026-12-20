"""Public base cases and the two independently controlled load levels."""

import json
import re
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PGLIB = ROOT / "source/pglib/pglib_opf_case2869_pegase.m"
LOAD_LEVELS = (0.965, 1.015)
SPLITS = tuple((snapshot, level) for snapshot in ("A", "B") for level in LOAD_LEVELS)
TARGETS = {"A": (64, 1501), "B": (2478, 1989)}


def read_snapshots():
    original = json.loads((ROOT / "source/upstream/environment/network.json").read_bytes())
    second = deepcopy(original)
    source = re.sub(r"%[^\n]*", "", PGLIB.read_text(encoding="utf-8"))
    for key in ("bus", "gen", "branch", "gencost"):
        matrix = re.search(r"mpc\." + key + r"\s*=\s*\[(.*?)\];", source, re.S)[1]
        second[key] = [[float(x) for x in row.split()] for row in matrix.split(";") if row.strip()]
    # Both cases use the same 510 distinct linear offer coefficients. Match on offer,
    # not on row number: the public PGLib generator IDs have a different ordering.
    caps = {
        row[5]: cap
        for row, cap in zip(original["gencost"], original["reserve_capacity"], strict=True)
    }
    assert len(caps) == len(second["gen"]) == len(original["gen"]) == 510
    assert set(caps) == {row[5] for row in second["gencost"]}
    second["reserve_capacity"] = [caps[r[5]] for r in second["gencost"]]
    second["name"] = "PGLib-OPF v23.07 case2869_pegase typical operations"
    return {"A": original, "B": second}


def at_load(snapshot, multiplier, common_net_mw):
    data = deepcopy(snapshot)
    scale = common_net_mw / sum(row[2] for row in data["bus"]) * multiplier
    for row in data["bus"]:
        row[2] = round(row[2] * scale, 10)
    return data
