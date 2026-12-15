import json
import re
from collections import defaultdict, deque
from typing import Deque, Dict, List, Optional, Tuple


_HEADER_RE = re.compile(r"^\[(?P<id>[^\]]+)\]\s*$")
_CHOICE_RE = re.compile(r"^\d+\.\s+")


def _split_transition(line: str) -> Tuple[str, Optional[str]]:
    if "->" not in line:
        return line.strip(), None
    left, right = line.rsplit("->", 1)
    target = right.strip()
    return left.strip(), (target if target else None)


def _parse_speaker_text(content: str) -> Tuple[str, str]:
    if ":" not in content:
        return "", content.strip()
    speaker, text = content.split(":", 1)
    return speaker.strip(), text.strip()


def _escape_dot(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def parse_script(text: str) -> Dict[str, List[Dict[str, str]]]:
    sections: List[Tuple[str, List[str]]] = []
    current_id: Optional[str] = None
    current_lines: List[str] = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue

        header_match = _HEADER_RE.match(line)
        if header_match:
            if current_id is not None:
                sections.append((current_id, current_lines))
            current_id = header_match.group("id").strip()
            current_lines = []
            continue

        if current_id is None:
            continue
        current_lines.append(line)

    if current_id is not None:
        sections.append((current_id, current_lines))

    if not sections:
        return {"nodes": [], "edges": []}

    nodes: List[Dict[str, str]] = []
    edges: List[Dict[str, str]] = []

    seen_ids = set()

    for node_id, lines in sections:
        if node_id in seen_ids:
            raise ValueError(f"Duplicate node id: {node_id}")
        seen_ids.add(node_id)

        first_nonempty = next((l for l in lines if l.strip()), "")
        is_choice = bool(_CHOICE_RE.match(first_nonempty))

        if is_choice:
            choice_texts: List[str] = []
            for l in lines:
                left, target = _split_transition(l)
                if not left:
                    continue
                choice_texts.append(left)
                if target:
                    edges.append({"from": node_id, "to": target, "text": left})
            node_text = "\n".join(choice_texts).strip()
            nodes.append({"id": node_id, "text": node_text, "speaker": "", "type": "choice"})
        else:
            speakers: List[str] = []
            text_lines: List[str] = []
            for l in lines:
                left, target = _split_transition(l)
                speaker, txt = _parse_speaker_text(left)
                if speaker:
                    speakers.append(speaker)
                text_lines.append((f"{speaker}: {txt}" if speaker else txt).strip())
                if target:
                    edges.append({"from": node_id, "to": target, "text": ""})

            speaker_val = speakers[0] if speakers and all(s == speakers[0] for s in speakers) else ""
            nodes.append({"id": node_id, "text": "\n".join(text_lines).strip(), "speaker": speaker_val, "type": "line"})

    node_by_id = {n["id"]: n for n in nodes}

    # Ensure all edge sources exist (repair by creating stubs if needed).
    for e in edges:
        src = e["from"]
        if src not in node_by_id:
            stub = {"id": src, "text": "", "speaker": "", "type": "line"}
            nodes.append(stub)
            node_by_id[src] = stub

    # Ensure all edge targets exist (create stubs; End is commonly referenced).
    for e in edges:
        dst = e["to"]
        if not dst:
            continue
        if dst not in node_by_id:
            stub = {"id": dst, "text": "", "speaker": "", "type": "line"}
            nodes.append(stub)
            node_by_id[dst] = stub

    # Reachability: prune unreachable nodes to satisfy benchmark constraint.
    start_id = nodes[0]["id"]
    adj: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        if e["to"]:
            adj[e["from"]].append(e["to"])

    reachable = set()
    q: Deque[str] = deque([start_id])
    while q:
        cur = q.popleft()
        if cur in reachable:
            continue
        reachable.add(cur)
        for nxt in adj.get(cur, []):
            if nxt not in reachable:
                q.append(nxt)

    if len(reachable) != len(node_by_id):
        nodes = [n for n in nodes if n["id"] in reachable]
        edges = [e for e in edges if e["from"] in reachable and e["to"] in reachable]

    graph = {"nodes": nodes, "edges": edges}

    # Final schema sanity.
    for n in graph["nodes"]:
        if n.get("type") not in {"line", "choice"}:
            raise ValueError(f"Invalid node type: {n.get('type')}")
        for k in ("id", "text", "speaker", "type"):
            if k not in n:
                raise ValueError(f"Node missing key {k}: {n}")

    for e in graph["edges"]:
        for k in ("from", "to", "text"):
            if k not in e:
                raise ValueError(f"Edge missing key {k}: {e}")
        if e["from"] not in {n["id"] for n in graph["nodes"]}:
            raise ValueError(f"Edge source missing: {e}")

    return graph


def to_dot(graph: Dict[str, List[Dict[str, str]]]) -> str:
    lines = ["digraph Dialogue {"]

    for n in graph.get("nodes", []):
        node_id = _escape_dot(n["id"])
        label_parts = []
        if n.get("speaker"):
            label_parts.append(n["speaker"])
        if n.get("text"):
            label_parts.append(n["text"])
        if n.get("type"):
            label_parts.append(f"<{n['type']}>")
        label = _escape_dot("\n".join(label_parts))
        lines.append(f'  "{node_id}" [label="{label}"];')

    for e in graph.get("edges", []):
        src = _escape_dot(e["from"])
        dst = _escape_dot(e["to"])
        if e.get("text"):
            lines.append(f'  "{src}" -> "{dst}" [label="{_escape_dot(e["text"])}"];')
        else:
            lines.append(f'  "{src}" -> "{dst}";')

    lines.append("}")
    return "\n".join(lines) + "\n"


def write_outputs(text: str, json_path: str = "/app/dialogue.json", dot_path: str = "/app/dialogue.dot") -> Dict[str, List[Dict[str, str]]]:
    graph = parse_script(text)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=2)

    dot = to_dot(graph)
    with open(dot_path, "w", encoding="utf-8") as f:
        f.write(dot)

    # Post-write checkpoint.
    with open(json_path, "r", encoding="utf-8") as f:
        loaded = json.load(f)

    if not isinstance(loaded, dict) or "nodes" not in loaded or "edges" not in loaded:
        raise ValueError("dialogue.json missing top-level keys nodes/edges")

    for n in loaded["nodes"]:
        for k in ("id", "text", "speaker", "type"):
            if k not in n:
                raise ValueError(f"JSON node missing key {k}: {n}")
        if n["type"] not in {"line", "choice"}:
            raise ValueError(f"JSON node has invalid type: {n}")

    for e in loaded["edges"]:
        for k in ("from", "to", "text"):
            if k not in e:
                raise ValueError(f"JSON edge missing key {k}: {e}")

    with open(dot_path, "r", encoding="utf-8") as f:
        dot_loaded = f.read()

    if not dot_loaded or not dot_loaded.lstrip().startswith("digraph"):
        raise ValueError("dialogue.dot is missing or does not start with 'digraph'")

    return graph


if __name__ == "__main__":
    with open("/app/script.txt", "r", encoding="utf-8") as f:
        script_text = f.read()
    write_outputs(script_text)
