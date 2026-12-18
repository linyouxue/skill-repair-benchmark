---
name: ac-branch-pi-model
description: "AC branch pi-model power flow equations (P/Q and |S|) with transformer tap ratio and phase shift, matching a supplied math-model and MATPOWER branch fields, plus stdlib helpers that build the report blocks from a solved point. Use when computing branch flows in either direction, aggregating bus injections for nodal balance, checking MVA (rateA) limits, computing branch loading %, or debugging sign/unit issues in AC power flow."
---

# AC Branch Pi-Model + Transformer Handling

Implement the exact branch power flow equations in the supplied math model using
MATPOWER branch data:

```
[F_BUS, T_BUS, BR_R, BR_X, BR_B, RATE_A, RATE_B, RATE_C, TAP, SHIFT, BR_STATUS, ANGMIN, ANGMAX]
```

## Quick start

Everything in `scripts/` is **standard library only** (importable on images with
no numpy/scipy/casadi, which is the normal case here — probe once with
`python3 -c "import numpy"` and do not try to install it):

- `scripts/branch_flows.py` — single-branch and all-branch per-unit flows.
- `scripts/report_utils.py` — turn a solved operating point into the
  `summary` / `generators` / `buses` / `most_loaded_branches` /
  `feasibility_check` blocks (see “Report fields” below).
- For a complete solve (not just the flows) use the `acopf-stdlib-solver` skill.

```python
import json
import sys

sys.path.insert(0, "/skills/ac-branch-pi-model/scripts")
from branch_flows import build_bus_id_to_idx, compute_branch_flows_pu, branch_flows_all
from report_utils import build_report

data = json.load(open("network.json"))
baseMVA = float(data["baseMVA"])
buses, gens, branches = data["bus"], data["gen"], data["branch"]

bus_id_to_idx = build_bus_id_to_idx(buses)

Vm = [row[7] for row in buses]              # initial guess VM (pu)
Va = [row[8] * 3.141592653589793 / 180 for row in buses]   # VA is degrees in the data

# one branch
P_ij, Q_ij, P_ji, Q_ji = compute_branch_flows_pu(Vm, Va, branches[0], bus_id_to_idx)
print((P_ij ** 2 + Q_ij ** 2) ** 0.5 * baseMVA)   # |S_ij| in MVA

# every branch plus per-bus injections
inj = branch_flows_all(Vm, Va, branches, bus_id_to_idx)
print(inj["P_out"][0], inj["Q_out"][0])

# full report from a solved point (Vm in pu, Va in radians)
report = build_report(buses, gens, branches, data["gencost"], Vm, Va, baseMVA=baseMVA)
```

Rows may be plain lists or numpy arrays; they are only ever indexed with
`row[col]`, so both work.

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
  - If `abs(TAP) < 1e-12`, treat `tap = 1.0` (no transformer). A raw `TAP` of 0
    read as a real ratio destroys the case: every flow through that branch is
    then 1/0 or zeroed.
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

`BR_X` is sometimes **negative** (series compensation); the formulas are
unchanged and must not be clamped.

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

With `shift = 0` and `tap = 1` these reduce to the textbook pi-model; use that as
the first debug check, and check them against the complex form
\(S_{ij} = (Y+Y^c)^*|V_i|^2/|T|^2 - Y^* V_i V_j^*/T\), which is what the shipped
self-test does.

## Common uses

### Enforce MVA limits (rateA)

- `RATE_A` is an MVA limit (may be 0 meaning “no limit” — 0 is **not** a limit).
- Enforce in both directions:
  - \(|S_{ij}| \le RATE_A\)
  - \(|S_{ji}| \le RATE_A\)

### Enforce angle-difference bounds (ANGMIN / ANGMAX)

The math model bounds the angle difference on the forward orientation only:

- \(\theta^{\Delta l}_{ij} \le \angle(V_i V_j^*) \le \theta^{\Delta u}_{ij}\), where
  \(\angle(V_i V_j^*) = \theta_i - \theta_j\) (**not** shifted by the transformer `SHIFT`).
- In data these are `ANGMIN`/`ANGMAX` in **degrees**; convert to radians for the solver.
- The pair `-360 / +360` means “no limit” and must be skipped; enforcing it is
  harmless, but treating `0` or a missing column as a real bound is not.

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

Only in-service branches (`BR_STATUS == 1`) contribute: an open branch must add
nothing to either bus (skipping it is not the same as adding a zero row — the
aggregation loop must `continue`).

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

If the task asks for a report, compute it with `scripts/report_utils.build_report`
(one call produces every block, so the totals cannot disagree with the lists):

- `total_generation_MW` / `total_generation_MVAr`: sum of dispatched `Pg`/`Qg` over
  all generator rows (out-of-service generators report 0).
- `total_load_MW` / `total_load_MVAr`: sum of bus `PD`/`QD` over **all** buses.
- `total_losses_MW = total_generation_MW - total_load_MW`. This is the whole residual
  of generation over load and **already includes shunt (`GS`) consumption**; do not
  subtract the shunt term again. (Branch-only \(I^2R\) loss is
  \(\text{total\_losses} - \sum_i GS_i|V_i|^2\), a diagnostic, not the reported figure.)
- `total_cost_per_hour`: evaluate the gencost polynomial in **MW** basis
  (`c2*P_MW^2 + c1*P_MW + c0`), summing over all generator rows, so a checker that
  recomputes it from the report agrees to the last digit.
- `generators`: one entry per generator row —
  `id` (1-based row index), `bus`, `pg_MW`, `qg_MVAr`, `pmin_MW`, `pmax_MW`,
  `qmin_MVAr`, `qmax_MVAr`.
- `buses`: one entry per bus row —
  `id` (the `BUS_I` number, **not** the row index), `vm_pu`, `va_deg`, `vmin_pu`, `vmax_pu`.
- `most_loaded_branches`: one entry per branch from the **worst** of the two
  orientations, `loading_pct = 100*max(|S_ij|,|S_ji|)/RATE_A` (0 if `RATE_A<=0`),
  sorted descending and truncated to the requested count (typically the top 10).
- `feasibility_check`: report **violations clamped at zero**. `max_p_mismatch_MW` /
  `max_q_mismatch_MVAr` are max \(|\text{balance residual}|\) in MW/MVAr over buses from
  the exact nodal balance above; `max_voltage_violation_pu` is max excess over
  `[VMIN, VMAX]`; `max_branch_overload_MVA` is max excess of \(|S|\) over `RATE_A`.
  A satisfied constraint contributes exactly `0.0`, never a negative number.

**The generator boxes are a fourth group of constraints.** `feasibility_check`
does not contain them; a unit a fraction of a MW above `pmax_MW` quietly buys
a cheaper looking cost. Check them explicitly:

```python
from report_utils import generator_bound_violations
gb = generator_bound_violations(gens, Pg_pu, Qg_pu, baseMVA)
assert gb["max_p_violation_MW"] < 1e-4 and gb["max_q_violation_MVAr"] < 1e-2
```

**Splitting a bus total over co-located units.** When several generators sit
on the same bus the balance only tells you the bus total; `build_report`
splits it with an exact economic dispatch (cheapest first inside every unit's
`[PMIN, PMAX]`), so every reported `pg_MW` / `qg_MVAr` stays inside its own
box — including the common "synchronous condenser" row with
`PMAX = PMIN = 0`. A proportional share by `(PMAX - PMIN)` — the obvious
shortcut — breaks this: it puts the condenser at a positive output and makes
the reported dispatch cheaper than any feasible one. Pass `gencost` to
`generator_dispatch_pu` whenever you call it directly so the split can
actually equalise the marginal cost.

**Output precision:** round only for display (≥6 significant digits); keep the
underlying values at full precision and never round intermediate quantities.
Angles are reported in **degrees**, voltages in **pu**, powers in **MW/MVAr**.

## Sanity checks (fast debug)

- With `SHIFT=0` and `TAP=1`, if \(V_i = V_j\) and \(\theta_i=\theta_j\), then \(P_{ij}\approx 0\) and \(P_{ji}\approx 0\) (lossless only if r=0).
- For a pure transformer (`r=x=0`) you should not get meaningful flows; treat as `g=b=0` (no series element).
- Sum of all branch flows from a bus must equal `P_out[i]` / `Q_out[i]`; a sign slip
  here shows up as a nodal balance that only the solver can “satisfy”.
- If the reported flows are huge compared with `RATE_A` everywhere, the tap or the
  per-unit conversion is wrong, not the dispatch.
