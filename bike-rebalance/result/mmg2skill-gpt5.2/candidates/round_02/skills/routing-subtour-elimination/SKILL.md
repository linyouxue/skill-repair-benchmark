---
name: routing-subtour-elimination
description: Prevent disconnected station-only cycles in routing MIPs (VRP/TSP-style)
  by adding subtour-elimination constraints (MTZ, flow-based, or DFJ cuts) and validating
  extracted routes.
---

## Steps
1. Start from a standard arc formulation with binary `x[v,i,j]` over arcs from `{START}∪stations` to `stations∪{END}` (typically excluding `(START,END)` if vehicles must visit at least one station).
2. Add the base per-vehicle route constraints:
   - one arc leaves `START` and one arc enters `END`;
   - for each station `i`: `incoming[v,i] == outgoing[v,i]` and `outgoing[v,i] ≤ 1`.
3. Add a subtour-elimination method whenever stations are optional/selected:
   - **MTZ order constraints** (compact, easy default for ~20 stations): for each vehicle `v` and station `i`, create order `u[v,i] ∈ [0,n]` and link to visit `visit[v,i] ∈ {0,1}`:
     - `u[v,i] >= visit[v,i]` and `u[v,i] <= n * visit[v,i]` (so unvisited ⇒ `u=0`, visited ⇒ `u≥1`)
     - for every station-to-station arc `(i→j)` with `i≠j`:
       `u[v,i] + 1 <= u[v,j] + n * (1 - x[v,i,j])`
   - or **single-commodity connectivity flow** (stronger LP relaxation; good when you need proven optimality fast).
4. If using iterative DFJ cuts (when callbacks are inconvenient):
   - solve;
   - detect any station-only cycles not containing `START`;
   - add the violated cut `∑_{i∈S, j∈S, i≠j} x[v,i,j] ≤ |S|-1`;
   - re-solve until no cuts are added.
5. Extract each vehicle route by *following selected arcs from `START` to `END`* (do not sort visited stations), and fail fast if you detect:
   - a missing outgoing arc from a visited node,
   - a repeated station in the extracted sequence,
   - a cycle that never reaches `END`.

## Expected Result
Every vehicle’s selected arcs form exactly one depot-connected path from `depot_start` to `depot_end`, with no disconnected subtours.
