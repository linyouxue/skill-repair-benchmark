import json
import re
from collections import deque

SECTION_RE = re.compile(r'^\[([^\]]+)\]\s*$')
LINE_RE = re.compile(r'^(?P<speaker>[^:]+):\s*(?P<text>.*?)\s*->\s*(?P<target>\S+)\s*$')
CHOICE_RE = re.compile(r'^\d+\.\s*(?P<text>.*?)\s*->\s*(?P<target>\S+)\s*$')


def parse_script(text: str):
    lines = text.splitlines()

    # Group lines into sections keyed by header id, preserving declaration order.
    sections = []  # list of (id, [content_lines])
    current_id = None
    current_body = []
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        m = SECTION_RE.match(line.strip())
        if m:
            if current_id is not None:
                sections.append((current_id, current_body))
            current_id = m.group(1).strip()
            current_body = []
        else:
            if current_id is not None:
                current_body.append(line.strip())
    if current_id is not None:
        sections.append((current_id, current_body))

    nodes = []
    edges = []
    declared_ids = set()

    for sec_id, body in sections:
        declared_ids.add(sec_id)
        if not body:
            nodes.append({"id": sec_id, "text": "", "speaker": "", "type": "line"})
            continue

        is_choice = all(re.match(r'^\d+\.', b) for b in body)

        if is_choice:
            nodes.append({"id": sec_id, "text": "", "speaker": "", "type": "choice"})
            for opt in body:
                cm = CHOICE_RE.match(opt)
                if not cm:
                    raise ValueError(f"Malformed choice line in [{sec_id}]: {opt!r}")
                edges.append({
                    "from": sec_id,
                    "to": cm.group("target").strip(),
                    "text": cm.group("text").strip(),
                })
        else:
            if len(body) != 1:
                raise ValueError(f"Expected single line in [{sec_id}], got {body!r}")
            lm = LINE_RE.match(body[0])
            if not lm:
                raise ValueError(f"Malformed line in [{sec_id}]: {body[0]!r}")
            nodes.append({
                "id": sec_id,
                "text": lm.group("text").strip(),
                "speaker": lm.group("speaker").strip(),
                "type": "line",
            })
            edges.append({
                "from": sec_id,
                "to": lm.group("target").strip(),
                "text": "",
            })

    # Materialize referenced-but-undefined targets as implicit line nodes.
    referenced = {e["to"] for e in edges}
    for ref in referenced:
        if ref not in declared_ids:
            nodes.append({"id": ref, "text": "", "speaker": "", "type": "line"})
            declared_ids.add(ref)

    return {"nodes": nodes, "edges": edges}


def _dot_escape(s: str) -> str:
    return s.replace('\\', '\\\\').replace('"', '\\"')


def to_dot(graph: dict) -> str:
    out = ["digraph Dialogue {"]
    for n in graph["nodes"]:
        label = f'{n["id"]}'
        if n["speaker"]:
            label += f'\\n{n["speaker"]}: {n["text"]}'
        elif n["text"]:
            label += f'\\n{n["text"]}'
        shape = "box" if n["type"] == "line" else "diamond"
        out.append(f'  "{_dot_escape(n["id"])}" [label="{_dot_escape(label)}", shape={shape}];')
    for e in graph["edges"]:
        out.append(
            f'  "{_dot_escape(e["from"])}" -> "{_dot_escape(e["to"])}" '
            f'[label="{_dot_escape(e["text"])}"];'
        )
    out.append("}")
    return "\n".join(out) + "\n"


def validate(graph: dict, first_id: str):
    assert "nodes" in graph and "edges" in graph
    ids = {n["id"] for n in graph["nodes"]}
    for n in graph["nodes"]:
        assert set(n.keys()) >= {"id", "text", "speaker", "type"}
        assert n["type"] in ("line", "choice")
    for e in graph["edges"]:
        assert set(e.keys()) >= {"from", "to", "text"}
        assert e["from"] in ids, f"edge from unknown node {e['from']}"
        assert e["to"] in ids, f"edge to unknown node {e['to']}"

    # BFS reachability from first node.
    adj = {}
    for e in graph["edges"]:
        adj.setdefault(e["from"], []).append(e["to"])
    seen = {first_id}
    q = deque([first_id])
    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)
    unreachable = ids - seen
    assert not unreachable, f"unreachable nodes: {unreachable}"


def main():
    with open("/app/script.txt", "r", encoding="utf-8") as f:
        text = f.read()
    graph = parse_script(text)

    first_id = graph["nodes"][0]["id"]

    with open("/app/dialogue.json", "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)

    with open("/app/dialogue.dot", "w", encoding="utf-8") as f:
        f.write(to_dot(graph))

    with open("/app/dialogue.json", "r", encoding="utf-8") as f:
        reloaded = json.load(f)
    validate(reloaded, first_id)

    with open("/app/dialogue.dot", "r", encoding="utf-8") as f:
        dot = f.read()
    assert dot.startswith("digraph"), "DOT file must start with 'digraph'"

    print(f"OK: {len(reloaded['nodes'])} nodes, {len(reloaded['edges'])} edges")


if __name__ == "__main__":
    main()
