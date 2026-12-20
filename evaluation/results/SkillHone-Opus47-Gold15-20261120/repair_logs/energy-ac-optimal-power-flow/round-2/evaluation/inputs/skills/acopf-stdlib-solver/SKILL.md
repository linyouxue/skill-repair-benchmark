---
name: acopf-stdlib-solver
description: "Solve an AC optimal power flow with the Python standard library only (no numpy/scipy/casadi required) and emit the report the task asks for. Use when a network JSON must be optimized and the image has no scientific packages or network access, when an existing solver import fails, or when a solution must be checked for AC feasibility (voltage, generator, branch and angle limits) before reporting."
---

# AC-OPF without numpy: pick this path first

Most task images for AC-OPF work have **no network access, no `sudo`, and no
numpy / scipy / casadi**. Anything that imports those simply does not run, and
every turn spent trying to install them is a turn not spent solving.

**Probe once, then commit:**

```bash
python3 -c "import numpy, casadi" 2>&1 | tail -1        # one line, one turn
python3 -c "import sys; print(sys.version)"
```

If that import fails (it usually does), stop looking for packages and use
`scripts/acopf_solver.py` — a complete solver in stdlib Python:

```bash
cp -r /skills/acopf-stdlib-solver/scripts /root/          # or run in place
cd /root && python3 acopf_solver.py --selftest            # ~3 s, proves the code runs here
python3 acopf_solver.py network.json --out report.json
```

The self-test is deliberately cheap and worth running first: it checks the
branch model against complex arithmetic, checks the analytic gradients against
finite differences, and solves a small synthetic case end to end. If it passes,
the module is sound on this image and any remaining trouble is data or tuning,
not the code.

Runtime is roughly 10 s for a few dozen buses and 1-3 minutes for a few
hundred buses (the CLI
re-solves from a second starting point, and then with a longer inner solve, when
the first pass is infeasible or more than 8% above the network-free bound).
Always give the command a generous `timeout` (e.g. `timeout 1800`) and do not
interrupt it to "improve" the formulation — read the printed diagnostics
instead. `--quiet` cuts the per-iteration trace, `--selftest` runs the built-in
checks.

## What the solver does

It minimises the gencost polynomial subject to the model in `math-model.md`
(generator complex-power bounds, voltage bounds, nodal balance, branch apparent
power limits, branch angle-difference bounds, reference angle = 0) by working in
**reduced space**: the free variables are the bus voltage magnitudes and angles,
branch flows come from the pi-model, and the generator output implied by a bus
is *defined* by that bus's balance

```
Pg_bus = P_out + PD + GS |V|^2        Qg_bus = Q_out + QD - BS |V|^2
```

(per unit; `GS`/`BS` divided by `baseMVA`). So generation at a bus is never a
separate optimiser variable that can drift away from the flows: the reported
dispatch reproduces the reported flows exactly, and the reported mismatch is the
solver's real residual rather than a number you computed twice.

The remaining balance equations (buses with no in-service generator) and every
bound are handled with an augmented Lagrangian, minimised by L-BFGS, followed by
a balance-only polish. That needs only gradients — no linear-algebra library,
which is exactly why it works on these images.

## The report contract

Write `report.json` with these five top-level keys (exact names, exact nesting):

```jsonc
{
  "summary": {                      // totals over the whole system
    "total_cost_per_hour": 0.0,     // sum of gencost polynomials, P in MW
    "total_load_MW": 0.0,           // sum of bus PD
    "total_load_MVAr": 0.0,         // sum of bus QD
    "total_generation_MW": 0.0,     // sum of dispatched Pg
    "total_generation_MVAr": 0.0,   // sum of dispatched Qg
    "total_losses_MW": 0.0,         // generation - load
    "solver_status": "optimal"      // string
  },
  "generators": [                   // one object per generator row, same order
    {"id": 1, "bus": 2, "pg_MW": 0.0, "qg_MVAr": 0.0,
     "pmin_MW": 0.0, "pmax_MW": 0.0, "qmin_MVAr": 0.0, "qmax_MVAr": 0.0}
  ],
  "buses": [                        // one object per bus row, same order
    {"id": 1, "vm_pu": 1.0, "va_deg": 0.0, "vmin_pu": 0.9, "vmax_pu": 1.1}
  ],
  "most_loaded_branches": [         // worst of the two orientations, descending
    {"from_bus": 1, "to_bus": 2, "loading_pct": 0.0,
     "flow_from_MVA": 0.0, "flow_to_MVA": 0.0, "limit_MVA": 0.0}
  ],
  "feasibility_check": {            // violations, clamped at zero
    "max_p_mismatch_MW": 0.0, "max_q_mismatch_MVAr": 0.0,
    "max_voltage_violation_pu": 0.0, "max_branch_overload_MVA": 0.0
  }
}
```

Rules that a checker will hold you to:

- Units: MW / MVAr everywhere power is reported, **degrees** for `va_deg`,
  **pu** for voltages. The solver works in radians internally and converts once.
- Counts: exactly one entry per generator row and per bus row in the network
  file — including out-of-service rows (report `pg_MW = qg_MVAr = 0`), because
  the counts are checked against the data.
- `total_losses_MW = total_generation_MW - total_load_MW`; do not subtract shunt
  consumption again (it is already inside that residual).
- `total_cost_per_hour` must equal the gencost polynomial re-evaluated from the
  reported `pg_MW` values, not the objective value the optimiser happened to
  print.
- Feasibility numbers are the real residual/violation of the reported point,
  clamped at zero. Never hard-code zeros: if the point is infeasible, report the
  violation and fix the solve.

## Reading the run output

The CLI prints, in order: the case size, one `AL …` line per augmented-Lagrangian
iteration, then a diagnosis block. What to look at:

| line | good | what to do if not |
|------|------|-------------------|
| `max_viol` per iteration | falls by ~10x each line | raise `--outer`, see tuning below |
| `mismatch P/Q` | `< 1e-2` MW / MVAr | raise `--outer`, then `--inner` |
| `V violation` | `0.0e+00` | see "violations survive" below |
| `branch overload` | `0.0e+00` | see "violations survive" below |
| `cost … ratio` | `<= 1.10` | not converged or genuinely congested, see below |
| `report validation: ok` | always | fix whatever it lists |

The `ratio` compares the cost against the **network-free merit-order bound**
(`economic_dispatch_lower_bound`), which ignores the network and losses, so it is
a *lower* bound on any feasible cost. `ratio <= 1.10` therefore proves the
solution is within 10% of the true optimum; a few percent over the bound is
normal and is mostly the cost of losses. A ratio well above 1.10 either means the
solve is not converged (more iterations usually helps) or that network limits
genuinely force expensive generation.

## If something goes wrong

**Violations survive several iterations.** First check the case is feasible at
all — sum `PMAX` against total load, and look for a bus whose `VMIN`/`VMAX` no
dispatch can reach. Then, in this order:

```bash
# cheaper inner iterations then a longer one; --inner is the knob that matters most
python3 acopf_solver.py network.json --out report.json --inner 1200 --outer 8
# spend a few iterations on feasibility before optimizing cost
python3 acopf_solver.py network.json --out report.json --feas-first 3
# a different basin: start from a flat voltage profile instead of the case data
python3 acopf_solver.py network.json --out report.json --init flat
```

A case that stays infeasible is usually a data-interpretation bug, not a tuning
problem: re-read the columns (see the `power-flow-data` skill) — a `TAP` of 0
read as a real ratio, `RATE_A` of 0 treated as a limit, or `ANGMIN/ANGMAX` of
`±360` enforced as a bound will all make a feasible case look impossible.

**Cost looks far too low/below any sane value.** A relaxed or mis-signed
constraint lets the optimiser cheat. Check the shunt terms (`GS`/`BS` divided by
`baseMVA`), that both `|S_ij|` and `|S_ji|` are limited, and that the branch
flows use the tap and phase shift in the right place.

**The result is feasible but the checker disagrees on the totals.** Recompute
with `ac-branch-pi-model/scripts/report_utils.py` and compare field by field; the
solver's own report and that helper are cross-checked in the self-test.

## Using it as a library

```python
import sys
sys.path.insert(0, "/skills/acopf-stdlib-solver/scripts")
from acopf_solver import Network, solve_acopf, diagnose, validate_report

net = Network.load("network.json")
res = solve_acopf(net)                 # tuning kwargs: outer, inner, rho0, feas_first
report = res["report"]
diagnose(net, report)                  # prints the reviewer's numbers
assert not validate_report(report, net)
```

`Network` also exposes the pieces you need to hand-build a different
formulation: `evaluate(Vm, Va)` (branch flows + bus injections, pu),
`dispatch(Vm, st)` (implied generator output), `flow_grad(...)` (exact gradient
of any flow-weighted sum, if you need to build your own optimiser), and
`report(Vm, Va)` (the report blocks for any operating point you obtained
elsewhere).

## Do not

- Do not spend turns on `pip install`, `apt-get`, or hunting for wheels: the
  image has no package index and no root.
- Do not hand-roll an interior-point method with a C LU factorisation on the
  first attempt; that is where whole budgets disappear. Use this module, and if
  it is not enough, change the model or the tuning, not the linear algebra.
- Do not write `report.json` only at the very end. Write a valid report as soon
  as you have *any* solved point, then improve it — a report that exists and is
  slightly suboptimal scores; a missing report scores nothing.
