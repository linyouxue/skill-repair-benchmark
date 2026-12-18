"""Parse, validate, and export branching dialogue scripts."""

import argparse
import json
import re
from pathlib import Path
from typing import Any


END = "End"
_HEADER = re.compile(r"\[([^\[\]]*)\]")
_OPTION = re.compile(r"[0-9]+\.\s*")
_SKILL_CHECK = re.compile(r"(?:[0-9]+\.\s*)?\[[^\]]+\]")
_SPEAKER_COLORS = {
    "Narrator": "lightyellow",
    "Guard": "lightcoral",
    "Stranger": "plum",
    "Merchant": "lightgreen",
    "Barkeep": "peachpuff",
    "Kira": "lightcyan",
}


class Node:
    def __init__(self, id: str, text: str = "", speaker: str = "", type: str = "line"):
        self.id = id
        self.text = text
        self.speaker = speaker
        self.type = type

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "text": self.text,
            "speaker": self.speaker,
            "type": self.type,
        }


class Edge:
    def __init__(self, source: str, target: str, text: str | None = ""):
        self.source = source
        self.target = target
        self.text = "" if text is None else text

    def to_dict(self) -> dict[str, str]:
        return {"from": self.source, "to": self.target, "text": self.text}


class Graph:
    def __init__(self):
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []

    def add_node(self, node: Node) -> None:
        if node.id in self.nodes:
            raise ValueError(f"Node {node.id!r} already exists")
        self.nodes[node.id] = node

    def add_edge(self, edge: Edge) -> None:
        self.edges.append(edge)

    def validate(self) -> list[str]:
        """Check endpoints and directed reachability from the first declared node."""
        errors = []
        adjacency: dict[str, list[str]] = {node_id: [] for node_id in self.nodes}
        for edge in self.edges:
            source_exists = edge.source in self.nodes
            target_exists = edge.target in self.nodes
            if not source_exists:
                errors.append(f"Edge source {edge.source!r} not found")
            elif edge.source == END:
                errors.append(f"Terminal {END!r} cannot have outgoing edges")
            if not target_exists and edge.target != END:
                errors.append(f"Edge target {edge.target!r} not found (from {edge.source!r})")
            if source_exists and target_exists:
                adjacency[edge.source].append(edge.target)

        if self.nodes:
            start = next(iter(self.nodes))
            seen = {start}
            pending = [start]
            while pending:
                for target in adjacency[pending.pop()]:
                    if target not in seen:
                        seen.add(target)
                        pending.append(target)
            unreachable = [node_id for node_id in self.nodes if node_id not in seen]
            if unreachable:
                errors.append(f"Unreachable from {start!r}: {', '.join(unreachable)}")
        return errors

    def to_dict(self) -> dict[str, list[dict[str, str]]]:
        return {
            "nodes": [node.to_dict() for node in self.nodes.values()],
            "edges": [edge.to_dict() for edge in self.edges],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def to_dot(self) -> str:
        """Return Graphviz DOT source without requiring Graphviz to be installed."""
        out = [
            "digraph Dialogue {",
            "  rankdir=LR;",
            '  node [fontname="Arial", fontsize=10];',
            '  edge [fontname="Arial", fontsize=8];',
        ]
        for node in self.nodes.values():
            label = node.id
            if node.speaker or node.text:
                label += "\n" + (f"{node.speaker}: " if node.speaker else "") + node.text
            if node.id == END:
                style = 'shape=doublecircle, style=filled, fillcolor=lightgray'
            elif node.type == "choice":
                style = 'shape=diamond, style=filled, fillcolor=lightblue'
            else:
                color = _SPEAKER_COLORS.get(node.speaker, "white")
                style = f'shape=box, style="filled,rounded", fillcolor={color}'
            out.append(f"  {_dot_quote(node.id)} [label={_dot_quote(label)}, {style}];")

        # An implicit terminal is a visual endpoint, not authored dialogue data.
        if END not in self.nodes and any(edge.target == END for edge in self.edges):
            out.append(f'  {_dot_quote(END)} [label="END", shape=doublecircle, style=filled, fillcolor=lightgray];')
        for edge in self.edges:
            if not edge.text:
                attrs = "color=black"
            elif _SKILL_CHECK.match(edge.text):
                attrs = f"label={_dot_quote(edge.text)}, color=darkblue, fontcolor=darkblue, style=bold"
            else:
                attrs = f"label={_dot_quote(edge.text)}, color=gray40, fontcolor=gray40"
            out.append(f"  {_dot_quote(edge.source)} -> {_dot_quote(edge.target)} [{attrs}];")
        return "\n".join([*out, "}", ""])

    def visualize(self, output_file: str = "dialogue_graph", format: str = "png") -> str:
        """Render DOT to an image using the optional Graphviz package and binary."""
        try:
            from graphviz import Source
        except ImportError as exc:
            raise ImportError("graphviz package required. Install with: pip install graphviz") from exc
        return Source(self.to_dot(), format=format).render(output_file, cleanup=True)

    @staticmethod
    def from_json(json_str: str) -> 'Graph':
        return Graph.from_dict(json.loads(json_str))

    @staticmethod
    def from_dict(data: dict[str, Any]) -> 'Graph':
        graph = Graph()
        for node in data.get("nodes", []):
            graph.add_node(Node(
                id=node["id"], text=node.get("text", ""),
                speaker=node.get("speaker", ""), type=node.get("type", "line"),
            ))
        for edge in data.get("edges", []):
            graph.add_edge(Edge(edge["from"], edge["to"], edge.get("text", "")))
        return graph

    @staticmethod
    def from_file(filepath: str | Path) -> 'Graph':
        return Graph.from_json(Path(filepath).read_text(encoding="utf-8"))


def _dot_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"' + escaped + '"'


def _parse_graph(text: str) -> Graph:
    graph = Graph()
    node = None
    body_type = None
    for number, raw in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if header := _HEADER.fullmatch(line):
            node_id = header[1].strip()
            if not node_id:
                raise ValueError(f"Line {number}: empty section ID")
            if node_id in graph.nodes:
                raise ValueError(f"Line {number}: duplicate section [{node_id}]")
            node = Node(node_id)
            graph.add_node(node)
            body_type = None
            continue
        if node is None:
            raise ValueError(f"Line {number}: content before the first section")

        label, arrow, target = line.rpartition("->")
        label = label.rstrip() if arrow else line
        target = target.strip() if arrow else ""
        if arrow and not target:
            raise ValueError(f"Line {number}: missing target after '->'")

        if option := _OPTION.match(label):
            if body_type == "line":
                raise ValueError(f"Line {number}: choices cannot follow dialogue in [{node.id}]")
            if not target or not label[option.end():]:
                raise ValueError(f"Line {number}: expected 'number. option text -> target'")
            node.type = body_type = "choice"
            graph.add_edge(Edge(node.id, target, label))
        else:
            if body_type is not None:
                raise ValueError(f"Line {number}: expected a new section or numbered option in [{node.id}]")
            speaker, colon, content = label.partition(":")
            if not colon or not speaker.strip():
                raise ValueError(f"Line {number}: expected 'Speaker: dialogue text'")
            node.speaker, node.text = speaker.strip(), content.strip()
            body_type = "line"
            if target:
                graph.add_edge(Edge(node.id, target))

    if errors := graph.validate():
        raise ValueError("Invalid dialogue graph: " + "; ".join(errors))
    return graph


def parse_script(text: str) -> dict[str, list[dict[str, str]]]:
    """Parse sectioned dialogue and return its validated JSON-compatible graph."""
    return _parse_graph(text).to_dict()


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=Path("/app/script.txt"))
    cli.add_argument("--json", type=Path, default=Path("/app/dialogue.json"))
    cli.add_argument("--dot", type=Path, default=Path("/app/dialogue.dot"))
    args = cli.parse_args()
    try:
        graph = _parse_graph(args.input.read_text(encoding="utf-8"))
        args.json.write_text(graph.to_json() + "\n", encoding="utf-8")
        args.dot.write_text(graph.to_dot(), encoding="utf-8")
    except (OSError, ValueError) as exc:
        cli.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
