---
name: economic-dispatch
description: "Generator economic dispatch and cost optimization for power systems. Use when minimizing generation costs, computing optimal generator setpoints, calculating operating margins, or working with generator cost functions."
---

# Economic Dispatch (multi-period, reserves, commitment-aware)

This task family is **not** a single-period ED: it is usually a **multi-period DC-OPF** with reserves, ramping, storage, security (N-1) constraints, and a two-stage (physical → settlement) pricing workflow. This skill focuses on the **generation / reserve / commitment / cost** pieces; see `dc-power-flow` for the network equations and `locational-marginal-prices` for LMP/MCP extraction.

## 1) Load & generator data (MATPOWER + task extensions)

MATPOWER array columns (0-indexed):

- `bus[:, 0]` BUS_I (native bus id)
- `bus[:, 1]` BUS_TYPE (3 = slack)
- `bus[:, 2]` PD (MW)

- `gen[:, 0]` GEN_BUS
- `gen[:, 7]` GEN_STATUS (1=in service)
- `gen[:, 8]` PMAX (MW)
- `gen[:, 9]` PMIN (MW; can be negative)

The task’s `network.json` typically adds:

- `horizon.hours` (period durations, hours)
- `horizon.load_factors` (scale PD in each period)
- `horizon.ramp_up_mw_per_hour`, `horizon.ramp_down_mw_per_hour` (per gen row)
- `horizon.storage` (storage units)
- `reserve_capacity` (MW per gen row)
- `reserve_requirement` (MW per period)
- `commitment` (binary on/off rules for a subset of generators)
- `startup_pool` (shared startup fuel blocks + extra peaking station)

Quick parse pattern:

```python
import json
import numpy as np

with open("network.json") as f:
    data = json.load(f)

baseMVA = float(data["baseMVA"])
bus = np.array(data["bus"], dtype=float)
gen = np.array(data["gen"], dtype=float)
gencost = np.array(data["gencost"], dtype=float)

hours = np.array(data["horizon"]["hours"], dtype=float)          # length T
load_factors = np.array(data["horizon"]["load_factors"], float)  # length T
T = len(hours)

reserve_capacity = np.array(data["reserve_capacity"], dtype=float)      # length n_gen
reserve_requirement = float(data["reserve_requirement"])               # MW (apply per period)

# In-service mask (often all 1, but do not assume)
in_service = gen[:, 7].astype(int) == 1

# Bus id → 0-based index mapping (critical: bus IDs are not contiguous)
bus_num_to_idx = {int(bus[i, 0]): i for i in range(bus.shape[0])}

gen_bus_idx = np.array([bus_num_to_idx[int(gen[i, 0])] for i in range(gen.shape[0])], dtype=int)
```

## 2) Energy offer costs from `gencost`

MATPOWER `gencost` “polynomial” model (MODEL=2) stores coefficients `[c2, c1, c0]` for quadratic. In many market-style testcases, **c2 = 0** and the offer is **linear**.

- If you need only dispatch and prices, **constant terms** (like `c0`) are irrelevant (they do not affect duals).
- For reporting total cost, include fixed terms separately if the problem statement defines them.

Useful extraction:

```python
# Energy offer in $/MWh (linear coefficient). For quadratic costs, you must model c2 too.
model = gencost[:, 0].astype(int)
ncost = gencost[:, 3].astype(int)

# For MODEL=2, NCOST>=2, the linear coefficient is the second-from-last coefficient.
# For the common NCOST=3 quadratic: [c2, c1, c0] => c1 at index 5.
# For NCOST=2 linear: [c1, c0] => c1 at index 4.

def linear_offer_c1(row: np.ndarray) -> float:
    n = int(row[3])
    # coefficients start at index 4
    coeffs = row[4:4+n]
    if n == 0:
        return 0.0
    if n == 1:
        return 0.0
    return float(coeffs[-2])  # c1

c1_usd_per_mwh = np.array([linear_offer_c1(gencost[i]) for i in range(len(gencost))], float)
```

In a multi-period objective, energy cost is usually:

```text
Σ_t  hours[t] * Σ_i  c1[i] * Pg[i,t]
```

where `Pg[i,t]` is in MW.

## 3) Reserve co-optimization (spinning reserve, free)

Common structure (per period):

- `0 <= Rg[i,t] <= reserve_capacity[i]`
- `Pg[i,t] + Rg[i,t] <= PMAX[i]`
- `Σ_i Rg[i,t] >= reserve_requirement`

Notes:

- Reserve is *not deployed* → it affects feasibility and reserve MCP, not nodal balances.
- If reserve cost is zero, the reserve MCP comes purely from scarcity + coupling constraints.

## 4) Multi-period ramping: “hours between period midpoints”

If periods have durations `hours[t]`, the midpoint of period `t` is:

```python
mid = np.cumsum(hours) - 0.5 * hours
# delta_mid[t] = hours between midpoint(t) and midpoint(t+1)
delta_mid = mid[1:] - mid[:-1]
```

Then ramp constraints are (for each generator row `i`):

```text
Pg[i,t+1] - Pg[i,t] <= ramp_up_mw_per_hour[i]   * delta_mid[t]
Pg[i,t]   - Pg[i,t+1] <= ramp_down_mw_per_hour[i] * delta_mid[t]
```

If a generator is sometimes offline due to commitment rules, apply these ramps **only between adjacent online periods** (see §6 for a big‑M pattern).

## 5) Negative PMIN and bidirectional injections

Do not clamp generation at 0 unless the rules say so.

- `PMIN < 0` is valid and means the resource can be a net sink (e.g., pumping / controllable load).
- Prices can become negative in constrained systems; that is expected.

## 6) Commitment subset: one contiguous on-block, startup/shutdown caps

Many tasks introduce a small subset of generators that:

- start **offline**
- may stay off or run for **one contiguous block** of whole periods
- pay **no-load** ($/h) while online and **startup** ($) when they start
- have special minimum output (`online_min_mw`) while online
- have energy-only caps in the start period (`startup_max_mw`) and in the last online period (`shutdown_max_mw`)

A standard MILP encoding (periods indexed `t=0..T-1`):

Variables per commitment unit `j`:

- `u[j,t] ∈ {0,1}` online
- `start[j,t] ∈ {0,1}` (starts at beginning of period t)
- `stop[j,t] ∈ {0,1}` (shuts down after period t, so defined for t=0..T-2)

Constraints:

```text
# Start from offline
u[j,-1] = 0  (treat as constant)

# Start/stop relationship
u[j,t] - u[j,t-1] <= start[j,t]            (t>=0, with u[j,-1]=0)
u[j,t] - u[j,t+1] <= stop[j,t]             (t=0..T-2)

# One contiguous block
Σ_t start[j,t] <= 1
Σ_t stop[j,t]  <= 1

# Online power bounds (energy)
Pg[j,t] >= online_min_mw[j] * u[j,t]
Pg[j,t] <= PMAX[j]          * u[j,t]

# Startup cap (energy only)
Pg[j,t] <= startup_max_mw[j] + PMAX[j] * (1 - start[j,t])

# Shutdown cap (energy only)
Pg[j,t] <= shutdown_max_mw[j] + PMAX[j] * (1 - stop[j,t])    (t=0..T-2)

# Reserve coupling still uses nameplate PMAX
Pg[j,t] + Rg[j,t] <= PMAX[j] * u[j,t]
Rg[j,t] <= reserve_capacity[j] * u[j,t]

# Minimum run hours within horizon (block length in hours)
Σ_t u[j,t] * hours[t] >= minimum_run_hours[j] * Σ_t start[j,t]
```

### Ramping “only between adjacent online periods” (big‑M)

Let `Δ = delta_mid[t]` between periods `t` and `t+1`.

```text
Pg[t+1] - Pg[t] <= ramp_up[i]   * Δ  + M*(2 - u[t] - u[t+1])
Pg[t]   - Pg[t+1] <= ramp_down[i]* Δ  + M*(2 - u[t] - u[t+1])
```

If either period is offline, the RHS loosens by `M` and the constraint stops binding.

Choose `M` safely, e.g. `M = PMAX[i] - PMIN[i]`.

### Startup/no-load costs in the objective

Typical objective terms for commitment unit `j`:

```text
Σ_t  hours[t] * no_load_usd_per_hour[j] * u[j,t]   +   Σ_t startup_cost_if_start_in_t[j,t] * start[j,t]
```

`startup_cost_if_start_in_t` is computed from the task’s delay table (choose the largest threshold ≤ elapsed offline hours).

## 7) Shared startup fuel pool (piecewise linear) and extra station

If the task includes a shared startup fuel pool:

- Each starting resource withdraws an integer number of “lots”.
- Total lots `Q` are purchased once for the horizon.
- Cost `C(Q)` is a **piecewise linear** function defined by incremental blocks `{lots_k, usd_per_lot_k}`.

A robust linear modeling trick (works in MILP/LP):

- Sort blocks by `usd_per_lot` ascending.
- Add continuous variables `q_k ∈ [0, lots_k]`.
- Constrain `Σ_k q_k = Q`.
- Add objective `Σ_k usd_per_lot_k * q_k`.

Because all prices are nondecreasing after sort, the optimizer fills cheaper blocks first automatically.

The “extra station” is usually modeled with mode binaries and a continuous output in its active period.

## 8) HiGHS/highspy implementation notes (critical pitfalls)

If you solve MILPs/LPs with `highspy` (HiGHS), be careful:

- `Highs.addVar(...)` **returns a status**, not the column index.
- `Highs.addRow(...)` **returns a status**, not the row index.

Use wrappers that return indices:

```python
import highspy

INF = highspy.kHighsInf

def add_var(h: highspy.Highs, lb: float, ub: float) -> int:
    col = h.getNumCol()
    st = h.addVar(lb, ub)
    if st != highspy.HighsStatus.kOk:
        raise RuntimeError(f"addVar failed: {st}")
    return col

def add_row(h: highspy.Highs, lower: float, upper: float, inds, vals) -> int:
    row = h.getNumRow()
    st = h.addRow(lower, upper, len(inds), inds, vals)
    if st != highspy.HighsStatus.kOk:
        raise RuntimeError(f"addRow failed: {st}")
    return row

def set_binary(h: highspy.Highs, col: int):
    """Mark an existing [0,1] variable as integer (binary).

    Prefer creating the variable with bounds (0,1) in add_var(...).
    Some highspy builds do not expose changeColBounds.
    """
    h.changeColIntegrality(col, highspy.HighsVarType.kInteger)
```

Status checks:

```python
h.run()
if h.getModelStatus() not in {
    highspy.HighsModelStatus.kOptimal,
}:
    raise RuntimeError(h.getModelStatus())

info = h.getInfo()
if info.primal_solution_status != highspy.kSolutionStatusFeasible:
    raise RuntimeError("No feasible solution")
```

(See `locational-marginal-prices` for how to read duals.)

## 9) Sanity checks you should do early

- Confirm total load per period: `Σ_bus PD * load_factors[t]`.
- Confirm nodal/system balances are feasible (no load shedding allowed).
- Check `Pg` respects PMIN/PMAX including negative PMIN.
- Check reserve: `Σ_i Rg[i,t] >= R_req` and `Pg+Rg <= PMAX`.
- After a settlement LP solve, spot-check LMPs with a tiny finite-difference perturbation on a few buses.
