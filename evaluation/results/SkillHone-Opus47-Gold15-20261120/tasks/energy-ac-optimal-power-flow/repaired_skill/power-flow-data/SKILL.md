---
name: power-flow-data
description: "Power system network data formats and topology (MATPOWER/PGLib JSON) for building a power flow or OPF model without numpy. Use when inspecting bus, generator, branch, shunt and gencost data, mapping bus numbers to row indices, deciding which columns and arrays are real constraints versus decoys, or sanity-checking case data before a solve."
---

# Power Flow Data Guide

Network data follows the MATPOWER format, a standard for power system test cases
(the cases come from the PGLib-OPF benchmark library,
github.com/power-grid-lib/pglib-opf). The file is JSON holding the familiar
MATPOWER matrices as lists of rows.

## ⚠️ Assume no numpy

These images typically have **no numpy / scipy / casadi and no network access**.
Do not write `import numpy as np` into your model, and do not spend turns trying
to install it. Plain lists are fast enough for a few thousand buses: a JSON
parse plus a few passes over the rows costs well under a second.

```python
import json

data = json.load(open("network.json"))      # even multi-MB files parse fast

buses, gens, branches = data["bus"], data["gen"], data["branch"]
gencost = data["gencost"]
baseMVA = float(data["baseMVA"])

print(len(buses), "buses;", len(gens), "generators;", len(branches), "branches")
print("load MW:", sum(row[2] for row in buses))
print("reactive load MVAr:", sum(row[3] for row in buses))
print("PMAX sum MW:", sum(row[8] for row in gens))
```

Rows are accessed as `row[col]`. Write helper functions rather than unpacking
everything in one line, and never read the file line-by-line with `sed`/`head`.

**First pass that pays for itself** — check the data before modelling it:

```python
ids = [int(r[0]) for r in buses]
id_to_idx = {bid: i for i, bid in enumerate(ids)}
print("bus ids contiguous:", ids == list(range(1, len(ids) + 1)))
print("bus types:", sorted({int(r[1]) for r in buses}))            # 3 slack, 2 PV, 1 PQ
print("branch endpoints known:", all(int(b[0]) in id_to_idx and int(b[1]) in id_to_idx for b in branches))
print("gen buses known:", all(int(g[0]) in id_to_idx for g in gens))
print("in-service gen/branch statuses:", {int(g[7]) for g in gens}, {int(b[10]) for b in branches})
print("RATE_A <= 0 count:", sum(1 for b in branches if b[5] <= 0))
print("TAP == 0 count:", sum(1 for b in branches if abs(b[8]) < 1e-12))
print("ANGMIN/ANGMAX values seen:", sorted({(b[11], b[12]) for b in branches})[:5])
print("PMIN > PMAX rows:", sum(1 for g in gens if g[9] > g[8]))
print("gencost models/NCOST:", {int(r[0]) for r in gencost}, {int(r[3]) for r in gencost})
print("generators sharing a bus:", len(gens) - len({int(g[0]) for g in gens}))
```

Each of those lines has caught a real modelling bug at some point: `TAP == 0`
means *no transformer* (not a zero ratio), `RATE_A == 0` means *no limit*,
`-360/360` angle bounds mean *no limit*, and bus numbers are often not the row
index.

## Network Topology Concepts

### Bus Types

Power system buses are classified by what is specified vs. solved:

| Type | Code | Specified | Solved | Description |
|------|------|-----------|--------|-------------|
| Slack | 3 | V, θ=0 | P, Q | Reference bus, balances power |
| PV | 2 | P, V | Q, θ | Generator bus with voltage control |
| PQ | 1 | P, Q | V, θ | Load bus |

In an optimisation (as opposed to a plain power flow) there is no “slack” that
absorbs the mismatch: every bus balance is a constraint, and the reference angle
\(\angle V_r = 0\) is the only special condition. Keep the type column for
guessing a starting point, not for fixing which generators may move.

### Per-Unit System

All electrical quantities normalized to base values:

```python
baseMVA = float(data["baseMVA"])

# Conversions
P_pu = P_MW / baseMVA
Q_pu = Q_MVAr / baseMVA
S_pu = S_MVA / baseMVA
```

## Loading Network Data

```python
import json


def load_network(filepath):
    """Load a MATPOWER-format JSON case into plain Python lists."""
    with open(filepath) as fh:
        data = json.load(fh)
    return {
        "baseMVA": float(data["baseMVA"]),
        "bus": data["bus"],
        "gen": data["gen"],
        "branch": data["branch"],
        "gencost": data.get("gencost", []),
        # data-only fields; see "Reserve Data" below
        "reserve_capacity": data.get("reserve_capacity"),
        "reserve_requirement": data.get("reserve_requirement"),
    }
```

Take only the keys that exist: `reserve_capacity`, `reserve_requirement`,
`column_info` and similar extras are optional and often absent.

## Reserve Data

Network files may include operating reserve parameters:

| Field | Type | Description |
|-------|------|-------------|
| reserve_capacity | array | Maximum reserve each generator can provide (MW) |
| reserve_requirement | float | Minimum total system reserves required (MW) |

> Reserve fields are **data only**. Only include reserve constraints if the math
> model you were given actually states them; otherwise they are decoys and must not
> appear in the optimization (adding them changes the optimum).

Reserve capacity is also *not* a second `PMAX`: do not add it to the generator
upper bound. The reserve headroom is `PMAX - PG`, not `PMAX + reserve`.

## Column Layout (MATPOWER)

Use the `column_info` field if present to confirm indices, but the standard order is:

| `bus` | 0 BUS_I | 1 BUS_TYPE | 2 PD (MW) | 3 QD (MVAr) | 4 GS | 5 BS | 6 AREA | 7 VM | 8 VA (deg) | 9 BASE_KV | 10 ZONE | 11 VMAX | 12 VMIN |
|-------|---------|-----------|-----------|-------------|------|------|--------|------|-----------|-----------|---------|---------|---------|

| `gen` | 0 GEN_BUS | 1 PG | 2 QG | 3 QMAX | 4 QMIN | 5 VG | 6 MBASE | 7 GEN_STATUS | 8 PMAX | 9 PMIN |
|-------|-----------|------|------|--------|--------|------|---------|--------------|--------|--------|

| `branch` | 0 F_BUS | 1 T_BUS | 2 BR_R | 3 BR_X | 4 BR_B | 5 RATE_A | 6 RATE_B | 7 RATE_C | 8 TAP | 9 SHIFT | 10 BR_STATUS | 11 ANGMIN | 12 ANGMAX |
|----------|---------|---------|--------|--------|--------|----------|----------|----------|-------|---------|--------------|-----------|---------|

`gencost` (polynomial, model 2): `[MODEL, STARTUP, SHUTDOWN, NCOST, c2, c1, c0]`, so the
cost is `c2*P^2 + c1*P + c0` with `P` in **MW** and `c2 == 0` for a linear cost.

Note the order trap in `gen`: `QMAX` comes **before** `QMIN`, and `PMAX` **after**
`PMIN`. Swapping them turns a feasible case into an infeasible one, or silently
relaxes the bounds by two.

The `PG`/`QG` columns are a *seed* dispatch, not a solved one: in a PGLib case the
generator `PG` values usually do not add up to the load plus losses. Never take
them as the answer, and never use them to initialize a power flow without
rescaling so that generation covers the load.

### Shunt columns `GS` / `BS`

`GS` / `BS` are the shunt conductance / susceptance expressed as **MW / MVAr injected
at \(|V| = 1.0\) pu** — *not* already per unit. Convert before using them in a per-unit
balance:

```python
GS_pu = [row[4] / baseMVA for row in buses]
BS_pu = [row[5] / baseMVA for row in buses]
P_shunt_MW = [row[4] * vm * vm for row, vm in zip(buses, Vm)]      # for loss reports
Q_shunt_MVAr = [row[5] * vm * vm for row, vm in zip(buses, Vm)]    # negative BS consumes
```

The balance becomes `Pg - Pd - GS_pu*|V|^2 = P_out` and `Qg - Qd + BS_pu*|V|^2 = Q_out`.

## Bus Number Mapping

Power system bus numbers may not be contiguous. Always create a mapping:

```python
# Create mapping: bus_number -> 0-indexed position
bus_num_to_idx = {int(buses[i][0]): i for i in range(len(buses))}

# Map generator to bus index
gen_bus = [bus_num_to_idx[int(g[0])] for g in gens]
branch_i = [bus_num_to_idx[int(b[0])] for b in branches]
branch_j = [bus_num_to_idx[int(b[1])] for b in branches]
```

Report the **bus number** (`BUS_I`) in results and use the row index only
internally. A report whose `buses[].id` is 0..n-1 instead of the actual bus
numbers will look plausible and be wrong.

## Identifying Bus Connections

```python
def get_generators_at_bus(gens, bus_idx, bus_num_to_idx):
    """Find which generators connect to a bus (0-indexed)."""
    return [k for k, g in enumerate(gens) if bus_num_to_idx[int(g[0])] == bus_idx]


def find_reference_buses(buses):
    """Indices of reference (type 3) buses; fall back to the first generator bus."""
    refs = [i for i, bus in enumerate(buses) if int(bus[1]) == 3]
    return refs
```

Several generators can sit on one bus. If a formulation needs one dispatch value
per bus, they must share the bus total. Do **not** split proportionally to
`PMAX - PMIN`: that puts a unit with `PMAX == PMIN == 0` (a synchronous
condenser) at a positive output and leaves the reported dispatch outside its own
box (and cheaper than any feasible point). Split by the exact small economic
dispatch instead — equalise the marginal cost inside every unit's own
`[PMIN, PMAX]` (see `Network.split_pg` / `report_utils.generator_dispatch_pu`
in the other skills), and handle the reactive share by interpolating between
the aggregate `QMIN`/`QMAX`. With the usual one-generator-per-bus data no split
is needed.

## Branch Data Interpretation

Each branch represents a transmission line or transformer:

```python
def get_branch_info(branch, bus_num_to_idx):
    """Extract branch parameters (row indices, not ids, for the endpoints)."""
    return {
        "from_bus": bus_num_to_idx[int(branch[0])],
        "to_bus": bus_num_to_idx[int(branch[1])],
        "resistance": branch[2],          # R in pu
        "reactance": branch[3],           # X in pu (may be negative)
        "susceptance": branch[4],         # B in pu (total line charging)
        "rating": branch[5],              # RATE_A in MVA (<= 0 means no limit)
        "tap": branch[8],                 # 0.0 means 1.0 (no transformer)
        "shift_deg": branch[9],           # degrees
        "in_service": int(branch[10]) == 1,
        "angmin_deg": branch[11],         # degrees; -360/-360 pair means no limit
        "angmax_deg": branch[12],
    }
```

## Computing Totals

```python
def total_load(buses):
    """Total system load (MW, MVAr) — sum over every bus, in service or not."""
    return sum(row[2] for row in buses), sum(row[3] for row in buses)


def total_capacity(gens):
    """Sum of PMAX over in-service generators, to check the case is solvable at all."""
    return sum(row[8] for row in gens if int(row[7]) == 1)
```

If `total_capacity` is below the load, the case cannot be solved and something is
misread — usually `PMAX`/`PMIN` swapped, or generators filtered out by a status
column that means something else.
