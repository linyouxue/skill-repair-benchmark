# OR-Tools Paired Pickup-And-Delivery Routing

## Purpose
Model OR-Tools PDPTW / dial-a-ride / paratransit problems where each job has a paired pickup and dropoff that must share a vehicle, respect precedence, and honor customer time windows, with correct handling of connected request sets (multi-leg passengers, care plans, shipments).

## When to Use
Apply after the base routing model has a time dimension and before solving, whenever jobs come in pickup/dropoff pairs. Do not fire this skill for single-stop VRPs or problems without pairing semantics.

## Procedure
- Discover the contract: read the problem's data file for window conventions, service-time placement, group/all-or-none rules, and the exact output path and schema. Do not guess.
- For every job: `routing.AddPickupAndDelivery(p, d)`; add same-vehicle equality on `VehicleVar` and `CumulVar(p) <= CumulVar(d)` on the time dimension. Apply the stated window formula to the customer-promised event; put service time on outgoing transits unless the statement says otherwise.
- Choose grouping mode for connected request sets:
- Hard (all-or-none domain): tie pickups with a shared group-active boolean or `Active(p_i) == Active(p_j)` for all pairs in the set. This makes the solver objective equal the enforced served-trip count.
- Soft (partial sets admissible): group pickups in one disjunction with `max_cardinality = len(set)` and penalty `len(set) * request_penalty`; add dropoffs as zero-penalty optional.
- Postprocess to fixpoint: extract routes, drop trips whose group is incomplete, rebuild each affected route by reconnecting kept stops between its original depot start/end, re-simulate arrivals/loads from scratch, recheck window/depot-return/load feasibility, and recheck group completeness. Repeat until no partial groups and no infeasible routes remain.
- Write only the fields the schema requires to the exact output path; re-open the file and assert required keys and that counted trips all have paired pickup+dropoff on the same route with pickup first.

## Constraints / Pitfalls
- Never count a trip whose group is incomplete after postprocess; the search objective is not the enforced served count unless hard grouping is used.
- Dropping one route can make other groups partial; the postprocess must iterate to fixpoint, not run once.
- Do not reuse pre-prune arrival times, loads, or feasibility flags on rebuilt routes; re-simulate.
- Do not invent output paths, schema fields, or window conventions; ground them in the task's data file.