---
name: reflow-machine-maintenance-guidance
description: Use to answer reflow equipment maintenance and compliance questions grounded in a handbook, MES logs, thermocouple profiles, and defect records. Routes file-producing compliance requests to the executable toolkit and provides practical triage guidance.
---

# Reflow maintenance and process compliance

For tasks requesting ramp rate, TAL, minimum peak, conveyor feasibility, and best runs in JSON, start with the companion `reflow-profile-compliance-toolkit/SKILL.md`. For the supplied Cox handbook and CSV bundle, run its bundled program with an actual terminal/shell call:

```sh
python3 /work/skills/reflow-profile-compliance-toolkit/scripts/solve_reflow.py --data-dir /app/data --output-dir /app/output
```

Resolve the script relative to the installed toolkit skill if mounted at another path. The solver reads the local PDF itself, including a standard-library fallback if PDF utilities are absent. If the automatic extraction fails, use the toolkit's extraction and manual computation steps. Do not stop after listing inputs or describing how to calculate: success requires verified JSONs at the specified paths, not a pasted command or an analysis-only answer.

## Establish evidence before proposing a change

1. Identify the run, board family and geometry, machine/model, recipe revision, paste and liquidus, actual conveyor speed, loading factor, and inspection lot. Use run IDs for joins and check machine/board identity. Distinguish nominal zone setpoints from measured joint temperatures.
2. Retrieve the actual profile region and limits from the handbook and any qualified product/paste specifications. The Cox handbook's “Typical Profile,” printed p. 3, covers preheat, wetting time and margin above melting; pp. 5–6 cover heating non-uniformity and TC placements; “Size the Oven Properly,” p. 12, separates the minimum line speed from the thermal process speed. Do not substitute values from an example model or solder alloy for run-specific evidence. If the paste/component or machine model is not validated by the documents, surface that limitation.
3. Evaluate TC measurements per run and sensor in time order. Test the maximum in-region rise rate and minimum measured maximum for peak; use interpolated TAL at the run liquidus and check both cold and hot locations. Distinguish missing measurements from an observed violation. Compute limits using full precision, then round the reported values. The toolkit defines the exact representative fields and schemas for these five questions.
4. Check line-feed geometry and thermal dwell separately. With lengths in cm and speed in cm/min, `dwell_s = 60 × effective_heated_length_cm / speed_cm_min`. A minimum time means a maximum speed, not a minimum speed. Only use dwell and chamber specifications that apply to the machine and product; do not replace chamber dwell with wetting time. If either line capacity or thermal capacity is unknown, explain what the reported check can and cannot establish.
5. Join first-pass yield and defect evidence to run metadata when comparing recipes. Use the lot-run summary for FPY, not a sum of overlapping inspection-event counts. A high yield or throughput run is not automatically a qualified recipe.

## Practical triage and verification

- Fast preheat, component cracks or spatter: confirm TC attachment and calibration, compare sampled slopes at different sites, then check preheat temperature control, heat distribution and actual belt speed against the recipe.
- Low peak or short TAL: inspect heavy components and heat-sunk edges; compare loaded versus unloaded profiles and check conveyor calibration, airflow and heater performance before adjusting dwell. A long TAL at light/hot sites may coexist with a passing cold-site TAL, so examine both bounds when qualifying a recipe.
- Conveyor/jam concerns: check travel-direction board length, loading and gaps, actual speed, rail alignment (at operating temperature where applicable), and the validated thermal process speed. Don't increase speed based only on the line-feed calculation.
- Record the affected run IDs, source passage, measured values and test outcomes. Confirm a suspected cause with an instrumented verification run under representative production load, and follow site isolation/service and recipe change-control procedures. Association with a defect code alone is not root-cause confirmation.
