---
name: dialogue-graph
description: Build, validate, visualize, and serialize dialogue graphs with consistent End-node semantics, reachability checks, and deterministic export.
---

# Dialogue Graph Skill

This skill provides a `dialogue_graph` module to build valid dialogue trees/graphs.

## Spec alignment before you edit

1. Read the task’s formal constraints (required fields, allowed node/edge shapes, reachability, ordering expectations).
2. Choose and record one End convention, then apply it everywhere (validation, export, visualization).
3. Treat the first/root node as the reachability source; ensure every node is reachable from it.
4. Make serialization deterministic (stable ordering) so tests that compare JSON structures don’t fail on incidental insertion order.

Read references/end-reachability-export.md when the spec mentions an End node, reachability from the first node, or strict JSON comparisons.
Skip when you are only doing in-memory traversal and never validating/exporting.

## When to use

* **Script Parsers**: When converting text to data.
* **Dialogue Editors**: When building tools to edit conversation flow.
* **Game Logic**: When traversing a dialogue tree.
* **Visualization**: When generating visual diagrams of dialogue flows.

## How to use

Import the module:
```python
from dialogue_graph import Graph, Node, Edge
```

### 1. The `Graph` Class
The main container.

```python
graph = Graph()
```

### 2. Adding Nodes
Define content nodes.

```python
# Regular line
graph.add_node(Node(id="Start", speaker="Guard", text="Halt!", type="line"))

# Choice hub
graph.add_node(Node(id="Choices", type="choice"))
```

### 3. Adding Edges
Connect nodes (transitions). Prefer “targets must exist” unless the spec explicitly allows virtual sinks.

```python
# Simple transition
graph.add_edge(Edge(source="Start", target="Choices"))

# Choice transition (with text)
graph.add_edge(Edge(source="Choices", target="End", text="1. Run away"))
```

Decision rule: If an edge references a node id, create that node (including `End`) unless the spec explicitly allows missing targets.

### 4. Export
Serialize to JSON format for the engine. Use deterministic ordering for reproducibility.

```python
data = graph.to_dict()
# returns {"nodes": [...], "edges": [...]}
json_str = graph.to_json()
```

Decision rule: If tests compare JSON as data (not as a set), sort nodes/edges by a stable key before exporting.

### 5. Validation
Check for integrity (existence + reachability).

```python
errors = graph.validate()
# Returns list of strings, e.g., ["Unreachable node: 'X'", "Edge 'A'->'B' points to missing node 'B'"]
```

### 6. Visualization
Generate a PNG/SVG graph diagram.

```python
# Requires: pip install graphviz
# Also requires Graphviz binary: https://graphviz.org/download/

graph.visualize('dialogue_graph')  # Creates dialogue_graph.png
graph.visualize('output', format='svg')  # Creates output.svg
```

The visualization includes:
- **Diamond shapes** for choice nodes (light blue)
- **Rounded boxes** for dialogue nodes (colored by speaker)
- **Bold blue edges** for skill-check choices like `[Lie]`, `[Attack]`
- **Gray edges** for regular choices
- **Black edges** for simple transitions

### 7. Loading from JSON
Load an existing dialogue graph.

```python
# From file
graph = Graph.from_file('dialogue.json')

# From dict
graph = Graph.from_dict({'nodes': [...], 'edges': [...]})

# From JSON string
graph = Graph.from_json(json_string)
```

## Common pitfalls

- Mixing End conventions (treating `End` as virtual in validation but always drawing/exporting it) creates mismatches between JSON, validation, and diagrams.
- Validating only local edge endpoints misses global constraints (e.g., unreachable nodes from the first/root node).
- Assuming insertion order is “good enough” can break strict tests; export with stable ordering when output is compared structurally.
