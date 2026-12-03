---
name: locational-marginal-prices
description: "Extract, validate and compare load and spinning-reserve sensitivity prices from DC-OPF duals, including the correct sign and MW scaling. Build market counterfactual reports."
---

# Market prices and congestion impact

## Read the dual in physical units

LMP is the derivative of minimized cost ($/h) with respect to one additional **MW of demand** at the bus. In CVXPY a dual multiplies `lhs - rhs` for an equality as written. Write balance with demand on the positive side and in MW to read the price directly:

```python
balance = (demand_MW + net_export_MW - G @ Pg_MW == 0)
reserve = (reserve_requirement_MW - cp.sum(Rg_MW) <= 0)
# Include both in the problem; solve and audit feasibility first.
lmps = balance.dual_value           # one $/MWh value per bus row
reserve_mcp = reserve.dual_value    # $/MWh for the 1-hour reserve product
```

For `G @ Pg_pu - demand_MW/baseMVA == net_export_pu`, the price is **`-dual / baseMVA`**. With demand positive and balance in p.u., it is `+dual / baseMVA`. Never multiply a p.u. balance dual by `baseMVA` to price a one-MW demand increment. If the objective was divided by a scale factor, undo that scaling separately. For a reserve requirement with reserves in MW, no `baseMVA` conversion is used. A slack requirement has zero shadow price; don't assume it is zero just because no explicit reserve offer cost is given. Never substitute zeros for unavailable duals.

Sanity-check on a one-bus system with a single unconstrained $25/MWh generator: increasing demand by 1 MW raises cost by $25, regardless of `baseMVA`. For a more general diagnostic, compare a small demand/RHS perturbation to the reported dual, allowing for degeneracy or different active sets at a kink. Legitimate negative LMPs are possible; do not clip them.

## Report the controlled comparison

Use `economic-dispatch/scripts/clear_market.py` for the standard two-case report and `dc-power-flow` for the signed flow convention. Keep the following keys when requested:

- `base_case`, `counterfactual`: `total_cost_dollars_per_hour` (evaluated from optimal dispatch and any designated offer costs), `lmp_by_bus` (`bus`, `lmp_dollars_per_MWh` for every bus using external IDs), `reserve_mcp_dollars_per_MWh`, `binding_lines` (`from`, `to`, signed `flow_MW`, `limit_MW`). Include each rated in-service branch with **unrounded** `abs(flow) / limit >= 0.99`; this definition includes near-limit lines with zero thermal shadow price.
- `impact_analysis`: `cost_reduction_dollars_per_hour` = base minus counterfactual. `buses_with_largest_lmp_drop`: join by external bus ID, take up to three actual drops with the most negative `delta = cf_lmp - base_lmp`, then break ties by bus ID. Include `bus`, `base_lmp`, `cf_lmp`, and `delta`, preserving enough precision for internal consistency. `congestion_relieved`: for the user's counterfactual flag, true exactly when the **adjusted branch** is below 99% in the counterfactual, regardless of other binding lines. The narrative should only say it *stopped* binding if it also met the threshold in the base case.

Verify the file has finite numbers, covers the same buses in both cases, uses the modified limit for the target in the counterfactual, and compares matched cases. Do not rank rounded-to-cents prices; small real changes can otherwise be lost or reordered. Keep network-wide conclusions separate from the target-line flag: congestion and price separation may persist elsewhere.
