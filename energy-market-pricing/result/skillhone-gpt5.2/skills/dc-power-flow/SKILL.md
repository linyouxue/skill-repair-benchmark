---
name: dc-power-flow
description: "DC power flow analysis for power systems. Use when computing power flows using DC approximation, building susceptance matrices, calculating line flows and loading percentages, or performing sensitivity analysis on transmission networks."
---

# DC Power Flow

DC power flow is a linearized approximation of AC power flow, suitable for economic dispatch and contingency analysis.

## DC Approximations

1. **Lossless lines** - Ignore resistance (R ≈ 0)
2. **Flat voltage** - All bus voltages = 1.0 pu
3. **Small angles** - sin(θ) ≈ θ, cos(θ) ≈ 1

Result: Power flow depends only on bus angles (θ) and line reactances (X).

## Bus Number Mapping

Power system bus numbers may not be contiguous (e.g., case300 has non-sequential bus IDs). Always create a mapping from bus numbers to 0-indexed array positions:

```python
# Create mapping: bus_number -> 0-indexed position
bus_num_to_idx = {int(buses[i, 0]): i for i in range(n_bus)}

# Use mapping for branch endpoints
f = bus_num_to_idx[int(br[0])]  # NOT br[0] - 1
t = bus_num_to_idx[int(br[1])]
```

## Susceptance Matrix (B)

Build from branch reactances using bus number mapping:

```python
# Run: scripts/build_b_matrix.py
# Or inline:
bus_num_to_idx = {int(buses[i, 0]): i for i in range(n_bus)}
B = np.zeros((n_bus, n_bus))

for br in branches:
    f = bus_num_to_idx[int(br[0])]  # Map bus number to index
    t = bus_num_to_idx[int(br[1])]
    x = br[3]  # Reactance
    if x != 0:
        b = 1.0 / x
        B[f, f] += b
        B[t, t] += b
        B[f, t] -= b
        B[t, f] -= b
```

## Power Balance Equation

At each bus (intact DC network):

```text
net_injection_MW[i] = Σ_j  B[i,j] * θ[j] * baseMVA
```

A common equivalent constraint form is:

```text
Pg_MW_at_bus[i] - Pd_MW[i]  =  Σ_j  B[i,j] * θ[j] * baseMVA
```

Be explicit about units:
- If `θ` is in radians and `B` is built as `1/x` in per-unit, then `B @ θ * baseMVA` is in MW.
- Do **not** mix per-unit Pg variables with MW loads unless you scale consistently.

## Slack Bus

One bus must have θ = 0 as reference. Find slack bus (type=3):

```python
slack_idx = None
for i in range(n_bus):
    if buses[i, 1] == 3:
        slack_idx = i
        break
constraints.append(theta[slack_idx] == 0)
```

## Line Flow Calculation

For a branch (f,t) with reactance `x` (per-unit on baseMVA):

```text
flow_MW = (θ_f - θ_t) * baseMVA / x
```

Implementation (use bus number mapping):

```python
f = bus_num_to_idx[int(br[0])]
t = bus_num_to_idx[int(br[1])]
x = float(br[3])
flow_MW = (theta[f] - theta[t]) * baseMVA / x
```

This matches the task statement convention: ignore taps/phase shifts/losses.


## Line Loading Percentage

```python
loading_pct = abs(flow_MW) / rating_MW * 100
```

Where `rating_MW = branch[5]` (RATE_A column).

## Branch Susceptances for Constraints

Store susceptances when building constraints:

```python
branch_susceptances = []
for br in branches:
    x = br[3]
    b = 1.0 / x if x != 0 else 0
    branch_susceptances.append(b)
```

## Line Flow Limits (for OPF)

Enforce thermal limits as linear constraints:

```python
# |flow| <= rating  →  -rating <= flow <= rating
x = float(br[3])
rate = float(br[5])  # RATE_A
flow_MW = (theta[f] - theta[t]) * baseMVA / x
constraints.append(flow_MW <= rate)
constraints.append(flow_MW >= -rate)
```

### Outage (N-1) and emergency multipliers

In preventive security models you often have multiple states (intact + each single-line outage):

- For each outage state, remove the specified branch row.
- Apply `emergency_limit_multiplier` to the surviving lines’ limits *in outage states*.
- Keep the same injections/dispatch across states, but use **state-specific angles**.

(See `locational-marginal-prices` for how this affects LMP aggregation across states.)

