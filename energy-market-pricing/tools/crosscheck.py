"""Cross-check settlement by constructing a single station and a per-lot fuel stack."""

from copy import deepcopy
from explicit_lp import explicit


def verify_price(data, line, expansion, schedule):
    x = deepcopy(data)
    pool = x["startup_pool"]
    station = pool["station"]
    offers = x["commitment"]["units"]
    for item in offers:
        if schedule[item["source_id"]] in ("001", "011", "010"):
            item["fuel_lots"] += item["delayed_start_lots"]
    active = [option for option in station["modes"] if schedule[option["name"]] != "000"]
    assert len(active) <= 1
    if active:
        # A single settled unit, with powers defined directly by the awarded mode.
        selected = active[0]
        assert schedule[selected["name"]] == "010"
        unit = [0.0] * len(x["gen"][0])
        unit[0], unit[8] = station["bus"], selected["max_mw"]
        x["gen"].append(unit)
        x["gencost"].append([2, 0, 0, 3, 0, selected["energy_usd_mwh"], 0])
        x["reserve_capacity"].append(0)
        offers.append(
            dict(
                gen_row=len(x["gen"]),
                source_id=selected["name"],
                minimum_run_hours=0.5,
                online_min_mw=selected["min_mw"],
                fast_start=True,
                startup_max_mw=unit[8],
                shutdown_max_mw=unit[8],
                initial_off_hours=0,
                startup_usd=[selected["start_usd"]],
                delay_hours=[0],
                no_load_usd_per_hour=0,
                fuel_lots=selected["fuel_lots"],
            )
        )
    chosen = {offer["gen_row"] - 1: schedule[offer["source_id"]] for offer in offers}
    stack = [block["usd_per_lot"] for block in pool["blocks"] for _ in range(block["lots"])]
    assert stack == sorted(stack)
    used = sum(o["fuel_lots"] for o in offers if schedule[o["source_id"]] != "000")
    assert 0 <= used <= len(stack)
    for o in offers:
        if o["fast_start"] and schedule[o["source_id"]] != "000":
            premium = sum(stack[used - o["fuel_lots"] : used])
            if o["gen_row"] > len(data["gen"]):
                # Treat the awarded station as a conventional online generator
                # whose hourly marginal offer has already been adjusted.
                energy = selected["max_mw"] * x["horizon"]["hours"][1]
                x["gencost"][-1][5] += (premium + selected["start_usd"]) / energy
                o["fast_start"] = False
                o["startup_usd"] = [0.0]
            else:
                o["startup_usd"] = [v + premium for v in o["startup_usd"]]
    return explicit(x, line, expansion, chosen)
