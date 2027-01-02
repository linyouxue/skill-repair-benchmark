---
name: skilltta-task-guidance
description: Reusable workflow for running a base/counterfactual market-clearing study on a MATPOWER-style JSON snapshot, including physical MILP dispatch and LP settlement pricing, then writing a comparison report.
---

## Core patterns to reuse
- Validate inputs early (file exists, target line found, horizon dimensions consistent).
- Keep transformations deterministic (sort bus IDs; define explicit tie-break rules).
- Isolate repeated logic into pure helper functions (run_case(params) -> results).
- Use safe file I/O (`with open(...)`) and write JSON in one shot.

## Scenario isolation & mutation safety (critical for base vs counterfactual)
When you solve a base case and then a counterfactual, **do not let the counterfactual mutate any object that the base case (or its results) still references**.

Common failure modes:
- **In-place edits** to nested structures (e.g., modifying `branch[i][RATE_A]` on a shared `network` dict) cause later solves to “inherit” the wrong limits.
- **Shallow copying** (`dict.copy()`, `list(x)`) is not enough for nested dict/list structures; it can leave inner arrays shared.
- **Reusing the same results containers** (e.g., `base_case["lmp_by_bus"] = lmps` and later overwriting `lmps` for the counterfactual) silently corrupts the base report.
- **Reusing the same optimization model object** across scenarios: many modeling tools store duals/solutions *on mutable constraint/variable objects* that are overwritten on the next `solve()`.

Safe pattern:
- Treat the loaded network as **read-only**.
- For each scenario, create a **fresh deep copy** of the full network data *before* any edits.
- Ensure each scenario returns a **new** report dict/list structure that is not reused.
- Build a **fresh optimization model instance per scenario** (or, at minimum, extract duals/solutions as plain numeric arrays immediately after each solve, before solving the next scenario).

In Python, for MATPOWER-JSON-like nested lists/dicts:
```python
import copy
base_data = load_case("/root/network.json")

base_case_data = copy.deepcopy(base_data)
cf_case_data   = copy.deepcopy(base_data)

# apply upgrade only to cf_case_data
```
If you convert parts to NumPy arrays, still avoid shared state:
- Use `arr.copy()` for arrays.
- Avoid views/slices that alias the original.

If you use a modeling library that stores duals on constraints (common):
- Convert duals to plain `float`/NumPy arrays right after solve.
- Do **not** stash constraint objects and read `.dual` later (it may reflect the last scenario solved).

## Recommended code structure
1. `load_case(path) -> data`
2. `modify_case(data, *, line_upgrade=False) -> data2` (**deep copy + edits; never mutate input**)
3. `solve_physical_milp(data2) -> physical` (commitment + fuel pool + security)
4. `build_settlement_offers(data2, physical) -> offers` (fast-start + avoidable fuel)
5. `solve_settlement_lp(data2, physical, offers) -> settle` (dual prices)
6. `extract_report_fields(data2, physical, settle) -> dict`
7. `compare(base_fields, cf_fields) -> impact_analysis`
8. `json.dump(report, '/app/output/report.json')`

Recommended orchestration:
```python
results = {}
for name, upgrade in [("base_case", False), ("counterfactual", True)]:
    case_data = modify_case(base_data, line_upgrade=upgrade)
    physical  = solve_physical_milp(case_data)
    offers    = build_settlement_offers(case_data, physical)
    settle    = solve_settlement_lp(case_data, physical, offers)
    results[name] = extract_report_fields(case_data, physical, settle)

report = {
  "base_case": results["base_case"],
  "counterfactual": results["counterfactual"],
  "impact_analysis": compare(results["base_case"], results["counterfactual"]),
}
```

## Scenario handling (base vs counterfactual)
- Identify the branch that connects the **task-specified endpoint bus IDs** (either direction). If multiple parallel circuits exist, clarify whether to upgrade all or exactly one (many tasks intend the unique matching row).
- Counterfactual edit: multiply that branch’s intact thermal limit (RATE_A) by the specified factor (e.g., 1.2) for *all periods*.

Implementation notes:
- Apply the upgrade **only** inside `modify_case(...)` on the deep-copied object.
- If you precompute “per-period limits” arrays, keep them scenario-local (one set for base, one for counterfactual).
- Use the expanded intact limit as the basis for emergency limits in outage states.

## Physical dispatch MILP (3-period co-optimization) checklist
### Indexing and mapping
- MATPOWER bus IDs may be non-contiguous. Build `bus_id -> idx` and keep the inverse list for output.
- States = intact + one state per `security.single_outages` entry.
  - In an outage state, remove only the specified (one-based) branch row.

### Variables (typical)
- Generator energy `P[g,t]` (MW) and reserve `R[g,t]` (MW), with `0 <= R <= reserve_capacity` and `P + R <= PMAX`.
- For the switchable `commitment.units` subset:
  - Binary online `u[g,t]` and binary start `v[g,t]`.
- Storage:
  - Charge `Ch[s,t]`, discharge `Dis[s,t]`, energy `E[s,t]`.
- Network per period and state:
  - Voltage angles `theta[bus,t,state]`.
  - Either explicit line flows `F[line,t,state]` or implicit via theta difference.
- Startup fuel pool:
  - Block purchases `q_blk[k]` (continuous), with `Q = sum_k q_blk[k]`.

### DC security-constrained balance
- For each period and each state:
  - Enforce nodal balance at every bus using *shared* injections (generation, storage, fixed load) and *state-specific* flows/angles.
- Fix a reference angle in every state (MATPOWER REF bus where BUS_TYPE==3; otherwise pick a stable fallback).
- DC flow on line l between i and j:
  - `F = baseMVA * (theta_i - theta_j) / x`
  - Ignore taps/phase shifts/losses as instructed.

### Line limits
- Intact state: `|F| <= RATE_A` (after any counterfactual scaling).
- Outage states:
  - For each surviving line: `|F| <= emergency_limit_multiplier * RATE_A` (after scaling).
  - Omit the outaged line entirely.

### Load and cost scaling
- Period load: `PD_scaled = PD * load_factors[t]` (preserve sign convention in file).
- Multiply all $/MWh terms by period duration hours to get $ in the objective.
- Requested total cost field is average $/hour:
  - `total_cost_dollars_per_hour = objective_total_dollars / sum(hours)`

### Reserve requirement
- Enforce per period (not per state unless explicitly stated otherwise):
  - `sum_g R[g,t] >= reserve_requirement[t]`
- Storage provides no reserve.

### Commitment rules (switchable units)
- Initially offline; each unit can run for at most one contiguous block:
  - `sum_t v[g,t] <= 1`
  - Link starts to online: `u[g,t] - u[g,t-1] <= v[g,t]` with `u[g,0]=0`
- Minimum run hours if started:
  - `sum_t u[g,t] * hours[t] >= minimum_run_hours * sum_t v[g,t]`
- Offline implies `P=R=0`.
- When online, replace PMIN with `online_min_mw`.
- Startup/shutdown energy caps:
  - First online period: `P <= startup_max_mw`
  - Online period immediately followed by offline: `P <= shutdown_max_mw`
  - If both apply (single-period run), cap by the tighter value.
- Start slot limit per period:
  - `sum_g v[g,t] + station_start[t] <= max_starts_per_period[t]`

### Ramping
- Compute midpoint-to-midpoint gap between adjacent periods:
  - If `hours[t]` are durations, then `dt(t,t+1) = hours[t]/2 + hours[t+1]/2`.
- For non-commitment generators: enforce ramps across all adjacent periods.
- For commitment.units: enforce ramps only between adjacent periods where the unit is online in both.

### Storage dynamics
- `0 <= Ch, Dis <= power_mw`.
- Energy update over a period of duration h:
  - `E[t+1] = E[t] + h * (Ch * eta_charge - Dis / eta_discharge)`
- Enforce initial and final stocks and bounds `[0, energy_mwh]`.
- Throughput fee: apply to both grid-side MWh charged and discharged.

### Additional peaking station + shared startup fuel
- Station available only in period 2; may be off or select exactly one mode.
- If a mode is selected:
  - It consumes one start slot in period 2.
  - Output is between mode min/max in period 2 and zero otherwise.
- Startup pool lots Q:
  - Sum lots from each started commitment unit (including delayed lots if start after period 1) plus station mode lots.
- Pool cost function C(Q): cheapest blocks filled first.
  - In MILP: model via `q_blk[k]` with upper bounds and linear cost.

## Settlement/pricing LP checklist
- Fix the physical commitment schedule (u/v decisions), selected station mode, and startup quantities (lots consumed by each started resource).
- Re-optimize only continuous decisions (P, R, storage, angles/flows) under the settlement offers.

### Avoidable fuel cost computation (key settlement nuance)
- Let C(q) be the pool bill for total lots q computed by greedily filling price blocks.
- With physical Q fixed, for each started resource i withdrawing q_i lots:
  - `avoidable_i = C(Q) - C(Q - q_i)`
- Do not allocate the total pool bill proportionally; only the avoidable amount enters the settlement offer adjustments.

### Fast-start unit offer conversion
For each online generator with `fast_start == true`:
- Lower its online minimum to 0.
- Replace its startup and no-load charges with a per-MWh adder added to its linear energy offer:
  - `adder = (startup_cost + total_no_load_cost + avoidable_fuel_cost) / (PMAX_nameplate * online_hours)`
- Apply the modified offer in all its online periods.
- Preserve startup/shutdown energy caps.

### Station mode settlement offer
If a station mode is selected:
- Keep min/max MW (period 2 only).
- Replace station start charge with an energy offer adder:
  - `adder = (mode_start_usd + avoidable_fuel_cost) / (mode_max_mw * hours_period2)`
- Add this to the station’s `energy_usd_mwh`.

## Extracting prices efficiently (LMPs + reserve MCP)
- Prefer dual-based prices over per-bus perturbation solves (thousands of resolves is slow).
- LMP definition here: marginal increase in optimized settlement cost for an infinitesimal extra MW of load in period 2 applied at that bus, identically in every network state.
  - If balance constraints are in MW and settlement objective is in dollars, balance duals are typically $/MW for that period.
  - Convert to $/MWh by dividing by the period-2 duration hours.
  - Because the same load change is applied in every state, sum the period-2 balance duals across states before converting.
- Sign convention varies by formulation. Always validate by perturbing one bus with a tiny epsilon MW and confirming:
  - `LMP ≈ (objective_eps - objective_base) / (epsilon * hours_period2)`
- Reserve MCP for period 2: dual of the reserve requirement constraint for period 2, converted to $/MWh by dividing by period-2 hours (again verify sign once).

## Binding lines and congestion relief flags
- Use PHYSICAL run results (not settlement) for binding lines.
- In the intact state, period 2:
  - compute each branch flow and compare to intact limit.
  - binding if `abs(flow) >= 0.99 * limit`.
- Congestion relief flag: true if the upgraded target line is NOT binding in counterfactual.

## Report assembly (deterministic + schema-safe)
- Output exactly one LMP entry per native bus ID; sort ascending by bus ID.
- Avoid accidental list/dict reuse between scenarios:
  - Build `lmp_by_bus` as a fresh list of fresh dicts per scenario.
  - Do not assign `base_case["lmp_by_bus"] = counterfactual["lmp_by_bus"]` (even temporarily).
- For top 3 LMP drops:
  - `drop = base_lmp - cf_lmp` (sort descending, tie-break by bus ascending)
  - `delta` field should be `cf_lmp - base_lmp` (negative when price drops).
- Write `/app/output/report.json` atomically with `json.dump` to avoid partial outputs.

## Post-run sanity checks (recommended before writing `report.json`)
These checks catch the most common “scenario mirroring” bugs early.

1) **Verify the network edit is scenario-local**
- Confirm the upgraded line’s `RATE_A` differs between base and counterfactual case objects.
- Confirm other branch limits are identical (unless intentionally changed).

2) **Verify the two LMP vectors are not accidentally identical**
- Compute `max_abs_delta = max(abs(base_lmp[b]-cf_lmp[b]) for b in buses)`.
- If `max_abs_delta == 0` (or extremely tiny), you likely reused objects or solved the same scenario twice.

3) **Spot-check via perturbation** (optional but robust)
- Pick one bus, add +ε MW load in period 2, resolve settlement, and confirm the objective change matches your dual-based LMP.
