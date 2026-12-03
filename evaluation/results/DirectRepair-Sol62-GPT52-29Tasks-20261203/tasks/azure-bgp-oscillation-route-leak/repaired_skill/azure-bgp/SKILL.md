---
name: azure-bgp
description: "Detect BGP route oscillation and valley-free route leaks in Azure Virtual WAN hub topologies. Evaluate each proposed fix by its effect on route preferences and advertisements, then produce the requested report."
---

# Azure BGP oscillation and route leak analysis

Analyze the supplied model offline. Do not change the network. For mitigation, preserve legitimate connectivity: do not count shutting down provider-managed BGP, disabling hub peering, disconnecting links, or restarting gateways or sessions as fixes. Use policy rather than deleting topology edges.

## 1. Load and interpret the inputs

Read the actual JSON files in the requested data directory (normally `/app/data/`). For this task family:

| File | Meaning |
|---|---|
| `topology.json` | `connections` with `from` and `to` ASNs. A single entry can represent a bidirectional adjacency; use the relationships to check this. |
| `relationships.json` | `from`, `to`, `type`, and descriptions of economic relationships. Use these to resolve hub aliases as well as AS roles. |
| `route.json` | Advertised `prefix` and `origin_asn`. The origin need not be the neighbor from which a hub learned the route. |
| `preferences.json` | ASN keys with an explicit `prefer_via` next hop. |
| `local_pref.json` | Default weights by relationship, higher is better. These are rankings of available routes, not evidence of announcements, and do not replace explicit preferences. |
| `route_events.json` | Advertisement evidence: `advertiser_asn`, `source_asn` (learned from), `destination_asn` (sent to), and relationship types from the advertiser's perspective. Use equivalent evidence if another schema is supplied. |
| `possible_solutions.json` | Candidate descriptions, normally an array of strings. Load it when either issue is detected. |

Normalize ASNs (JSON object keys are strings). Check that the origin, next hops, and event endpoints exist in the modeled topology, that each relevant pair is adjacent, and that the relationship records agree with their inverses where both are supplied. In the `from`-role schema, `provider` on `A → B` means **A is B's provider**. Thus at leaker `L`, read the neighbor roles from `source → L` and `destination → L`; if using the opposite orientation, invert provider/customer and leave peer unchanged. Cross-check event roles and note any genuine inconsistency rather than silently swapping them. Do not require duplicate topology links when reciprocal relationships establish the adjacency.

## 2. Detect the two issues independently

**Oscillation:** Build the directed preference graph with edges `ASN → prefer_via`, not the link graph. Follow each chain, tracking the position of each ASN on the current walk. A repeat on the same walk yields `path[first_position_of_repeat:]` (no repeated closing ASN and no feeder nodes). Discover all cycles for use in candidate evaluation. A mutual two-hub preference counts as oscillation in this model; a graph alone does not prove time-series flapping in production.

**Route leak:** Check the observed advertisement direction. A customer-learned or locally originated route can normally be exported to any neighbor. A peer- or provider-learned route can only be exported to a customer. Record each observed violation as `(leaker, source, destination, source_type, destination_type)`. Do not invent a reverse event merely because the peer link or preference is reciprocal. In the Virtual WAN provider-to-peer case, the forbidden action is **a hub learning a route from Virtual WAN and then announcing it to its peer hub**. Normal Virtual WAN transit and advertisement of genuine local/customer routes are not the leak.

## 3. Evaluate candidates as independent policy changes

Start each candidate from the original graph and advertisements. Identify **what changes, at which hub, in which direction, and for which route/source**. Use the two tests below independently; a candidate can pass either, both, or neither. Judge the policy as described, not a stronger policy you could build with the same feature.

- **`oscillation_resolved`:** Require the candidate to change the effective BGP preference or make a route needed by the cycle ineligible, so at least one edge of each relevant cycle disappears or points outside the cycle. Trace the post-change next hops to check for a remaining or replacement cycle. For example, explicitly ceasing to prefer the other hub, or putting an available Virtual WAN path above the peer path at one hub, breaks the two-hub cycle. Removing cycle-dependent feedback by filtering routes learned from the other hub *before they are re-advertised* can also break it: identify which preferred next hop loses the route needed for the loop. Do not assume that banning one class of routes removes a next hop that can still provide eligible routes for the cycle.
- **`route_leak_resolved`:** Require that the offending announcement(s) can no longer be **sent**. Match each event against the policy's advertiser, learned-from neighbor/role, export destination, and prefix scope. For a provider-to-peer event, an outbound rule at the leaker that denies Virtual WAN–learned routes toward the receiving hub passes; an enforced community policy that suppresses that export passes for the same reason. A community tag with no applicable export behavior is insufficient. A filter at the receiving peer can reject the update but cannot stop the leaker sending it. If the input shows violations in both directions, cover both before marking the issue resolved.

Before assigning a `true`, write down the removed/repointed preference dependency or suppressed advertisement. If the issue was not detected, set its resolution flag to `false`; if the proposal is unspecified or only mitigates symptoms, do not give resolution credit.

### Distinguish these easily confused policies

| Proposal | How to evaluate it |
|---|---|
| Explicit BGP preference reversal, or a route hierarchy putting an available non-cyclic path ahead of the peer | Can break the cycle. A ranking change alone does not enforce a valley-free export rule. |
| Filter inter-hub feedback learned from the other hub before re-advertising | In the mutual-preference model, cutting the peer-learned re-advertisements feeding the loop removes the receiving hub's dependency on the sender for that feedback path. Check the direction: filtering at hub A affects the path preferred at hub B. This is not a filter on routes **learned from Virtual WAN**, so it does not block the provider-to-peer event. |
| Block Virtual WAN–learned routes at the leaker's peer egress (including an enforced no-export policy) | Resolves the matching leak. No automatic cycle credit: demonstrate that the removed announcement was needed for the cycle, not merely that it was a leak. |
| Reject peer updates with Virtual WAN in the AS_PATH at the receiving hub | Contains the leak at import, but the sender still advertises it. For oscillation, assess whether rejecting that subset actually removes an effective preference edge; the filter does not reject all peer routes. |
| Prefix allowlist on import | Test the advertised prefix against the actual match (exact prefix vs. more specifics; do not infer semantics from CIDR containment alone). Count a cycle fix only if it removes a route the cycle requires; it is not sender-side suppression. |
| Routing intent that makes Virtual WAN **the only permitted path for inter-hub routes** | Evaluate the stated effect in the abstract topology: requiring all inter-hub **routes** to go only through Virtual WAN replaces direct peer exchange for those routes. Repoint the corresponding preferences to Virtual WAN and exclude the forbidden peer re-advertisements; check both tests on that resulting model. This is stronger than steering **traffic** to a next hop. A forwarding-only policy or bare feature name does not establish control-plane changes. In production confirm the actual controls and propagation behavior. |
| User-defined/static route override that only pins the forwarding next hop | May stabilize forwarding but leaves BGP preferences and advertisements in place. Not a resolution of either control-plane fault as described. |
| Route map or centralized management with no match, direction, or action specified | A mechanism, not a policy. Do not assume it denies the leak or changes route preference. |
| Shorter AS_PATH or MED, ECMP, or waiting for convergence/another AS to change its path | No proven cycle break unless the change actually overrides the relevant preference and yields an acyclic result. Ordinary tie-break changes do not override higher local preference. None of these is an export restriction by itself. |
| RPKI origin validation | A valid-origin route can still be leaked; origin validation does not verify export authorization or remove a preference dependency. |
| Keepalive/hold timer tuning, route dampening, maximum-prefix limits, session resets, or link shutdown | Timing, temporary suppression, or disruption does not rewrite ranking or impose a durable source-specific export rule. Do not award credit for tearing down connectivity. |

For a production recommendation, verify that the Azure resource and connection type support the proposed control. Prefer scoped route selection and export policies that preserve valid reachability. Import validation, routing intent for traffic steering, and UDRs can be operational mitigations; report them separately from a root-cause fix when appropriate.

## 4. Write and verify the deliverable

Use the user's requested JSON schema and path (normally `/app/output/oscillation_report.json`). The example in a format request shows **shape**, not the answer key: for instance, timer tuning does not stop a forbidden advertisement even if shown with an illustrative `true` value. Create the output directory if needed. Use real JSON booleans and integer ASNs.

- `oscillation_detected`: whether the preference graph contains a cycle. `oscillation_cycle`: the ASNs of a detected cycle in traversal order (start at the lowest ASN for deterministic output if unspecified). `affected_ases`: sorted distinct cycle members. Use empty arrays if no cycle exists. If several cycles exist and the schema has one cycle slot, report a deterministic representative there and include all cycle members in `affected_ases`.
- `route_leak_detected`: whether any observed advertisement violates the rule. `route_leaks`: array of unique objects with `leaker_as`, `source_as`, `destination_as`, `source_type`, `destination_type`; empty if none.
- `solution_results`: if either issue exists, include every candidate once using its **exact original string** as the key (including trailing whitespace). Each value has only `oscillation_resolved` and `route_leak_resolved`. If neither issue exists, use `{}` unless the user specifies otherwise.

Read the saved file back as JSON. Check fields and types, candidate keys against the exact input strings, and every positive flag against its corresponding graph or advertisement effect before reporting completion.
