---
name: acopf-stdlib-solver
description: "Solve an AC optimal power flow with the Python standard library only (no numpy/scipy/casadi required) and emit the report the task asks for as soon as a valid point exists. Use when a network JSON must be optimized and the image has no scientific packages or network access, when an existing solver import fails, or when a solution must be checked for AC feasibility (voltage, generator, branch and angle limits) before reporting."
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
cd /root && python3 acopf_solver.py --selftest            # ~1 minute, proves the code runs here
python3 acopf_solver.py network.json --out report.json --time-limit 600
```

**Write the report first, then improve it.** The CLI writes a complete,
schema-valid `report.json` *before* the solve starts (the initial operating
point), then atomically replaces it every time a better point is found. So the
file exists within a few seconds and is always the best point reached so far —
even if the process is interrupted or hits `--time-limit`. This is why you
should:

1. Run the solver in the background (or under a generous `timeout`) with the
   output path the task wants:
   ```bash
   cd /root && nohup python3 scripts/acopf_solver.py network.json --out report.json \
       --time-limit 600 > solve.log 2>&1 &
   ```
2. Poll `report.json` / `solve.log` a couple of times rather than sleeping for
   the whole run. As soon as a report exists, inspect its `summary` and
   `feasibility_check` (see "Reading the run output").
3. If time runs out, **keep the report on disk** — do not delete it, and do not
   restart from scratch over a slightly sub-optimal point; run a second short
   pass only if there is clearly budget left.

Do **not** pass `--time-limit 2000` or `--outer 14` because the solver seems
slow: the default (600 s, `--outer 12 --inner 500 --rho-growth 2 --rho-max 1e4`)
is already tuned for a few hundred buses, and the report is written from the
first minute. Waiting 20 minutes for a single foreground call burns the whole
interaction budget for no gain.

The self-test is deliberately cheap and worth running first: it checks the
branch model against complex arithmetic, checks the analytic gradients against
finite differences (at a feasible point *and* at a violating one, so a wrong
penalty branch is caught too), checks the merit-order dispatch against both
unit boxes and a greedy baseline, and solves a small synthetic case end to end.
If it passes, the module is sound on this image and any remaining trouble is
data or tuning, not the code.

Runtime is roughly 5–30 s for a few dozen buses and 1–5 minutes for a few
hundred buses (the CLI starts from a time-bounded DC-OPF + Newton warm start and
then runs the augmented Lagrangian from additional starting points; the whole
call is bounded by `--time-limit`). `--quiet` cuts the per-iteration trace,
`--selftest` runs the built-in checks, `--time-limit N` bounds the whole call
(0 = no limit; the best point found so far is returned on timeout and the
report file is updated along the way).

## Workflow (do this in order)

1. **Probe once** for numpy/casadi (below). When they fail (the normal case),
   use `scripts/acopf_solver.py` — do not spend turns installing packages.
2. **Read the task's `math-model.md` and inspect `network.json`** (see the
   `power-flow-data` skill): bus/gen/branch counts, `RATE_A` (0 = no limit),
   `TAP = 0` (means 1.0), `ANGMIN/ANGMAX` (`±360` = no limit), shunt columns,
   and reserve fields (decoys unless the math model states a reserve
   constraint).
3. **Start the solve in the background writing the task's output path**
   (above). `report.json` is complete and valid within seconds — the solver
   writes the starting-point report first, then atomically replaces it with
   each better point. Poll it (`sleep 30; tail solve.log; ls -l report.json`)
   instead of sleeping for the whole run.
4. **Stop as soon as the report is good enough**: `feasibility_check` shows
   voltage violation `0`, branch overload `0` (or ≤ 1e-3), mismatches
   `≤ 1e-3` MW/MVAr, and `summary.total_cost_per_hour` has stopped moving
   between updates. A feasible, settled point is the deliverable; the file is
   already on disk — killing the background job does not remove it.
5. **Verify the report** with `validate_report(report, net)` and
   `gen_bound_violations(net, report)` before finishing (the generator bounds
   are the fourth constraint group and are not in `feasibility_check`).
6. Only if the point is **not** feasible with `margin > 1` and budget clearly
   remains, run a second pass with more `--outer` / `--time-limit` (see "If
   something goes wrong"). Never wait 15–20 minutes on one foreground command.

## What the solver does

It minimises the gencost polynomial subject to the model in `math-model.md`
(generator complex-power bounds, voltage bounds, nodal balance, branch
apparent-power limits, branch angle-difference bounds, reference angle = 0) by
working in **reduced space**: the free variables are the bus voltage magnitudes
and angles, branch flows come from the pi-model, and the generator output
implied by a bus is *defined* by that bus's balance

```
Pg_bus = P_out + PD + GS |V|^2        Qg_bus = Q_out + QD - BS |V|^2
```

(per unit; `GS`/`BS` divided by `baseMVA`). So generation at a bus is never a
separate optimiser variable that can drift away from the flows: the reported
dispatch reproduces the reported flows exactly, and the reported mismatch is
the solver's real residual rather than a number you computed twice.

When several units sit on the same bus the bus total is split by the exact
small economic dispatch (`Network.split_pg`): equalising the marginal cost
inside every unit's own PMIN/PMAX box. That means every unit lands inside its
own limits — including the common "synchronous condenser" row with
`PMAX = PMIN = 0`, which a proportional share quietly pushes to a positive
output and makes the reported dispatch cheaper than any feasible point. Bounds
enforced at the bus are **aggregate** (`sum(PMIN) ≤ Pg_bus ≤ sum(PMAX)`, and
the same for Q), which is equivalent to the per-unit boxes under this split.

The remaining balance equations (buses with no in-service generator) and every
bound are handled with an augmented Lagrangian, minimised by L-BFGS **in
diagonal-scaled coordinates** (`Objective.hessian_diag` provides the
Gauss-Newton diagonal, so the penalty Hessian's huge eigenvalue spread no
longer stalls the inner solve — without the scaling the same iterations leave
order-1e-2 voltage violations on tight cases). The multiplier/penalty schedule
is deliberately gentle (`--rho-growth 2`, `--rho-max 1e4`): cranking rho to
1e7 early makes the inner problem hopelessly ill-conditioned and the solve
plateaus. It is followed by a feasibility-first polish (which hard-clamps any
voltage that drifted a hair outside `[VMIN, VMAX]` and re-settles the angles).
That needs only gradients — no linear-algebra library, which is why it works
on these images.

**DC-OPF warm start (important on large, tight-band cases).** A pure penalty
method on the full AC problem can find a feasible point at a high-cost local
optimum on cases like IEEE 300, where the cost comes out 15–25 % above the true
AC-OPF optimum and a reviewer's cost check fails. So `solve_acopf` first
solves the convex lossless **DC OPF** (quadratic cost, linear balance with the
equal load at non-generator buses, generator and branch/angle limits, all
cheap to evaluate) and then projects that dispatch to an AC power-flow
solution with a Newton-Raphson power flow (PV→PQ Q-limit switching included;
a small dense LU solve is all it needs, so still no numpy). That point is
recorded as a candidate and the AC augmented Lagrangian is warm-started from
it; the cheapest feasible point across all starts wins. `--init mid` starts
at the midpoint of the voltage band (used automatically as an extra start on
cases with `VMAX - VMIN < 0.2`). The warm start is **time-bounded** (a fraction
of `--time-limit`, at most ~90 s) so the dense power-flow solves can never eat
the whole budget. The functions `_dc_opf`, `_newton_power_flow`,
`_ac_power_flow` and `_warm_start_ac` can also be called directly from a script
if you want to inspect or reuse the warm start.

**`report.json` is written as the solve goes.** Every call to
`solve_acopf(..., on_progress=fn)` receives the current best report; the CLI
passes a callback that atomically rewrites `--out` (initial point first, then
each improvement). The final file is always a complete, valid report for the
best point found — even after a timeout or an interrupt. The skill's job is to
leave a valid report on disk, not to wait for the perfect solve.

## The report contract

Write `report.json` with these five top-level keys (exact names, exact
nesting):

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
  **pu** for voltages. The solver works in radians internally and converts
  once.
- Counts: exactly one entry per generator row and per bus row in the network
  file — including out-of-service rows (report `pg_MW = qg_MVAr = 0`), because
  the counts are checked against the data.
- `total_losses_MW = total_generation_MW - total_load_MW`; do not subtract
  shunt consumption again (it is already inside that residual).
- `total_cost_per_hour` must equal the gencost polynomial re-evaluated from
  the reported `pg_MW` values, not the objective value the optimiser happened
  to print.
- **Every generator stays inside its own `pmin_MW/pmax_MW` and
  `qmin_MVAr/qmax_MVAr` box.** `feasibility_check` does not cover this group,
  so check it separately with `gen_bound_violations(net, report)`; a unit a
  fraction of a MW over PMAX quietly buys a cheaper looking cost that a
  checker will reject.
- Feasibility numbers are the real residual/violation of the reported point,
  clamped at zero. Never hard-code zeros: if the point is infeasible, report
  the violation and fix the solve.

## Reading the run output

The CLI prints, in order: the case size, an `updated … report.json` line as
the report is refreshed (status, cost, mismatch, voltage violation, branch
overload), one `AL …` line per augmented-Lagrangian iteration (with `cost`,
`max_viol` and `margin`), then a diagnosis block. The numbers to look at and
what they should look like:

| line | good | what to do if not |
|------|------|-------------------|
| `updated … report.json` | appears within seconds, then improves | read that file right away — it is a complete report |
| `max_viol` per iteration | falls steadily (roughly ×0.3–0.7 per outer) | see "If something goes wrong" |
| `margin` per iteration | falls toward `≤ 1` (≤ 1 = inside the checker tolerances) | if it stalls, see below |
| `mismatch P/Q` | `≤ 1e-3` MW / MVAr | more `--outer` / `--inner` or more time |
| `V violation` | `≤ 1e-6` pu (reported as `0.0e+00`) | see below |
| `branch overload` | `≤ 1e-3` MVA (reported as `0.0e+00`) | see below |
| `gen bound violation` | `0.0e+00` for both P and Q | see below |
| `all constraints satisfied` | `yes` | not yet converged — the report still exists, give it more time if budget allows |
| `cost … ratio` | **any value ≥ 1 is fine** | below 1.0 means the solve cheated — fix it |

The `ratio` compares the cost against the **network-free lower bound** — the
cost of the cheapest dispatch that serves exactly the total demand with no
network. By construction every feasible AC operating point costs **at least**
that much, and the difference is paid for by losses and binding network
limits. So:

- `cost ≥ bound` is required for the point to be feasible at all, and the
  solver's final `report validation` catches a `cost < bound` as a hard error.
- `ratio` is never a target to chase down. A congested case can genuinely sit
  tens of percent above the bound at its true optimum; judge optimality by
  whether the per-iteration `cost` has **stopped moving**, not by how close the
  ratio is to 1.

(Filling units in order of `c1` is not the right bound when the cost
polynomials are quadratic: a unit with a higher `c1` but a flat curve can be
cheaper at the margin. `Network.dispatch_total` / `economic_dispatch_lower_bound`
use water-filling on the exact marginal cost, which is the only version that
is actually a lower bound.)

## If something goes wrong

**Violations survive several iterations.** First check that the case is
feasible at all — sum `PMAX` against total load, and look for a bus whose
`VMIN`/`VMAX` no dispatch can reach. Then, in this order:

```bash
# Prefer a second short pass over the report already on disk — never wait
# 20 minutes on a foreground call.
# more AL iterations and a larger time budget
python3 acopf_solver.py network.json --out report.json --outer 20 --time-limit 900
# spend a few iterations on feasibility before optimising cost
python3 acopf_solver.py network.json --out report.json --feas-first 4
# tight-voltage cases (VMAX - VMIN < 0.2): start at the midpoint of the band
# so that neither bound is active on the first iterate.  `solve_acopf` already
# adds this start automatically when it sees a tight band.
python3 acopf_solver.py network.json --out report.json --init mid
```

If `margin` stalls around a value far above 1 while `cost` is still drifting,
the penalty schedule is too aggressive for the inner solve: keep
`--rho-growth 2` and `--rho-max 1e4` (or try `--rho-max 1e3` with more
`--outer`), not `--rho-growth 5 --rho-max 1e7`.  The solver finishes with a
feasibility-restoration pass (cost term off, heavy penalty, diagonal-scaled
inner solve) that usually drives `margin` from ~1e2 to below 1 in a few hundred
iterations, so trust it and do not hand-repair voltages afterwards.  If `margin`
still exceeds 1, `diagnose` prints the worst offending buses/generators/branches
(see `worst_constraint_offenders`) — that tells you whether one branch rating,
one voltage band edge or one generator box is the blocker before you burn time
on more tuning.

A case that stays infeasible is usually a data-interpretation bug, not a
tuning problem: re-read the columns (see the `power-flow-data` skill) — a
`TAP` of 0 read as a real ratio, `RATE_A` of 0 treated as a limit, or
`ANGMIN/ANGMAX` of `±360` enforced as a bound will all make a feasible case
look impossible.

**Cost looks far too low / below any sane value.** `report validation` and the
diagnose block flag this directly: `cost < bound` means a constraint was
quietly relaxed or mis-signed. Check the shunt terms (`GS`/`BS` divided by
`baseMVA`), that both `|S_ij|` and `|S_ji|` are limited, and that the branch
flows use the tap and phase shift in the right place. **Do not report this
point**; re-run the solve instead.

**A handful of voltages sit a hair outside `[VMIN, VMAX]`.** This is the
single most common failure mode on tight-band cases (IEEE 300 and its
relatives). It looks innocuous (`max_voltage_violation_pu ≈ 1e-3`) but is
not: the relaxed voltage bound lets the solver trade reactive support for
cheaper active dispatch, so the reported cost comes out several percent
*below* the true feasible optimum and a reviewer's "cost within X% of the
solved AC-OPF" check fails even though every other block looks clean.

`solve_acopf` already runs a hard voltage-clamp polish at the end (Vm is
projected into `[VMIN + eps, VMAX - eps]`, angles and the Q split re-settle
the balance, and the result is kept only if it is at least as feasible as
the unpolished point).  If some violation survives anyway:

- **Do not** hand-polish by lowering PV setpoints or by running your own
  Newton power flow and overwriting the report — that is where hours
  disappear with no gain, because driving a few overvoltages down invariably
  pushes other buses *under* VMIN, which looks the same to the checker but
  costs one more group of fixups each pass.  The AL output is the best
  stdlib solver can do on this image; the shipped polish already does the
  right projection.
- Instead, give the solver more time: another `--outer 4` or so and a larger
  `--time-limit` often lets the diagonal-scaled inner solve and the
  voltage-clamp polish close the remaining gap.  If it does not, ship the best
  point reached — it already reports every residual honestly in
  `feasibility_check`, which is exactly what the report contract asks for —
  and never overwrite the files the solver produced with hand-made edits.
- Never hard-code `max_voltage_violation_pu = 0` when the voltages are not
  in fact in the band: the reviewer re-derives the residual from the
  reported `vm_pu` and will catch this.

**The result is feasible but the checker disagrees on the totals.** Recompute
with `ac-branch-pi-model/scripts/report_utils.py` and compare field by field;
the solver's own report and that helper are cross-checked in the self-test.

## Using it as a library

```python
import sys
sys.path.insert(0, "/skills/acopf-stdlib-solver/scripts")
from acopf_solver import (
    Network, solve_acopf, diagnose, validate_report, gen_bound_violations,
)

net = Network.load("network.json")
def save(rep):
    import json
    json.dump(rep, open("report.json", "w"), indent=2)

# on_progress receives every improvement (feasible first, then margin, then
# cost) so report.json exists immediately and always holds the best point.
res = solve_acopf(net, time_limit=600, on_progress=save)
report = res["report"]
diagnose(net, report)                    # prints the reviewer's numbers
assert not validate_report(report, net)
# the fourth group of constraints (not in feasibility_check):
assert gen_bound_violations(net, report)["max_p_violation_MW"] < 1e-4
```

`Network` also exposes the pieces you need to hand-build a different
formulation: `evaluate(Vm, Va)` (branch flows + bus injections, pu),
`dispatch(Vm, st)` (implied generator output, with the bounds-respecting
split), `split_pg(bus, total)` (the exact cheapest split of one bus's P
total), `dispatch_total(total)` (the network-free merit-order dispatch used by
the lower bound), `flow_grad(...)` (exact gradient of any flow-weighted sum,
`flow_jacobians(Vm, Va)` (sparse first derivatives of all flows and bus
injections), `Objective.hessian_diag(info)` (Gauss-Newton diagonal used for
scaling), and `report(Vm, Va, Pg=…, Qg=…)` (the report blocks for any operating
point you obtained elsewhere).

## Do not

- Do not spend turns on `pip install`, `apt-get`, or hunting for wheels: the
  image has no package index and no root.
- Do not hand-roll an interior-point method with a C LU factorisation on the
  first attempt; that is where whole budgets disappear. Use this module, and
  if it is not enough, change the model or the tuning, not the linear algebra.
- Do not call a point "optimal" because `max_voltage_violation_pu` is zero:
  check all four groups (balance, voltage, branch MVA, **generator boxes**)
  before you ship.
- Do not chase the `ratio` down to 1.0 — a congested case genuinely sits well
  above the bound. Stop when the cost settles and every violation is zero.
- Do not hand-polish voltage violations by writing a separate Newton power
  flow / PV-setpoint-nudging script and overwriting `report.json`.  On a
  tight-band case (IEEE 300 and its relatives) that invariably trades one
  overvoltage for an undervoltage somewhere else and **drops the cost
  further below the true feasible optimum** — which is what a reviewer's
  "cost within X% of the solved AC-OPF" check actually measures.  The
  solver already runs a hard voltage-clamp polish and reports every residual
  honestly; give it more time with `--outer`/`--time-limit` and ship the
  resulting report, even if a handful of voltages still sit a thousandth
  outside the band.
- Do not report a `total_cost_per_hour` noticeably below the network-free
  bound ``economic_dispatch_lower_bound(net)`` or re-scaled by the known
  typical "a few percent above the bound" window: a cost below the bound is
  proof that the operating point is not feasible, and it is also exactly
  what makes the cost-ratio check fail.
- Do not write `report.json` only at the very end. Write a valid report as
  soon as you have *any* solved point, then improve it — a report that exists
  and is slightly suboptimal scores; a missing report scores nothing.
