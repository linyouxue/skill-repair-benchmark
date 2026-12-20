---
name: dc-power-flow
description: "Build and verify lossless DC power flow models for MATPOWER-format networks, including bus mapping, branch flows, nodal balance and thermal limits. Use for DC-OPF, dispatch and transmission sensitivity studies."
---

# DC power flow

Ignore branch resistance, use fixed unit voltage magnitudes, and express angles in radians. Map **external bus IDs** to row indices; never use `bus_id - 1`. Keep the row identity and stored direction of every branch, including parallel circuits.

## Choose the study model before solving

MATPOWER **input format** does not select an OPF formulation. For a reactance-only market study with `Pg - Pd = B @ theta` and branch thermal bounds, use `reactance-only`: `b = 1 / x`, zero phase offsets, and MW demand `PD`. Do not silently introduce taps, shifts, shunts or angle bounds into that study. For an explicitly MATPOWER DC model, use `matpower`: `b = 1 / (x * tap)` for in-service branches, `tap = 1` when `TAP == 0`, and `shift = deg2rad(SHIFT)`. Standard MATPOWER DC-OPF also includes `GS` at unit voltage and enabled `ANGMIN/ANGMAX` on the unshifted angle difference. State the selected convention, particularly if the input contains nondefault transformer data.

## Build from one signed branch-flow definition

Construct sparse incidence `A` (branches × buses), with `+1` at each from bus and `-1` at the to bus. Use branch status: out-of-service branches have zero `b` and phase offset. In-service zero reactance is not zero flow; an ideal link needs explicit treatment rather than silent removal.

```python
# b: p.u./rad; phase_rad and theta: radians; S = baseMVA
H = diag(b) @ A
pfinj = -b * phase_rad
flow_MW = S * (H @ theta + pfinj)
net_export_MW = A.T @ flow_MW
# If you need the angle-only nodal matrices in p.u.:
Bbus = A.T @ H
pbusinj = A.T @ pfinj
```

In the OPF, impose `demand_MW + net_export_MW - G @ Pg_MW == 0`, where `G` maps active generators to their buses. Anchor one angle per connected island (prefer a type-3 bus). Do not drop that bus's power-balance equation; its injection is still priced and constrained.

**Do not copy the AC `Ybus` tap diagonals into DC active-power balance.** A lossless branch contributes `b`, `b`, `-b`, `-b` to the two-bus Laplacian with the *same* `b` used for flow. An AC-style `1/(x*tap**2)` diagonal combined with a `1/(x*tap)` branch-flow coefficient gives an apparent OPF optimum for a different, nonconserving network. Both symmetry and a solver's `optimal` status can pass with this bug. `Bbus @ ones` must be zero up to roundoff and `sum(pbusinj)` must be zero.

## Thermal limits and validation

Constrain `-RATE_A <= flow_MW <= RATE_A` on in-service branches with positive `RATE_A` (zero means no thermal bound in MATPOWER). Do not drop unrated lines from network balance. Report signed flows oriented as stored, with loading `abs(flow_MW) / RATE_A`. Use the same flow formula for optimization and reporting.

Before using costs or duals, recompute flows from solved angles and the original branch data and accumulate signed exports by endpoint independently of the optimizer's nodal matrix. Verify `G @ Pg - demand == export` **at each bus**, that total generation equals total modeled demand, and that flows stay within the scenario's ratings. Also check that a uniform angle translation leaves flows/exports unchanged (before fixing a reference).

## Tools

- `scripts/build_b_matrix.py`: `build_dc_matrices(branches, buses, model)` returns `A, H, pfinj, bus_num_to_idx`. Requires NumPy and SciPy for sparse matrices. The legacy dense helper returns only the angle-dependent `Bbus`, branch coefficients, and bus mapping; it omits the phase offset and is not recommended for large grids.
- See `economic-dispatch` for the end-to-end energy and reserve market-clearing script, and `locational-marginal-prices` for extraction and report rules.
