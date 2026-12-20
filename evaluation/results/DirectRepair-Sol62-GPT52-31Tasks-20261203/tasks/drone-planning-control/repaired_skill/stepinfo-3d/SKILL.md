---
name: stepinfo-3d
description: Use when evaluating simulated point-to-point quadrotor responses, writing the exact step-response JSON schema, or verifying per-sample 3D position tracking.
---

# 3D step-response metrics

Use `stepinfo_3d` in `position-controller-trajectory-planner/scripts/generate_results.py`. Compute from the **actual integrated** position samples, including the initial and terminal samples, on the same time grid as the plan. Let `target` be the command goal, `d[k]=||actual[:3,k]−target||₂` and `d0=d[0]`. This handles descent and mixed-axis travel without choosing a dominant axis or using distance traveled as a substitute for distance remaining.

For this task use the bundle's radial step-response convention:

| Field | Definition |
|---|---|
| `RiseTime` | First sample time with `d[k] <= 0.1*d0` (time to reach 90% of the step by residual distance). |
| `SettlingTime` | Last sample time outside `d[k] <= 0.02*d0`. |
| `Overshoot_pct` | `100 * max(d[first_entry:]) / d0`, from **first entry** into the 2% settling band. |
| `SteadyStateError` | Last sample's Euclidean distance to the target, in metres. |

For no 90% crossing or no settling by the last sample, the time field gives the observed horizon, not a fabricated zero-time response. If the settling band is never entered, radial overshoot is zero by convention, **not** evidence the system performed well. When `d0` is effectively zero (nominal hover), use `0.0` for rise, settling and percent overshoot, and still compute final error and check per-sample drift.

This radial overshoot measure can approach 2% even on a monotone approach. Independently check conventional directional overshoot as well: for `delta=goal−start`, take `100*max(0,max_k delta·(actual[:3,k]−goal))/||delta||²` for a nonzero step. It catches a large target crossing even if the vehicle skipped the radial band. Do not replace the documented JSON definition silently or pick whichever convention passes.

Write only these five keys to `metrics_3d.json`:

```json
{
  "mode": "takeoff",
  "RiseTime": 1.23,
  "SettlingTime": 2.45,
  "Overshoot_pct": 3.1,
  "SteadyStateError": 0.01
}
```

Use finite numbers and the parsed lowercase mode. JSON does not allow NaN or infinity. Keep `max_k ||actual[:3,k]−planned[:3,k]||₂` as a separate diagnostic, not an extra schema key. `<0.05 m` at **every** sample, `<0.05 m` final error, `<5%` overshoot and feasible planned acceleration are separate conjunctive checks. The verifier starts from the command file list and recomputes metrics from written artifacts; merely checking the JSON's own declarations can miss bad/missing runs.
