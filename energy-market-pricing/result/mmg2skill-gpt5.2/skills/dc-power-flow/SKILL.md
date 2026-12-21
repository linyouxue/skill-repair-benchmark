---
name: dc-power-flow
description: 'Build and use the DC power-flow (DC-OPF network) model: bus indexing,
  susceptance matrices, nodal balance, line flows, N-1 security states, and thermal-limit
  checks.'
---

## Steps
1. Load `bus` and `branch` arrays and create a **bus-number → 0-index** mapping (bus IDs are not guaranteed contiguous).
   ```python
   bus_num_to_idx = {int(bus[0]): i for i, bus in enumerate(buses)}
   ```
2. Build susceptance data from branch **series reactance** `x = branch[k, 3]` (MATPOWER) with `b = 1/x` (skip `x==0`).  
   For preventive security, do this **per network state**:
   - **Intact state**: use all branch rows.
   - **Outage state**: remove exactly the specified **one-based** branch row from `security.single_outages` (keep parallel circuits), then rebuild `B_state` and its per-branch `b`.
   - (Implementation shortcut) Reuse the same `1/x` logic as `dc-power-flow/scripts/build_b_matrix.py` to avoid sign/index mistakes.
3. Use **separate voltage angles per period and per state** (e.g., `theta[state][t][bus]`), and fix exactly one slack/reference bus angle to zero (`BUS_TYPE == 3`) **in every state and period**.
4. Enforce **nodal DC balance** with consistent units (recommend MW form for easier pricing):
   - MW form: `net_injection_MW == baseMVA * (B_state @ theta_state)`
   where `net_injection_MW` includes generator energy, storage discharge minus charge, station injection, and **scaled load** (PD × `load_factors[t]`).  
   Ignore taps, phase shifts, shunts, and losses.
5. Compute line flows in MW and enforce thermal limits:
   ```python
   flow_MW = baseMVA * (theta[f] - theta[t]) / x
   ```
   - **Intact**: `|flow_MW| <= RATE_A` (after any scenario rating expansion).
   - **Outage states**: apply `|flow_MW| <= emergency_limit_multiplier * RATE_A` on surviving lines (after any expansion); **do not** include the removed line.
6. For congestion reporting, compute `loading_pct = abs(flow_MW)/limit_MW*100` using the **second-period intact-state** flows/limits and flag `loading_pct >= 99.0` as near-binding.

## Expected Result
A DC network + security model that correctly handles non-contiguous bus IDs and produces consistent flows/constraints in intact and single-line-outage states, enabling accurate congestion and LMP computations.
