import json
import re
from collections import defaultdict, deque
from typing import Any, Dict, List, Tuple


_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_CHOICE_RE = re.compile(r"^\s*(\d+)\.\s*(.*?)\s*->\s*([A-Za-z0-9_]+)\s*$")


def _split_sections(text: str) -> List[Tuple[str, List[str]]]:
    sections: List[Tuple[str, List[str]]] = []
    current_id: str | None = None
    buf: List[str] = []

    for raw in text.splitlines():
        line = raw.rstrip("\n")
        m = _SECTION_RE.match(line)
        if m:
            if current_id is not None:
                sections.append((current_id, buf))
            current_id = m.group(1).strip()
            buf = []
            continue

        if current_id is None:
            if line.strip() == "":
                continue
            raise ValueError(f"Found content before first section: {line!r}")

        if line.strip() == "":
            continue
        buf.append(line.rstrip())

    if current_id is not None:
        sections.append((current_id, buf))
    return sections


def _parse_line_node(node_id: str, lines: List[str]) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    speaker = ""
    parts: List[str] = []
    target: str | None = None

    for raw in lines:
        left = raw
        if "->" in raw:
            left, right = raw.rsplit("->", 1)
            target = right.strip()
            left = left.rstrip()

        if ":" in left:
            spk, txt = left.split(":", 1)
            spk = spk.strip()
            txt = txt.strip()
        else:
            spk = ""
            txt = left.strip()

        if not speaker:
            speaker = spk

        if spk and speaker and spk != speaker:
            parts.append(f"{spk}: {txt}")
        else:
            parts.append(txt)

    node_text = "\n".join(parts).strip()
    node = {"id": node_id, "text": node_text, "speaker": speaker, "type": "line"}

    edges: List[Dict[str, str]] = []
    if target:
        edges.append({"from": node_id, "to": target, "text": ""})
    return node, edges


def _parse_choice_node(node_id: str, lines: List[str]) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    node = {"id": node_id, "text": "", "speaker": "", "type": "choice"}
    edges: List[Dict[str, str]] = []

    for raw in lines:
        m = _CHOICE_RE.match(raw)
        if not m:
            raise ValueError(f"Invalid choice line in [{node_id}]: {raw!r}")
        num, body, target = m.group(1), m.group(2).strip(), m.group(3).strip()
        label = f"{num}. {body}".strip()
        edges.append({"from": node_id, "to": target, "text": label})

    return node, edges


def parse_script(text: str) -> Dict[str, List[Dict[str, str]]]:
    """Parse the dialogue script into a JSON-serializable graph.

    Returns a dict:
      {"nodes": [{"id","text","speaker","type"}, ...],
       "edges": [{"from","to","text"}, ...]}

    The first section encountered is treated as the start node.
    """

    sections = _split_sections(text)
    if not sections:
        raise ValueError("No sections found in script")

    nodes: List[Dict[str, str]] = []
    edges: List[Dict[str, str]] = []
    node_by_id: Dict[str, Dict[str, str]] = {}

    for node_id, lines in sections:
        if node_id in node_by_id:
            raise ValueError(f"Duplicate node id: {node_id}")

        first = lines[0] if lines else ""
        if lines and _CHOICE_RE.match(first):
            node, new_edges = _parse_choice_node(node_id, lines)
        else:
            node, new_edges = _parse_line_node(node_id, lines)

        nodes.append(node)
        edges.extend(new_edges)
        node_by_id[node_id] = node

    # Auto-create the terminal End node if it is referenced.
    targets = {e["to"] for e in edges}
    if "End" in targets and "End" not in node_by_id:
        end_node = {"id": "End", "text": "", "speaker": "", "type": "line"}
        nodes.append(end_node)
        node_by_id["End"] = end_node

    # Validate edge targets.
    missing_targets = sorted(t for t in targets if t not in node_by_id)
    if missing_targets:
        raise ValueError(f"Edges reference missing nodes: {missing_targets}")

    # Enforce reachability from the start node (prune unreachable).
    start_id = sections[0][0]
    adjacency: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        adjacency[e["from"]].append(e["to"])

    reachable: set[str] = set()
    q: deque[str] = deque([start_id])
    while q:
        cur = q.popleft()
        if cur in reachable:
            continue
        reachable.add(cur)
        for nxt in adjacency.get(cur, []):
            if nxt not in reachable:
                q.append(nxt)

    nodes = [n for n in nodes if n["id"] in reachable]
    edges = [e for e in edges if e["from"] in reachable and e["to"] in reachable]

    return {"nodes": nodes, "edges": edges}


def _dot_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', "\\\"")
        .replace("\n", "\\n")
        .replace("\r", "")
    )


def graph_to_dot(graph: Dict[str, Any]) -> str:
    lines: List[str] = ["digraph dialogue {", "  rankdir=LR;"]

    for node in graph.get("nodes", []):
        node_id = _dot_escape(str(node.get("id", "")))
        ntype = node.get("type", "line")

        if ntype == "choice":
            shape = "diamond"
            label = str(node.get("id", ""))
        else:
            shape = "box"
            speaker = str(node.get("speaker", "") or "")
            text = str(node.get("text", "") or "")
            label = f"{speaker}: {text}".strip(": ") if speaker else (text or str(node.get("id", "")))

        lines.append(f'  "{node_id}" [label="{_dot_escape(label)}", shape={shape}];')

    for edge in graph.get("edges", []):
        src = _dot_escape(str(edge.get("from", "")))
        dst = _dot_escape(str(edge.get("to", "")))
        label = str(edge.get("text", "") or "")
        if label:
            lines.append(f'  "{src}" -> "{dst}" [label="{_dot_escape(label)}"];')
        else:
            lines.append(f'  "{src}" -> "{dst}";')

    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> None:
    with open("/app/script.txt", "r", encoding="utf-8") as f:
        text = f.read()

    graph = parse_script(text)

    with open("/app/dialogue.json", "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=2)
        f.write("\n")

    with open("/app/dialogue.dot", "w", encoding="utf-8") as f:
        f.write(graph_to_dot(graph))


if __name__ == "__main__":
    main()
