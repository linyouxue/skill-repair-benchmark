"""Coupled startup-fuel procurement and mutually exclusive peaker configurations."""

from copy import deepcopy
import numpy as np
from scipy.optimize import Bounds

from offers import create
from dispatch import Commitment
from price import build_lp, certificate


def make(i):
    data = create(i)
    c = data["commitment"]
    for u in c["units"]:
        # Base requirement, before the late-start supplement.
        u["fuel_lots"] = int(np.ceil(data["gen"][u["gen_row"] - 1][8] / 300))
        u["delayed_start_lots"] = 1
    data["startup_pool"] = {
        "blocks": [{"lots": q, "usd_per_lot": v} for q, v in [(5, 0), (4, 50), (5, 150)]],
        "station": {
            "bus": 64 if i < 2 else 1989,
            "available_period": 2,
            "modes": [
                dict(
                    name=name,
                    min_mw=lo,
                    max_mw=hi,
                    energy_usd_mwh=price,
                    start_usd=fixed,
                    fuel_lots=lots,
                )
                for name, lo, hi, price, fixed, lots in [
                    ("small", 4, 16, 122, 60, 1),
                    ("medium", 10, 48, 104, 235, 2),
                    ("large", 24, 96, 90, 580, 4),
                ]
            ],
        },
    }
    return data


def augment(data):
    """Represent each mode by one virtual generator. Physical exclusivity is imposed below."""
    x = deepcopy(data)
    station = x["startup_pool"]["station"]
    assert station["available_period"] == 2
    for mode in station["modes"]:
        hi = mode["max_mw"]
        x["gen"].append(
            [station["bus"], 0, 0, 0, 0, 1, x["baseMVA"], 1, hi, 0] + [0] * (len(x["gen"][0]) - 10)
        )
        x["gencost"].append([2, 0, 0, 3, 0, mode["energy_usd_mwh"], 0])
        x["reserve_capacity"].append(0.0)
        for key in ["ramp_up_mw_per_hour", "ramp_down_mw_per_hour"]:
            x["horizon"][key].append(hi)
        x["commitment"]["units"].append(
            dict(
                source_id=mode["name"],
                gen_row=len(x["gen"]),
                bus=station["bus"],
                online_min_mw=mode["min_mw"],
                startup_max_mw=hi,
                shutdown_max_mw=hi,
                minimum_run_hours=0.5,
                initial_off_hours=1,
                delay_hours=[1],
                startup_usd=[mode["start_usd"]],
                no_load_usd_per_hour=0,
                fast_start=True,
                fuel_lots=mode["fuel_lots"],
                delayed_start_lots=0,
            )
        )
    return x


def bill(data, q):
    total = 0.0
    for b in data["startup_pool"]["blocks"]:
        used = min(q, b["lots"])
        total += used * b["usd_per_lot"]
        q -= used
    if q != 0:
        raise ValueError("startup fuel exhausted")
    return total


class Pool(Commitment):
    def __init__(self, data):
        super().__init__(augment(data))
        n = len(data["gen"])
        station = {}
        usage = {}
        for u in self.units:
            j = u["gen_row"] - 1
            for col, (s, _, _) in self.grid[j].items():
                if j >= n and s not in ("000", "010"):
                    self.row({col: 1}, 0.0, 0.0)
                if s == "000":
                    continue
                usage[col] = lots_for(u, s)
                if j >= n:
                    station[col] = 1.0
        self.row(station, -np.inf, 1.0)
        blocks = data["startup_pool"]["blocks"]
        start = len(self.cost)
        self.cost = np.r_[self.cost, [b["usd_per_lot"] for b in blocks]]
        self.binary = np.r_[self.binary, np.zeros(len(blocks), dtype=int)]
        self.bounds = Bounds(
            np.r_[self.bounds.lb, np.zeros(len(blocks))],
            np.r_[self.bounds.ub, [b["lots"] for b in blocks]],
        )
        usage.update({start + i: -1.0 for i in range(len(blocks))})
        self.row(usage, 0.0, 0.0)


def lots_for(u, s):
    if s == "000":
        return 0
    return u["fuel_lots"] + (u["delayed_start_lots"] if s[0] == "0" else 0)


def fuel(data, chosen):
    return sum(lots_for(u, chosen[u["gen_row"] - 1]) for u in data["commitment"]["units"])


def fixed_lp(raw, chosen, mode="pricing"):
    x = augment(raw)
    q = fuel(x, chosen)
    total = bill(raw, q)
    if mode == "physical":
        j, k, *tail = build_lp(x, chosen, False)
        return j, k + total, *tail
    for u in x["commitment"]["units"]:
        if not u["fast_start"] or "1" not in chosen[u["gen_row"] - 1]:
            continue
        lots = lots_for(u, chosen[u["gen_row"] - 1])
        extra = total - bill(x, q - lots)
        if mode == "average":
            extra = total * lots / q
        if mode == "no_fuel":
            extra = 0
        u["startup_usd"] = [v + extra for v in u["startup_usd"]]
    lp = build_lp(x, chosen)
    j, _, lo, hi, _ = lp
    for u in x["commitment"]["units"][len(raw["commitment"]["units"]) :]:
        ix = u["gen_row"] - 1
        if chosen[ix] == "010":
            # The station sells a firm minimum block in its awarded mode.
            lo[1, ix] = u["online_min_mw"]
            j.bounds[j.width + ix] = (lo[1, ix], hi[1, ix])
    return lp


def describe(raw, chosen):
    x = augment(raw)
    schedule = {u["source_id"]: chosen[u["gen_row"] - 1] for u in x["commitment"]["units"]}
    active = [
        u["name"] for u in raw["startup_pool"]["station"]["modes"] if schedule[u["name"]] != "000"
    ]
    assert len(active) <= 1
    q = fuel(x, chosen)
    return schedule, active[0] if active else "off", q, bill(raw, q)
