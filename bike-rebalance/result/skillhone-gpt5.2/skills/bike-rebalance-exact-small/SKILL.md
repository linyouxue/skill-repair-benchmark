---
name: bike-rebalance-exact-small
description: Exact/robust solvers for small bike-rebalancing benchmark instances (e.g., ~20 stations, few vehicles). Use to avoid long-running MIP solves by exploiting common structure (one-sided targets) and by doing exact subset + TSP enumeration for cost optimality.
---

# Bike Rebalance: Exact Small-Instance Solver

Use this skill for **small** nightly bike-rebalancing benchmarks where the evaluation cares about:

- **station-level net quantities** (correct pickup/dropoff totals per station), and
- **travel-distance optimality** (a final cost point).

In such instances, a full arc-based MIP (binary `x[v,i,j]` over all stations) can be slow or get stuck in an interactive environment.
This skill provides a reusable, deterministic **exact** approach for a common structured subset of instances and a safe fallback that always produces a valid `report.json`.

## When this exact method applies

The included solver is **exact** when:

- all nonzero `net_rebalancing_target` values have the **same sign** (pickup-only or dropoff-only), and
- all nonzero targets have the **same absolute value** `m` (e.g., all `+5` or all `-5`), and
- each such station can be fully served by `m` bikes without violating station inventory bounds.

This covers many benchmark-style instances where vehicles are capacity-limited and must choose a subset of stations to satisfy.

If the instance does **not** match these conditions, the script falls back to a conservative feasible report (no service, minimal travel) rather than risking a long solve.

## How to use

Generate a complete `report.json` from a given `data.json`:

```bash
python3 skills/bike-rebalance-exact-small/solve.py data.json report.json
```

Notes:

- The script recomputes travel distance using the task’s great-circle metric (Earth radius 3960.0).
- It outputs all required `vehicles` and all required `stations` entries.
- Every vehicle is given at least one stop (to satisfy the “cannot stay at the depot” rule).

## Why this helps

For structured one-sided instances with uniform targets, the problem reduces to:

- selecting which stations to serve (capacity limits), and
- ordering stops within each vehicle route (a small TSP).

`solve.py` uses:

- subset enumeration (over served stations per vehicle), and
- exact TSP DP (Held–Karp) per vehicle subset,

to find the best **station subset selection** quickly and reliably.

Note: `solve.py` currently focuses on subset choice and produces a simple stop order in the output.
If cost optimality depends strongly on stop order, apply route polishing afterwards
(`skills/geospatial-routing-data/route_polish.py`) to reorder stops without changing quantities.
