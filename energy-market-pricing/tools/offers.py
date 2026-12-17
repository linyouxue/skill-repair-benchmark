"""Derive public offers from the dated UnitCommitment.jl instance."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from joint import Horizon, read, add_horizon
from snapshots import read_snapshots, at_load, SPLITS, TARGETS
from security import EMERGENCY
from market import Market

URL = (
    "https://axavier.org/UnitCommitment.jl/0.4/instances/matpower/case2869pegase/2017-01-01.json.gz"
)
# One fixed portfolio for both networks and both loads.
UNITS = (5, 24, 50, 51, 92, 105, 110, 128, 159, 180, 211, 333)

OUTAGES = {
    "A": [(390, 1244), (2488, 569), (455, 509)],
    "B": [(6857, 7513), (1758, 3830), (3210, 4337)],
}
COMMON_NET_MW = 144839.06


def create(i):
    snapshots = read_snapshots()
    key, scale = SPLITS[i]
    x = at_load(snapshots[key], scale, COMMON_NET_MW)
    b = snapshots["B"]
    m = Market(x)
    rows = [int(m.line_index(line)) for line in OUTAGES[key]]
    assert len(set(rows + [int(m.line_index(TARGETS[key]))])) == 4
    x["security"] = dict(
        emergency_limit_multiplier=EMERGENCY,
        single_outages=[
            dict(branch_row=k + 1, from_bus=int(m.endpoints[k, 0]), to_bus=int(m.endpoints[k, 1]))
            for k in rows
        ],
    )
    add_horizon(x)
    source = read(ROOT / "source/ucjl_units.json")
    index = {r[5]: j for j, r in enumerate(x["gencost"])}
    assert len(index) == len(b["gen"]) == 510
    units = []
    for k in UNITS:
        g = source[f"g{k}"]
        assert g["Bus"] == f"b{int(b['gen'][k-1][0])}"
        j = index[b["gencost"][k - 1][5]]
        cap = x["gen"][j][8]
        curve = g["Production cost curve (MW)"]
        scale = cap / curve[-1]
        assert x["gen"][j][9] >= 0 and g["Initial status (h)"] < 0
        units.append(
            dict(
                source_id=f"g{k}",
                gen_row=j + 1,
                bus=int(x["gen"][j][0]),
                online_min_mw=max(x["gen"][j][9], round(scale * curve[0], 5)),
                startup_max_mw=round(scale * g["Startup limit (MW)"], 5),
                shutdown_max_mw=round(scale * g["Shutdown limit (MW)"], 5),
                minimum_run_hours=g["Minimum uptime (h)"],
                initial_off_hours=g["Minimum downtime (h)"],
                delay_hours=g["Startup delays (h)"],
                # Synthetic short-horizon share of capacity-scaled start offers.
                startup_usd=[round(0.35 * round(scale * z, 2), 2) for z in g["Startup costs ($)"]],
                no_load_usd_per_hour=round(1.5 * cap, 2),
                fast_start=g["Minimum uptime (h)"] == 1,
            )
        )
    x["commitment"] = dict(max_starts_per_period=3, units=units)
    return x


def plans(data, u):
    """One contiguous run per selectable unit, or the all-off plan."""
    hours = data["horizon"]["hours"]
    g = u["gen_row"] - 1
    pmax = data["gen"][g][8]
    yield "000", 0.0, 0.0, [0.0] * 3
    for a in range(3):
        delay = u["initial_off_hours"] + sum(hours[:a])
        assert delay >= min(u["delay_hours"])
        startup = u["startup_usd"][sum(d <= delay for d in u["delay_hours"]) - 1]
        for b in range(a + 1, 4):
            duration = sum(hours[a:b])
            if duration < u["minimum_run_hours"]:
                continue
            status = "0" * a + "1" * (b - a) + "0" * (3 - b)
            upper = [pmax if h == "1" else 0.0 for h in status]
            upper[a] = min(upper[a], u["startup_max_mw"])
            if b < 3:
                upper[b - 1] = min(upper[b - 1], u["shutdown_max_mw"])
            total = startup + u["no_load_usd_per_hour"] * duration
            yield status, total, total / (pmax * duration), upper
