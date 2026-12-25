# ACOPF Base-Case with CasADi + IPOPT

## Purpose
Produce a least-cost, AC-feasible operating point for a power-system case described by a task-provided math model and data, then emit a report.json whose structure, units, and feasibility fields match the task contract. The skill is an ACOPF workflow, not a generic NLP tutorial.

## When to Use
Trigger when a task asks for an AC optimal power flow (or base case / voltage profile / day-ahead feasibility check) with (a) a math-model document fixing the formulation, (b) a case dataset (buses, branches, generators, gencost), and (c) a required JSON report containing objective, dispatch, voltages, loadings, and feasibility metrics.

## Procedure
- Discover: list the working directory; locate the math-model document and the case data file(s); read any column_info or schema notes end-to-end before coding. Record the required report path and schema from the task text.
- Pin conventions (execution anchor): before formulating, extract and print the exact rule from the math-model doc for each of: shunt admittance sign and scale (e.g. (Gs+jBs)/baseMVA on |V|^2), transformer model (T = tap * exp(j*shift) placement and direction), line charging placement (bc/2 at each end vs lumped), angle-difference definition (theta_i - theta_j vs angle(V_i * conj(V_j))), gencost polynomial order and units (MW vs pu, highest-order-first vs lowest-first), loss definition, and whether reserves/ramps appear in the OPF objective or constraints. If a rule cannot be grounded in the doc, mark it UNGROUNDED and stop. Do not import constraints that exist in the data but are absent from the doc.
- Formulate: build CasADi MX variables (Vm, Va, Pg, Qg stacked), nodal P/Q balance as equalities, branch MVA limits as two-sided inequalities (both ends), bus Vm/Va bounds, generator P/Q bounds, and the gencost objective exactly as pinned above. Use per-unit internally; convert at I/O.
- Solve: call ipopt via ca.nlpsol with tol=1e-7, acceptable_tol=1e-5, mu_strategy=adaptive, max_iter>=2000. Run multi-start: data-derived init (clipped to bounds, reference angle fixed) and flat start (Vm=1, Va=0); keep the lowest feasible objective.
- Cross-validate (execution anchor): run an independent reference OPF on the same case using an available library (pandapower runopp, PYPOWER runopf, or equivalent). Compare objective, total active losses, and per-generator Pg within a stated relative tolerance (e.g. 1e-3). If they disagree, revisit the Pin-conventions step before writing the report; do not silently proceed.
- Project and report: snap the solution strictly inside Vm and branch-MVA limits by the solver tolerance so feasibility_check values report true residuals, not tolerance noise. Compute total_cost_per_hour, total_load, total_generation, total_losses, per-bus Vm (pu) and Va (deg), per-generator dispatch with bounds, top-loaded branches with loading_pct and flow at both ends, and feasibility_check fields.
- Verify and write (execution anchor): write report.json, then reload it and assert every required key exists with the correct type and unit, solver_status is reported, and all feasibility_check magnitudes are <= solver tolerance. Abort if any assertion fails.

## Constraints / Pitfalls
- Do not add constraints (reserves, ramps, security) not present in the math-model doc, even if the data file contains the columns.
- Do not hard-code conventions from memory; always re-derive sign/scale/order rules from the current math-model doc and print them.
- Do not report feasibility_check from the raw solver output; project the solution inside bounds first.
- Do not trust a single initialization or a single solver; require multi-start and an independent-library cross-check before finalizing.
- Keep high precision (>=6 decimals) in the JSON; convert radians to degrees and per-unit to MW/MVAr only at the output boundary.
- Bus ids may be non-contiguous; always build an id-to-index map. MATPOWER-style tap=0 means tap ratio 1.0.
- Install CasADi and IPOPT via whatever package manager is available; do not pin versions unless the environment requires it.