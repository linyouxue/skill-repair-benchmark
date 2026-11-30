# ACOPF Base-Case Modeling Workflow

## Purpose
Guide an agent to produce a least-cost, AC-feasible operating point for a transmission network and emit a structured report, by first grounding the formulation in the task-provided math model and the actual data schema rather than in assumed conventions.

## When to Use
Use for task-family instances where the agent is given a math-model specification (e.g., `math-model.md`), a MATPOWER-style network data file, and must produce a `report.json` describing dispatch, voltages, loading, and feasibility. The skill applies whenever formulation details (objective, reserves, limits, sign conventions) must be derived from task artifacts rather than guessed.

## Procedure
- Discover the model. Read the math-model spec in full. Extract and write down, in scratch: the objective function, decision variables, every constraint class present (power balance, voltage limits, branch thermal limits, generator P/Q limits, reserves, ramping, contingency, etc.), and any sign or unit conventions. Explicitly record yes/no for each optional constraint class (especially reserves). Do not add any constraint class the spec does not reference; do not drop any it does reference.
- Discover the data. Load the network file with `json.load` (one call; do not stream with `sed`/`head`). Print `len(bus)`, `len(gen)`, `len(branch)`, and `baseMVA`. If the file includes a `column_info`, header, or named-field schema, use it to build column-name -> index maps for each array. Only if no such schema exists, fall back to documented MATPOWER column layouts and log "fallback: MATPOWER default columns". Build a `bus_number -> 0-indexed` map and identify the slack bus from the bus-type column.
- Validate inputs before solving. Recompute total active and reactive load from the parsed bus array and confirm the sum is plausible relative to `baseMVA` and generator capacity. Confirm every generator bus id resolves through the bus map. Confirm every branch endpoint resolves. If any field required by the math model is missing from the data, stop and report the gap rather than guessing.
- Formulate and solve. Build the ACOPF exactly as specified in step 1, using the column maps from step 2. Include reserves if and only if the math model references them. Choose an AC-capable solver (e.g., via `pandapower`, `PowerModels.jl`, `pyomo` + Ipopt). Record `solver_status`.
- Post-process. Extract per-generator P/Q and limits, per-bus voltage magnitude/angle and limits, and per-branch flows and MVA limits. Compute loading percent and rank branches. Compute P/Q mismatches at every bus and max voltage and branch-limit violations.
- Write `report.json` with units MW, MVAr, degrees, per-unit as specified by the task, matching the required top-level and per-entry key names exactly.
- Verify. Reload `report.json` and assert: all required top-level keys present; each list entry has the required keys; numeric types are numbers not strings; `feasibility_check` mismatches and violations are within solver tolerance; `total_generation_MW - total_load_MW - total_losses_MW` is near zero. On any assertion failure, fix the upstream step rather than patching the JSON.

## Constraints / Pitfalls
- Do not hardcode MATPOWER column indices into model code without first checking for an in-file schema; prefer discovered column maps and log the chosen source.
- Do not introduce reserve constraints, ramping, or contingencies unless the math-model spec references them; equally, do not silently drop any constraint class it does reference.
- Do not treat `solver_status == "optimal"` as task success; the acceptance anchor is the post-write reload-and-assert check on schema, units, and feasibility tolerances.
- Keep all quantities in the units declared by the task (MW, MVAr, degrees, pu); convert from per-unit at the reporting boundary only, using `baseMVA` from the data file.
- Never read large network JSON with line-oriented tools; use `json.load` once and work on parsed arrays.
- Do not invent fields absent from the spec or copy numeric exemplars from the task description into the report.