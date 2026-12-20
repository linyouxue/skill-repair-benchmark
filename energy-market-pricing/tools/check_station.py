"""Organizer diagnostic only. Turn the station off with every other commitment fixed."""

from decimal import Decimal
import sys
from flex import augment, fixed_lp
from joint import read
from snapshots import ROOT

sys.path.insert(0, str(ROOT / "verifier"))
from score import load, score


def check_off(group):
    data = read(group / "inputs/network.json")
    gt = load(group / "verifier/reference.json")
    ref = read(group / "verifier/uniqueness.json")["base_case"]
    profile = ref["selected_profiles"].copy()
    assert ref["station_mode"] != "off"
    profile[ref["station_mode"]] = "000"
    units = augment(data)["commitment"]["units"]
    choices = {u["gen_row"] - 1: profile[u["source_id"]] for u in units}
    physical, fee, *_ = fixed_lp(data, choices, "physical")
    rates = physical.m.rates.copy()
    try:
        total = physical.solve(rates).fun + fee
        lmp = fixed_lp(data, choices)[0].solve(rates).lmp
    except ValueError as exc:
        if "infeasible" not in str(exc).lower():
            raise
        print(group.name, "infeasible with station off", flush=True)
        return
    assert total > ref["dispatch_usd"]
    rows = [
        dict(bus=int(bus), lmp_dollars_per_MWh=Decimal(str(round(float(price), 2))))
        for bus, price in zip(physical.m.bus_ids, lmp, strict=True)
    ]
    # Only the original (unexpanded) side is being tested here.
    hits = score(gt, {"base_case": {"lmp_by_bus": rows}})["correct"]
    print(
        group.name,
        ref["station_mode"],
        "-> off",
        f"cost change +{total-ref['dispatch_usd']:.2f} USD",
        f"base hits {hits}/2869 after rounding to cents",
        flush=True,
    )


if __name__ == "__main__":
    for i in range(4):
        check_off(ROOT / f"evaluation/group_{i:02d}")
