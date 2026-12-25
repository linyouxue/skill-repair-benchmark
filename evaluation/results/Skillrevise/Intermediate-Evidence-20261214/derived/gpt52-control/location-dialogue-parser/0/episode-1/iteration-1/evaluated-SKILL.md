```json
{
  "verifier_contract": {
    "required_output_paths": [
      "/app/dialogue.json",
      "/app/dialogue.dot"
    ],
    "required_schemas": [
      {
        "artifact": "/app/dialogue.json",
        "format": "json",
        "schema": {
          "type": "object",
          "required_keys": ["nodes", "edges"],
          "nodes_item_keys": ["id", "text", "speaker", "type"],
          "edges_item_keys": ["from", "to", "text"],
          "node_type_allowed": ["line", "choice"]
        },
        "notes": "Edges must use keys {from,to,text} (not source/target). Nodes must include id,text,speaker,type."
      },
      {
        "artifact": "/app/dialogue.dot",
        "format": "dot",
        "schema": {
          "type": "text",
          "must_start_with": "digraph",
          "must_reference_node_ids": true
        },
        "notes": "DOT is required as a text visualization artifact; do not require Graphviz binaries."
      }
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "All nodes must be reachable from the first node.",
      "All edge targets must exist except the last node (verifier-specific; treat as a strict preflight with a single, explicit exception rule).",
      "Multiple paths may lead to node id 'End'.",
      "parse_script(text: str) must exist in solution.py and return the graph as a dict/object compatible with the required JSON."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Output schema mismatch for edges (source/target vs from/to) and missing required on-disk artifacts",
        "actual_behavior": "Skill guidance uses Edge(source,target) and exports via to_json()/visualize() producing PNG/SVG, not guaranteed to write /app/dialogue.json and /app/dialogue.dot with required keys.",
        "likely_cause": "Wrong abstraction level (library-centric API) and missing verifier-aligned export/schema checks.",
        "failure_type": {
          "primary": "schema",
          "secondary_tags": ["output_format_mismatch", "missing_verifier_alignment"]
        }
      },
      {
        "check": "End handling convention not specified",
        "actual_behavior": "Skill treats missing targets as generic errors; task allows a special-case around the last node and supports multiple paths to 'End'.",
        "likely_cause": "Missing explicit rule for referenced-but-undefined terminal id 'End' and how validation should treat it.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": ["missing_verifier_alignment", "wrong_abstraction_level"]
        }
      },
      {
        "check": "Environment/tool mismatch for visualization",
        "actual_behavior": "Skill suggests installing graphviz and rendering PNG/SVG; task requires a DOT text file and environment may not have Graphviz binaries.",
        "likely_cause": "Visualization step not grounded in required artifact; no fallback for missing external tools.",
        "failure_type": {
          "primary": "environment",
          "secondary_tags": ["missing_environment_grounding"]
        }
      }
    ],
    "actual_behavior": "Procedure encourages using an internal Graph/Node/Edge API and optional visualize(), without enforcing the benchmark's file outputs, schemas, or End convention.",
    "likely_cause": "Missing verifier-contract alignment and missing post-write schema/path checks; visualization guidance depends on non-required tools; edge schema mismatch.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": ["schema", "environment"]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Conceptual separation of node types (line vs choice).",
      "Providing a validate() concept (integrity checking) is useful if aligned to the benchmark contract."
    ],
    "successful_choices_to_keep": [
      "Keep describing nodes with id,text,speaker,type and edges with optional text labels.",
      "Keep a visualization section, but shift it to DOT text export as the primary artifact."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No prior revision attempts in this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "After writing /app/dialogue.json, reload it and assert required top-level keys, per-item keys, and allowed node types; then confirm /app/dialogue.dot exists and is non-empty and starts with 'digraph'.",
      "evidence": "A successful reload/parse with no missing keys; dot file begins with 'digraph' and references at least the first node id.",
      "placement": "End of Export section (required pre-completion checkpoint)."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher pass rate by aligning edge schema, required output paths, DOT artifact, and End convention; reduces false confidence by adding verifier-visible post-write checks.",
    "expected_failed_assertions_reduced": [
      "Output artifact missing or written to wrong path",
      "Edges serialized with wrong field names",
      "DOT visualization artifact missing or in wrong format",
      "Failures due to missing/ambiguous End handling"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: dialogue-graph
description: A library for building, validating, visualizing, and serializing dialogue graphs. Use this when parsing scripts or creating branching narrative structures.
---

# Dialogue Graph Skill

This skill provides a `dialogue_graph` module to build dialogue graphs that can be validated, exported as JSON, and visualized as DOT.

## When to use

*   **Script Parsers**: When converting text to data.
*   **Dialogue Editors**: When building tools to edit conversation flow.
*   **Game Logic**: When traversing a dialogue tree/graph.
*   **Visualization**: When generating a DOT diagram of dialogue flows.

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
graph.add_node(Node(id="Choices", speaker="", text="", type="choice"))
```

Node constraints you must enforce before export:
- Every node has string fields: `id`, `text`, `speaker`, `type`.
- `type` is either `"line"` or `"choice"` (no other values at export time).
- Node ids are unique.

### 3. Adding Edges
Connect nodes (transitions).

Internal edges may use library field names (for example `source/target`), but the exported artifact must use the required JSON edge schema with keys:
- `"from"` (source node id)
- `"to"` (target node id)
- `"text"` (label, may be empty string)

```python
# Simple transition
graph.add_edge(Edge(source="Start", target="Choices", text=""))

# Choice transition (with text)
graph.add_edge(Edge(source="Choices", target="End", text="1. Run away"))
```

Hard rules before export:
1. Do not export edges with keys `source` or `target`. Map them to `"from"` and `"to"`.
2. For each edge, both `"from"` and `"to"` are non-empty strings.
3. Every `"from"` must reference an existing node id.

End convention (required):
- Scripts often reference a terminal node id `"End"`.
- If any edge targets `"End"` and there is no explicit node with id `"End"`, create it exactly once before validation/export:
  - `Node(id="End", speaker="", text="", type="line")`
- This keeps edge targets resolvable without guessing additional content.
- Multiple edges may target `"End"`.

### 4. Export
Export must produce verifier-visible artifacts (JSON and DOT text). Do not rely on PNG/SVG rendering or external Graphviz binaries.

Required JSON shape at export time:
```json
{
  "nodes": [{"id":"","text":"","speaker":"","type":""}],
  "edges": [{"from":"","to":"","text":""}]
}
```

Export checklist (do in this order):
1. Discover output locations from the task or caller (do not invent alternate paths). If the task specifies exact paths, write exactly there.
2. Ensure the first node is well-defined (the first parsed section/node you create is the start node).
3. Apply the End convention above.
4. Validate graph integrity (see Validation below).
5. Write JSON to the required path (for example `/app/dialogue.json`).
6. Write DOT text to the required path (for example `/app/dialogue.dot`).

DOT export requirements:
- Emit a plain DOT string starting with `digraph`.
- Include one node statement per node id and one directed edge per edge.
- Use the edge label from `"text"` when non-empty; otherwise omit the label.
- Do not require calling external `dot` or rendering binaries.

Example DOT patterns (illustrative only):
- `digraph Dialogue {`
- `"Start" -> "Choices";`
- `"Choices" -> "End" [label="1. Run away"];`
- `}`

Post-write checkpoint (required execution anchor):
- Reload the JSON you just wrote and assert:
  - Top-level keys `nodes` and `edges` exist and are lists.
  - Each node has keys `id,text,speaker,type` and `type` is in `{"line","choice"}`.
  - Each edge has keys `from,to,text` (not `source/target`) and `from/to` are strings.
- Read the DOT file you just wrote and assert:
  - File exists, is non-empty, and begins with `digraph`.

If any assertion fails, do not claim completion; fix the exporter/mapping and re-run the checkpoint.

### 5. Validation
Validation must align with the benchmark constraints, not just internal consistency.

Minimum validations to run before export:
1. Reachability: all nodes are reachable from the first node.
   - Run a traversal from the first node following outgoing edges.
   - If unreachable nodes exist, either (a) remove them if they are truly orphaned artifacts of parsing, or (b) add missing edges only if the script actually specifies them (do not guess).
2. Edge targets: every edge target should exist as a node id after applying the End convention.
   - Do not silently allow missing targets other than the explicit End convention above.
3. Edge sources: every edge source exists.

If validation reports errors, stop and correct parsing/build steps; do not export partial artifacts.

### 6. Visualization
Primary visualization output is DOT text (a `.dot` file). Rendering to images is optional and must never be required.

```python
dot_str = graph.to_dot()  # Prefer a method that returns DOT text
# Write dot_str to the required .dot path.
```

Optional (only if tools are present and explicitly requested by the caller):
- Render DOT to PNG/SVG using Graphviz binaries.
- If Graphviz is missing, fall back to writing DOT only.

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

When loading external JSON, validate schema immediately:
- Nodes must have `id,text,speaker,type`.
- Edges must have `from,to,text`.
- Reject or repair (with explicit mapping) any `source/target` edges before using them.