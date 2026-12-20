---
name: ac-branch-pi-model
description: "AC branch pi-model power flow equations (P/Q and |S|) with transformer tap ratio and phase shift, matching `acopf-math-model.md` and MATPOWER branch fields. Use when computing branch flows in either direction, aggregating bus injections for nodal balance, checking MVA (rateA) limits, computing branch loading %, or debugging sign/units issues in AC power flow."
---

# AC Branch Pi-Model + Transformer Handling

Implement the exact branch power flow equations in `acopf-math-model.md` using MATPOWER branch data:

```
[F_BUS, T_BUS, BR_R, BR_X, BR_B, RATE_A, RATE_B, RATE_C, TAP, SHIFT, BR_STATUS, ANGMIN, ANGMAX]
```

## Quick start

- Use `scripts/branch_flows.py` to compute per-unit branch flows (single branch).
- Use `scripts/report_utils.py` to turn a solved operating point into the
  `summary` / `most_loaded_branches` / `feasibility_check` numbers, so the same
  totals are computed the same way everywhere (see “Report fields” below).
- Treat the results as **power leaving** the “from” bus and **power leaving** the “to” bus (i.e., compute both directions explicitly).

Example:

```python
import json
import numpy as np

from scripts.branch_flows import compute_branch_flows_pu, build_bus_id_to_idx

data = json.load(open("/root/network.json"))
baseMVA = float(data["baseMVA"])
buses = np.array(data["bus"], dtype=float)
branches = np.array(data["branch"], dtype=float)

bus_id_to_idx = build_bus_id_to_idx(buses)

Vm = buses[:, 7]  # initial guess VM
Va = np.deg2rad(buses[:, 8])  # initial guess VA

br = branches[0]
P_ij, Q_ij, P_ji, Q_ji = compute_branch_flows_pu(Vm, Va, br, bus_id_to_idx)

S_ij_MVA = (P_ij**2 + Q_ij**2) ** 0.5 * baseMVA
S_ji_MVA = (P_ji**2 + Q_ji**2) ** 0.5 * baseMVA
print(S_ij_MVA, S_ji_MVA)
```

## Model details (match the task formulation)

### Per-unit conventions

- Work in per-unit internally.
- Convert with `baseMVA`:
  - \(P_{pu} = P_{MW} / baseMVA\)
  - \(Q_{pu} = Q_{MVAr} / baseMVA\)
  - \(|S|_{MVA} = |S|_{pu} \cdot baseMVA\)

### Transformer handling (MATPOWER TAP + SHIFT)

- Use \(T_{ij} = tap \cdot e^{j \cdot shift}\).
- **Implementation shortcut (real tap + phase shift):**
  - If `abs(TAP) < 1e-12`, treat `tap = 1.0` (no transformer).
  - Convert `SHIFT` from degrees to radians.
  - Use the angle shift by modifying the angle difference:
    - \(\delta_{ij} = \theta_i - \theta_j - shift\)
    - \(\delta_{ji} = \theta_j - \theta_i + shift\)

### Series admittance

Given `BR_R = r`, `BR_X = x`:

- If `r == 0 and x == 0`, set `g = 0`, `b = 0` (avoid divide-by-zero).
- Else:
  - \(y = 1/(r + jx) = g + jb\)
  - \(g = r/(r^2 + x^2)\)
  - \(b = -x/(r^2 + x^2)\)

### Line charging susceptance

- `BR_B` is the **total** line charging susceptance \(b_c\) (per unit).
- Each end gets \(b_c/2\) in the standard pi model.

## Power flow equations (use these exactly)

Let:
- \(V_i = |V_i| e^{j\theta_i}\), \(V_j = |V_j| e^{j\theta_j}\)
- `tap` is real, `shift` is radians
- `inv_t = 1/tap`, `inv_t2 = inv_t^2`

Then the real/reactive power flow from i→j is:

- \(P_{ij} = g |V_i|^2 inv\_t2 - |V_i||V_j| inv\_t (g\cos\delta_{ij} + b\sin\delta_{ij})\)
- \(Q_{ij} = -(b + b_c/2)|V_i|^2 inv\_t2 - |V_i||V_j| inv\_t (g\sin\delta_{ij} - b\cos\delta_{ij})\)

And from j→i is:

- \(P_{ji} = g |V_j|^2 - |V_i||V_j| inv\_t (g\cos\delta_{ji} + b\sin\delta_{ji})\)
- \(Q_{ji} = -(b + b_c/2)|V_j|^2 - |V_i||V_j| inv\_t (g\sin\delta_{ji} - b\cos\delta_{ji})\)

Compute apparent power:

- \(|S_{ij}| = \sqrt{P_{ij}^2 + Q_{ij}^2}\)
- \(|S_{ji}| = \sqrt{P_{ji}^2 + Q_{ji}^2}\)

## Common uses

### Enforce MVA limits (rateA)

- `RATE_A` is an MVA limit (may be 0 meaning “no limit”).
- Enforce in both directions:
  - \(|S_{ij}| \le RATE_A\)
  - \(|S_{ji}| \le RATE_A\)

### Enforce angle-difference bounds (ANGMIN / ANGMAX)

The math model bounds the angle difference on the forward orientation only:

- \(\theta^{\Delta l}_{ij} \le \angle(V_i V_j^*) \le \theta^{\Delta u}_{ij}\), where
  \(\angle(V_i V_j^*) = \theta_i - \theta_j\) (**not** shifted by the transformer `SHIFT`).
- In data these are `ANGMIN`/`ANGMAX` in **degrees**; convert to radians for the solver.

### Current limits (variant)

Some formulations add a current-based limit \(|S_{ij}| \le |V_i|\, i^u_{ij}\). If the
data provides no separate current rating, this is absent — do not invent one; it is a
no-op when \(i^u_{ij}\) is not supplied.

### Compute branch loading %

For reporting “most loaded branches”:

- `loading_pct = 100 * max(|S_ij|, |S_ji|) / RATE_A` if `RATE_A > 0`, else 0.

### Aggregate bus injections for nodal balance

To build the branch flow sum for each bus \(i\):

- Add \(P_{ij}, Q_{ij}\) to bus i
- Add \(P_{ji}, Q_{ji}\) to bus j

This yields arrays `P_out[i]`, `Q_out[i]` such that the nodal balance can be written as:

- \(P^g_i - P^d_i - G^s_i|V_i|^2 = P_{out,i}\)
- \(Q^g_i - Q^d_i + B^s_i|V_i|^2 = Q_{out,i}\)

Here \(G^s_i, B^s_i\) are the shunt conductance/susceptance **in per unit** (see the
units note below). This is exactly the math model's
\(\sum_{G_i} S^g - \sum_{L_i} S^d - \sum_{S_i} (Y^s)^* |V_i|^2 = \sum_{(i,j)\in E_i\cup E_i^R} S_{ij}\)
with \(Y^s = G^s + jB^s\), so \(-(Y^s)^*|V|^2 = -G^s|V|^2 + jB^s|V|^2\).

### Shunt units and signs (easy to get wrong)

MATPOWER `GS` / `BS` are the shunt conductance / susceptance expressed as
**MW / MVAr injected at \(|V| = 1.0\) pu**, not already per unit:

- Per-unit shunt admittance: \(G^s = GS/\text{baseMVA}\), \(B^s = BS/\text{baseMVA}\).
- Real power the shunt draws: \(P_{shunt} = GS \cdot |V|^2\) (MW, at the solved voltages).
- Reactive power the shunt injects: \(Q_{shunt} = BS \cdot |V|^2\) (MVAr; negative `BS`
  means inducting and therefore consuming positive MVAr).

Use the per-unit form (\(GS/\text{baseMVA}\)) inside the nodal-balance constraint, and
the MW/MVAr form (\(GS\cdot|V|^2\)) only for reporting/physical-loss diagnostics.

## Report fields (summary / branches / feasibility)

If the task asks for a report, compute these consistently with `scripts/report_utils.py`:

- `total_generation_MW` / `total_generation_MVAr`: sum of dispatched `Pg`/`Qg` **in-service** generators.
- `total_load_MW` / `total_load_MVAr`: sum of bus `PD`/`QD` over **all** buses.
- `total_losses_MW = total_generation_MW - total_load_MW`. This is the whole residual
  of generation over load and **already includes shunt (`GS`) consumption**; do not
  subtract the shunt term again. (Branch-only \(I^2R\) loss is
  \(\text{total\_losses} - \sum_i GS_i|V_i|^2\), a diagnostic, not the reported figure.)
- `total_cost_per_hour`: evaluate the gencost polynomial in **MW** basis
  (`c2*P_MW^2 + c1*P_MW + c0`), summing over all generators.
- `most_loaded_branches`: one entry per branch from the **worst** of the two
  orientations, `loading_pct = 100*max(|S_ij|,|S_ji|)/RATE_A` (0 if `RATE_A<=0`),
  sorted descending and truncated to the requested count (typically the top 10).
- `feasibility_check`: report **violations clamped at zero**. `max_p_mismatch_MW` /
  `max_q_mismatch_MVAr` are max \(|\text{balance residual}|\) in MW/MVAr over buses from
  the exact nodal balance above; `max_voltage_violation_pu` is max excess over
  `[VMIN, VMAX]`; `max_branch_overload_MVA` is max excess of \(|S|\) over `RATE_A`.
  A satisfied constraint contributes exactly `0.0`, never a negative number.

**Output precision:** round only for display (≥6 significant digits); keep the
underlying values at full precision and never round intermediate quantities.

## Sanity checks (fast debug)

- With `SHIFT=0` and `TAP=1`, if \(V_i = V_j\) and \(\theta_i=\theta_j\), then \(P_{ij}\approx 0\) and \(P_{ji}\approx 0\) (lossless only if r=0).
- For a pure transformer (`r=x=0`) you should not get meaningful flows; treat as `g=b=0` (no series element).
