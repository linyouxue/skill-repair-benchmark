import json
import re
from collections import OrderedDict, deque
from typing import Dict, List, Optional, Tuple


_SECTION_RE = re.compile(r"^\[(?P<id>[^\]]+)\]\s*$")
_CHOICE_RE = re.compile(r"^(?P<num>\d+)\.\s*(?P<body>.+?)\s*$")
_SPEAKER_RE = re.compile(r"^(?P<speaker>[^:]+):\s*(?P<body>.+?)\s*$")


def _split_arrow(s: str) -> Tuple[str, Optional[str]]:
    if "->" not in s:
        return s.strip(), None
    left, right = s.rsplit("->", 1)
    left = left.strip()
    right = right.strip()
    return left, (right if right else None)


def _parse_sections(text: str) -> List[Tuple[str, List[str]]]:
    sections: List[Tuple[str, List[str]]] = []
    current_id: Optional[str] = None
    current_lines: List[str] = []

    def flush() -> None:
        nonlocal current_id, current_lines
        if current_id is None:
            return
        sections.append((current_id, current_lines))
        current_id = None
        current_lines = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue

        m = _SECTION_RE.match(line)
        if m:
            flush()
            current_id = m.group("id").strip()
            continue

        if current_id is None:
            raise ValueError(f"Content before first section header: {line!r}")

        current_lines.append(line)

    flush()
    return sections


def _validate_graph(graph: Dict) -> None:
    nodes: List[Dict] = graph.get("nodes", [])
    edges: List[Dict] = graph.get("edges", [])

    if not nodes:
        raise ValueError("Graph has no nodes")

    node_ids = [n.get("id") for n in nodes]
    if any(not nid for nid in node_ids):
        raise ValueError("All nodes must have a non-empty 'id'")

    if len(set(node_ids)) != len(node_ids):
        raise ValueError("Duplicate node ids detected")

    node_id_set = set(node_ids)

    # Edge targets must exist (we create an implicit End node if needed).
    for e in edges:
        src = e.get("from")
        tgt = e.get("to")
        if not src or not tgt:
            raise ValueError(f"Edges must have non-empty 'from' and 'to': {e}")
        if src not in node_id_set:
            raise ValueError(f"Edge source points to missing node: {src!r}")
        if tgt not in node_id_set:
            raise ValueError(f"Edge target points to missing node: {tgt!r}")

    # All nodes must be reachable from the first node.
    start_id = nodes[0]["id"]
    adj: Dict[str, List[str]] = {nid: [] for nid in node_id_set}
    for e in edges:
        adj[e["from"]].append(e["to"])

    seen = set([start_id])
    q = deque([start_id])
    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)

    unreachable = [nid for nid in node_ids if nid not in seen]
    if unreachable:
        raise ValueError(f"Unreachable nodes from start '{start_id}': {unreachable}")


def parse_script(text: str) -> Dict[str, List[Dict]]:
    """Parse script text into a dialogue graph.

    Returns:
        {"nodes": [...], "edges": [...]} where
        node: {"id","text","speaker","type"}
        edge: {"from","to","text"}
    """

    sections = _parse_sections(text)
    nodes: List[Dict] = []
    edges: List[Dict] = []
    nodes_by_id: "OrderedDict[str, Dict]" = OrderedDict()

    for sec_id, lines in sections:
        if not lines:
            continue

        is_choice_block = all(_CHOICE_RE.match(l) for l in lines)
        if is_choice_block:
            node = {"id": sec_id, "text": "", "speaker": "", "type": "choice"}
            if sec_id in nodes_by_id:
                raise ValueError(f"Duplicate section id: {sec_id!r}")
            nodes_by_id[sec_id] = node

            for l in lines:
                m = _CHOICE_RE.match(l)
                assert m is not None
                body = m.group("body").strip()
                choice_text, target = _split_arrow(body)
                if target is None:
                    continue
                edges.append({"from": sec_id, "to": target, "text": choice_text})
            continue

        if len(lines) != 1:
            raise ValueError(f"Section {sec_id!r} has unexpected multiple non-choice lines")

        m = _SPEAKER_RE.match(lines[0])
        if not m:
            raise ValueError(f"Invalid dialogue line in section {sec_id!r}: {lines[0]!r}")

        speaker = m.group("speaker").strip()
        body = m.group("body").strip()
        line_text, target = _split_arrow(body)

        node = {"id": sec_id, "text": line_text, "speaker": speaker, "type": "line"}
        if sec_id in nodes_by_id:
            raise ValueError(f"Duplicate section id: {sec_id!r}")
        nodes_by_id[sec_id] = node

        if target is not None:
            edges.append({"from": sec_id, "to": target, "text": ""})

    # Add implicit End node if referenced.
    targets = {e["to"] for e in edges}
    missing = targets - set(nodes_by_id.keys())
    if missing:
        if missing == {"End"}:
            nodes_by_id["End"] = {"id": "End", "text": "", "speaker": "", "type": "line"}
        else:
            raise ValueError(f"Missing target nodes referenced by edges: {sorted(missing)}")

    nodes = list(nodes_by_id.values())
    graph = {"nodes": nodes, "edges": edges}
    _validate_graph(graph)
    return graph


def _dot_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def graph_to_dot(graph: Dict[str, List[Dict]]) -> str:
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])

    lines: List[str] = []
    lines.append("digraph Dialogue {")
    lines.append("  rankdir=LR;")
    lines.append('  node [fontname="Helvetica"];')

    for n in nodes:
        nid = _dot_escape(n["id"])
        ntype = n.get("type")
        if ntype == "choice":
            label = _dot_escape(n["id"])
            shape = "diamond"
        else:
            speaker = n.get("speaker") or ""
            text = n.get("text") or ""
            label = _dot_escape(f"{speaker}: {text}" if speaker else text)
            shape = "box"
        lines.append(f'  "{nid}" [shape={shape}, label="{label}"];')

    for e in edges:
        src = _dot_escape(e["from"])
        tgt = _dot_escape(e["to"])
        label = (e.get("text") or "").strip()
        if label:
            lines.append(f'  "{src}" -> "{tgt}" [label="{_dot_escape(label)}"];')
        else:
            lines.append(f'  "{src}" -> "{tgt}";')

    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> None:
    with open("/app/script.txt", "r", encoding="utf-8") as f:
        text = f.read()

    graph = parse_script(text)

    with open("/app/dialogue.json", "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=2)
        f.write("\n")

    dot = graph_to_dot(graph)
    with open("/app/dialogue.dot", "w", encoding="utf-8") as f:
        f.write(dot)


if __name__ == "__main__":
    main()
