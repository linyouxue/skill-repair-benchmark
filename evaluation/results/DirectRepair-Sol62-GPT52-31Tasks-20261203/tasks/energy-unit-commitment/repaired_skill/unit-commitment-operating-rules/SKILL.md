---
name: unit-commitment-operating-rules
description: Use for day-ahead or multi-period unit commitment problems, including thermal on/off schedules, dispatch, startup/shutdown logic, minimum up/down time, ramping, spinning reserve deliverability, renewable curtailment, operating-cost accounting, and independent feasibility checks for power-system operations schedules.
---

# Unit Commitment Operating Rules

Use this skill when a task asks for a day-ahead or multi-period unit commitment schedule with generators, load, reserves, operating constraints, and cost tradeoffs.

## Quick Start: Single-Zone JSON Cases

When the case matches the schema below, **run the bundled solver first** rather than rebuilding the MILP from snippets. The script uses Python with NumPy and SciPy (`milp`/HiGHS). Set `UC_SKILL` to the installed `unit-commitment-operating-rules` directory (for example, `/work/skills/unit-commitment-operating-rules` in the skill workspace). If only the skill text is available, implement the equations and checks below with the sparse MILP pattern in `milp-solver-workflow`.

```sh
python "$UC_SKILL/scripts/solve_uc.py" /root/network.json /root/report.json --time-limit 180 --gap 0.002
python "$UC_SKILL/scripts/validate_uc.py" /root/network.json /root/report.json
```

For known-answer regression tests of the formulation, run `python -m unittest discover -s "$UC_SKILL/tests"`.

The solver reads the original input without modification, reports actual MW, uses one-based hour labels, and writes only a validated incumbent. The second command recomputes feasibility and cost from the serialized JSON. For a longer solve, save its log and allow it to finish or reach its own time limit; interrupting it externally can discard an incumbent before the report is written. When retrying, write to a separate candidate path and keep the least-cost validated schedule that meets the intended rules. See the solver log for the incumbent cost, lower bound, and termination reason. Review those before calling the schedule economical. `optimal` is the solver's status within its configured tolerance; the reported gap is still shown. If a solve times out, use a validated incumbent with its true status and gap; do not equate timeout with infeasibility or claim optimality without a bound.

**Supported schema.** `time_periods` (each period is one hour), system arrays `demand` and `reserves`, and dictionaries `thermal_generators` and `renewable_generators` keyed by report ID. Each thermal record uses `power_output_minimum`, `power_output_maximum`, `ramp_up_limit`, `ramp_down_limit`, `ramp_startup_limit`, `ramp_shutdown_limit`, `must_run`, `unit_on_t0`, `power_output_t0`, `time_up_t0`, `time_down_t0`, `time_up_minimum`, `time_down_minimum`, `startup` (`lag`, `cost` records), and `piecewise_production` (`mw`, `cost` total-cost points). Each renewable has hourly `power_output_minimum` and `power_output_maximum`. The model assumes convex production curves covering the full range, nondecreasing startup tier costs, and no extra costs or network constraints. For a different schema, reserve rule, period length, cost convention, or terminal condition, adapt both the model and its validator; do not alter the source data to fit the script.

## UC In One Paragraph

Unit commitment decides which generators are online over time, when they start or stop, how much they produce, and how much reserve they can physically provide. It is harder than hourly economic dispatch because startup/shutdown decisions, ramping, minimum up/down time, reserve deliverability, initial conditions, and cost curves couple one period to the next.

## Keep These Concepts Separate

For each thermal unit `g` and period `t`:

```python
u[g, t]      # commitment/on status, binary
start[g, t]  # startup transition, binary
stop[g, t]   # shutdown transition, binary
p[g, t]      # production variable: know whether actual MW or above-minimum MW
r[g, t]      # scheduled reserve
```

Reports often require actual MW output. Many UC models internally use output above minimum:

```python
actual_output = pmin[g] * u[g, t] + p_above_min[g, t]
p_above_min = actual_output - pmin[g] * u[g, t]
```

Do not mix these conventions in ramping, reserve, cost, or reporting.

## Core Feasibility Checks

Before reporting a schedule, independently verify:

- every resource appears exactly once and all time-series have length `T`;
- commitment, startup, and shutdown are binary;
- offline thermal units have zero production and zero reserve;
- online thermal units respect min/max output;
- must-run units are online when required;
- startup/shutdown indicators match commitment transitions;
- demand balance holds in every period;
- renewable output stays within period-specific bounds;
- scheduled reserve meets the system requirement;
- reserve is deliverable under headroom, startup/shutdown capability, and ramp limits;
- minimum up/down time and initial conditions are respected;
- cost and summary fields are recomputed from arrays.

## Transition Logic

Link startup/shutdown to commitment and the initial state:

```python
prev_u = initial_on[g] if t == 0 else u[g, t - 1]
u[g, t] - prev_u == start[g, t] - stop[g, t]
start[g, t] <= u[g, t]
stop[g, t] <= 1 - u[g, t]
```

The last two inequalities forbid spurious simultaneous transitions and make continuous `start`, `stop` in `[0,1]` exact whenever `u` is binary. The usual minimum-up/down windows imply them if each includes the current hour. For the first-hour sparse equality put `initial_on[g]` on the right side; it is not a variable index. Validate by replaying transitions:

```python
prev_on = initial_on[g]
for t in range(T):
    assert start[g, t] == int(u[g, t] == 1 and prev_on == 0)
    assert stop[g, t] == int(u[g, t] == 0 and prev_on == 1)
    prev_on = u[g, t]
```

## Capacity And Offline Zeroes

For actual-MW production:

```python
pmin[g] * u[g, t] <= production[g, t] <= pmax[g] * u[g, t]
0 <= reserve[g, t]
```

For above-minimum production:

```python
cap = pmax[g] - pmin[g]
0 <= p_above_min[g, t] <= cap * u[g, t]
0 <= reserve[g, t]
```

If `u[g, t] == 0`, both production and reserve must be zero.

## Demand, Renewables, And System Reserve

Use the task's system/zone/network convention. For a single-zone system:

```python
thermal_gen = sum(actual_thermal[g, t] for g in thermal_units)
renew_gen = sum(renewable_output[r, t] for r in renewable_units)
assert abs(thermal_gen + renew_gen - demand[t]) <= tol
assert sum(reserve[g, t] for g in thermal_units) >= reserve_requirement[t] - tol
```

Renewables:

```python
renewable_min[r, t] <= renewable_output[r, t] <= renewable_max[r, t]
```

If min equals max, output is fixed. If curtailment is allowed, output may be below max. Do not count renewable headroom as spinning reserve unless the prompt explicitly allows it.

## Transition-Aware Ramping and Reserve Deliverability

For **actual MW**, let `p0` be the given initial actual output, `u0` the given initial status, and `v[t]`, `w[t]` the startup and shutdown into hour `t`. Let `RU/RD` be hourly **on-to-on** ramp limits and `SU/SD` the maximum total MW at startup/just before shutdown. With reserve `r[t] >= 0`:

```text
p[t] + r[t] <= Pmax * u[t]
p[t] + r[t] - p[t-1] <= RU * u[t-1] + SU * v[t]
p[t-1] - p[t]        <= RD * u[t]   + SD * w[t]
```

| Transition | Applicable limit |
| --- | --- |
| Off → Off | Zero production and reserve |
| Off → On | `p[t] + r[t] <= SU` |
| On → On | `p[t] + r[t] - p[t-1] <= RU`, `p[t-1] - p[t] <= RD` |
| On → Off | `p[t-1] <= SD`, including shutdown into the first hour |

If reserve must also fit the **pre-shutdown** capability, add `p[t] + r[t] <= Pmax*u[t] - max(0,Pmax-SD)*w[t+1]` for all hours with a modeled successor (the script does this). Do not constrain reserve in a fictitious post-horizon hour. For tighter LP relaxation add the analogous startup cap with `v[t]` and `SU`, even though startup capability already follows at integer status. Add the two reductions in one row only when same-hour startup and next-hour shutdown are mutually exclusive (e.g., minimum up time ≥ 2); otherwise use separate caps. If a standalone reserve response cap is specified as `r[t] <= RU*u[t]`, use `--reserve-ramp-cap` in **both** commands; this is not a substitute for the joint ramp inequalities.

**First hour:** substitute the constants `p0` and `u0` before building sparse rows. With `t=0` the upper ramp row is `p[0]+r[0]-SU*v[0] <= p0+RU*u0`; the down row is `-p[0]-RD*u[0]-SD*w[0] <= -p0`. If `p0>SD`, a first-hour shutdown is unavailable even if minimum up time is satisfied. The script tightens these same rows for fractional commitments: subtract `(RU+Pmin)*w[t]` from the upward RHS and `(RD+Pmin)*v[t]` from the downward RHS (including hour 1). At an actual shutdown the upward change is at most `-Pmin`; at an actual startup the downward change is at most `-Pmin`, so these terms do not exclude any legal integer schedule.

**Do not apply normal ramps to actual MW unconditionally, even with separate startup/shutdown caps.** A unit with `Pmin=170`, `RU=RD=82.8`, `SU=SD=170` can start at 170 MW or stop from 170 MW. Applying `p[t]-p[t-1] <= 82.8` to startup incorrectly makes it impossible; the analogous error locks initially online units on. The resulting model may still solve with a zero gap, but unnecessary thermal production and renewable curtailment can make the schedule far more costly. Do not fix this by changing input ramp values.

For an above-minimum model with `x[t]=p[t]-Pmin*u[t]`, substitute in the equations. For example, upward motion becomes `x[t]+r[t]-x[t-1] <= RU*u[t-1]+(SU-Pmin)*v[t]+Pmin*w[t]`; use `x0=p0-Pmin*u0`. In the other direction, `x[t-1]-x[t] <= RD*u[t]+(SD-Pmin)*w[t]+Pmin*v[t]`. Do not switch to above-minimum arithmetic in a checker without converting both sides. At startup with `SU=Pmin`, no reserve is possible in that hour, not even if the nameplate headroom is large.

## Minimum Up/Down Time

Minimum up/down constraints are time-window constraints triggered by starts/stops. Validation pattern:

```python
if start[g, t] == 1:
    for tau in range(t, min(T, t + min_up[g])):
        assert u[g, tau] == 1

if stop[g, t] == 1:
    for tau in range(t, min(T, t + min_down[g])):
        assert u[g, tau] == 0
```

Fix the first `max(0, min_up - time_up_t0)` hours on if initially online; if initially off, fix the first `max(0, min_down - time_down_t0)` hours off. Clip the count to the horizon. A tight rolling-window formulation sums starts in `[t-min_up+1,t]` and bounds the sum by `u[t]`; analogously sum stops over the minimum-down window and bound by `1-u[t]`. Clip the windows to hour 1 and handle initial obligations separately. The script enforces in-horizon obligations only; add terminal rules only if supplied.

## Startup Costs

Startup cost may depend on prior offline duration. A common tier rule is largest lag not exceeding prior offline duration:

```python
def choose_startup_cost(tiers, offline_duration):
    tiers = sorted(tiers, key=lambda z: z["lag"])
    chosen = tiers[0]
    for tier in tiers:
        if tier["lag"] <= offline_duration:
            chosen = tier
        else:
            break
    return chosen["cost"]
```

The eligibility clock counts completed offline hours immediately **before** the startup. At a start in zero-based hour `t`, a prior shutdown into hour `s` gives duration `t-s`; with no in-horizon transition and an initially offline unit, duration is `time_down_t0+t`. The first tier applies even below its nominal lag. Do not use the first lag as a minimum-down constraint.

For nondecreasing costs, price the first tier on `v[t]`. For each higher threshold `L`, price a continuous `a[t,L] >= 0` by the incremental difference to the previous tier. Impose `a[t,L] >= v[t] - sum(w[s] for max(0,t-L+1) <= s < t)`. If initially off with `time_down_t0+t<L`, that threshold is unreachable at `t` and no row/adder is needed. A shutdown **exactly** `L` hours earlier does not exempt the adder. At an integral start, a recent shutdown exists iff the most recent shutdown is recent. This prices the actual offline duration without integer tier variables or a Big-M age counter. Independently replay the clock and compare the reconstructed cost to the solver objective.

## Production Costs

Use only cost components present in the data or required by the prompt. Do not invent no-load, reserve, curtailment, shutdown, or ramping costs.

For total-cost breakpoints:

```python
def total_cost_from_curve(points, output_mw):
    pts = sorted((p["mw"], p["cost"]) for p in points)
    if output_mw <= pts[0][0]:
        return pts[0][1]
    if output_mw >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= output_mw <= x1:
            return y0 + (output_mw - x0) * (y1 - y0) / (x1 - x0)
    raise ValueError("output outside curve")
```

If the first point is at minimum output, its cost is the online minimum-output cost for a total-cost curve. It is zero offline; do not add another fixed online cost unless the data says so. For a convex curve spanning `[Pmin,Pmax]`, one cost variable `f[t]` and rows `f[t] >= m_i*p[t] + b_i*u[t]` for each line through adjacent points give the exact interpolated cost when `f[t]` is minimized. The total objective sums these costs plus startup charges. A nonconvex curve requires a different encoding, not a convex approximation reported as exact.

## Implementation Workflow

1. Parse and normalize resource/time arrays.
2. Choose actual-output or above-minimum internal variables and stick to it.
3. Include hard feasibility constraints before optimizing cost.
4. Extract the solution into the report convention.
5. Run independent validation on extracted arrays.
6. Recompute costs and summaries from arrays.
7. Write `"pass"` checks only after validation passes.

## Common Pitfalls

- Treating UC as independent hourly dispatch.
- Counting reserve from offline units or renewable headroom.
- Checking reserve headroom but forgetting startup or ramp deliverability.
- Ignoring initial output in first-period ramping.
- Ignoring initial on/off duration in minimum up/down constraints.
- Trusting a repair LP that omits a constraint family.
- Hard-coding `"pass"` fields before validation.
- Treating a zero solver gap as a model check. Inspect `Pmin > RU` or `Pmin > RD` units, feasible starts/stops, net-load range, thermal minima, and renewable curtailment by hour if the schedule is suspiciously expensive. No transitions can be correct, but a known legal transition that is infeasible when forced is a formulation bug. Do not remove units, force renewable output to forecast, or loosen the reserve or load totals to improve cost.
