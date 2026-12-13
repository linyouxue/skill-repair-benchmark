---
name: dialogue-graph
description: Parse bracketed branching-dialogue scripts into validated JSON and Graphviz DOT, or build, validate, and visualize dialogue graphs programmatically.
---

# Dialogue Graph Skill

Use the bundled `scripts/dialogue_graph.py` for script parsing, dialogue editors, game traversal, and visualization. It is a standalone Python 3.10+ module; JSON and DOT export require no third-party packages.

## Deliver a script parser

For tasks that provide `/app/script.txt` and request `/app/solution.py`, copy the bundled script from this skill’s directory and run it:

```sh
cp scripts/dialogue_graph.py /app/solution.py
python3 /app/solution.py
```

This produces `/app/dialogue.json` and `/app/dialogue.dot`. The copied module exposes `parse_script(text: str)` for direct import. It returns a dictionary with `nodes` (`id`, `text`, `speaker`, `type`) and `edges` (`from`, `to`, `text`); invalid input raises `ValueError`. Importing it does not read or write files. Use `--input`, `--json`, and `--dot` to override the default paths.

### Parsing and validation rules

- Emit **one JSON node per declared `[SectionID]`**, in declaration order. The first declared section is the entry, regardless of its name.
- `Speaker: dialogue -> Target` makes a `line` node and an edge whose text is `""`. Split the speaker at the first colon and the target at the last arrow. A speaker line without an arrow (or an empty section) has no outgoing transition; do not infer fallthrough.
- Consecutive `1. Option -> Target` rows in one section make a single `choice` node with empty `speaker` and `text`. Emit one edge per option in script order. Preserve numbers, bracketed skill tags, punctuation, and wording in the edge text. Distinct options may lead to the same target: do not deduplicate them.
- **`End` is a reserved terminal target, not a synthetic JSON node.** Keep all `-> End` edges exactly as authored. If `[End]` is absent, leave it out of `nodes` and draw it once in DOT if referenced. If `[End]` is declared, keep it as an ordinary authored JSON node with no outgoing edges. Multiple incoming edges to `End` are valid. Every other target must have a declared section; reject unresolved references rather than inventing nodes, including when a format example is only an excerpt.
- After resolving forward references, traverse directed edges from the first declared section and reject unreachable declared nodes. Use a visited set: loops and shared destinations do not imply an error. The implicit terminal is exempt from the declared-target check, not a reason to drop or rewrite a transition.

After running the converter, check that JSON node IDs match the source headers in order, and that each source transition appears in JSON. If the script uses `-> End` more than once, check all such edges survive and share the same target. If Graphviz is installed, check the DOT with `dot -Tsvg /app/dialogue.dot -o /tmp/dialogue.svg`.

## Build and load graphs programmatically

Make the `scripts` directory importable, then use:

```python
from dialogue_graph import Edge, Graph, Node

graph = Graph()
graph.add_node(Node(id="Start", speaker="Guard", text="Halt!", type="line"))
graph.add_node(Node(id="Choices", type="choice"))
graph.add_edge(Edge(source="Start", target="Choices"))
graph.add_edge(Edge(source="Choices", target="End", text="1. Run away"))

errors = graph.validate()  # list of diagnostics; [] means valid
if errors:
    raise ValueError("; ".join(errors))
data = graph.to_dict()
json_str = graph.to_json()
dot_str = graph.to_dot()
restored = Graph.from_dict(data)  # also Graph.from_json(json_str), Graph.from_file(path)
```

DOT uses light blue diamonds for choices, rounded boxes colored by speaker for lines, and a double circle for `End`. Edges are bold blue for tagged choices, gray for other choices, and black for plain transitions. For rendered images, install the optional `graphviz` Python package and Graphviz binary, then call `graph.visualize('output', format='svg')` (PNG is the default).

## Regression tests

From the skill directory: `python3 -m unittest discover -s tests -v`.
