# End-node semantics, reachability validation, and deterministic export

Use this chapter when a dialogue-graph spec includes an `End` node, requires reachability from the first/root node, or evaluates exported JSON with strict structural comparisons.

## 1) Pick one End convention (branch)

### Branch A — `End` is an explicit node (recommended when spec says “the node End”)

- Add a node with `id="End"`.
- Require all edge targets to exist in `nodes` (no special-casing).
- Ensure `End` has no outgoing edges.

### Branch B — `End` is a virtual sink (only when spec explicitly allows it)

- Allow edges to target `"End"` even if `End` is not in `nodes`.
- Do **not** serialize `End` as a node.
- Visualization should still be consistent: either render a virtual sink only when referenced, or omit it entirely.

If you cannot tell which branch applies, default to Branch A.

## 2) Implement/verify validation checks

Validation should include:
1. **Endpoint existence** (per spec): every `edge.source` and `edge.target` is a known node id (except virtual sinks if Branch B).
2. **Reachability**: all nodes must be reachable from the first/root node.
3. **End constraints**: `End` is reachable (if it exists) and has no outgoing edges.

Runnable example (Python) showing endpoint + reachability validation with an End convention:

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Node:
    id: str

@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    text: str = ""


def validate(nodes: list[Node], edges: list[Edge], *, root_id: str, end_id: str = "End", end_is_explicit: bool = True):
    node_ids = {n.id for n in nodes}

    # Branch: endpoint existence rule
    for e in edges:
        if e.source not in node_ids:
            return False, f"missing source node: {e.source}"
        if end_is_explicit:
            if e.target not in node_ids:
                return False, f"missing target node: {e.target}"
        else:
            if e.target != end_id and e.target not in node_ids:
                return False, f"missing target node: {e.target}"

    # Reachability from root
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for e in edges:
        if e.source in adj and (e.target in node_ids):
            adj[e.source].append(e.target)

    seen = set()
    stack = [root_id]
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in node_ids:
            continue
        seen.add(cur)
        stack.extend(adj.get(cur, []))

    unreachable = sorted(node_ids - seen)
    if unreachable:
        return False, f"unreachable nodes: {unreachable}"

    # End constraints (only meaningful when explicit)
    if end_is_explicit and end_id in node_ids:
        if any(e.source == end_id for e in edges):
            return False, f"End has outgoing edges"

    return True, "ok"
```

## 3) Deterministic export

When exporting a dict/JSON, emit nodes and edges in a stable order.

Runtime branch:
- If the evaluator compares JSON as sets (order-insensitive), stable ordering is optional.
- If the evaluator compares JSON structures (common in unit tests), stable ordering is required.

Runnable example:

```python
import json


def to_dict_deterministic(nodes, edges):
    # Choose a stable key; ids are usually sufficient.
    nodes_sorted = sorted(nodes, key=lambda n: n.id)
    edges_sorted = sorted(edges, key=lambda e: (e.source, e.target, e.text))
    return {
        "nodes": [vars(n) for n in nodes_sorted],
        "edges": [vars(e) for e in edges_sorted],
    }


def to_json_deterministic(nodes, edges):
    data = to_dict_deterministic(nodes, edges)
    return json.dumps(data, ensure_ascii=False, indent=2)
```

## 4) Verification checklist (and what to do if it fails)

1. **End convention check**: search for any place that special-cases `End`.
   - If Branch A (explicit End): remove special-casing and require `End` in nodes.
   - If Branch B (virtual End): ensure export omits `End` and visualization only renders it when referenced.
2. **Reachability check**: run validation; if it reports unreachable nodes:
   - Corrective action: either add missing edges to connect them from the root, or delete the unreachable nodes (whichever matches the spec).
3. **Determinism check**: export twice from the same logical graph and diff.
   - If the outputs differ: sort nodes/edges on export (and/or ensure you’re not iterating over a non-deterministic container).
