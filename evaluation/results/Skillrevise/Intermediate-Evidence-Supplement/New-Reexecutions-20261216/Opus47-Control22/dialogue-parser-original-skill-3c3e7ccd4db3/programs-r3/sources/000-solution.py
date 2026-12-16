import json
import re
import sys
from pathlib import Path

sys.path.insert(0, '/skills/dialogue-graph/scripts')
from dialogue_graph import Graph, Node, Edge


NODE_HEADER_RE = re.compile(r'^\[([^\]]+)\]\s*$')
CHOICE_RE = re.compile(r'^\s*(\d+)\.\s*(.+?)\s*->\s*(\S+)\s*$')
LINE_RE = re.compile(r'^\s*([^:]+?):\s*(.+?)\s*->\s*(\S+)\s*$')


def parse_script(text: str) -> Graph:
    """Parse dialogue script text into a Graph."""
    graph = Graph()
    current_id = None
    current_lines: list[str] = []

    def flush(node_id: str, lines: list[str]) -> None:
        if node_id is None:
            return
        choices = []
        speaker_lines = []
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            m_choice = CHOICE_RE.match(s)
            if m_choice:
                choices.append((m_choice.group(2).strip(), m_choice.group(3).strip()))
                continue
            m_line = LINE_RE.match(s)
            if m_line:
                speaker_lines.append((m_line.group(1).strip(), m_line.group(2).strip(), m_line.group(3).strip()))

        if choices:
            graph.add_node(Node(id=node_id, type="choice"))
            for choice_text, target in choices:
                graph.add_edge(Edge(source=node_id, target=target, text=choice_text))
        elif speaker_lines:
            speaker, line_text, target = speaker_lines[0]
            graph.add_node(Node(id=node_id, speaker=speaker, text=line_text, type="line"))
            graph.add_edge(Edge(source=node_id, target=target))

    for raw in text.splitlines():
        header = NODE_HEADER_RE.match(raw)
        if header:
            flush(current_id, current_lines)
            current_id = header.group(1).strip()
            current_lines = []
        else:
            if current_id is not None:
                current_lines.append(raw)
    flush(current_id, current_lines)

    return graph


def check_reachability(graph: Graph) -> list[str]:
    if not graph.nodes:
        return ["Graph has no nodes"]
    start = next(iter(graph.nodes))
    visited = {start}
    stack = [start]
    adj: dict[str, list[str]] = {nid: [] for nid in graph.nodes}
    for e in graph.edges:
        if e.source in adj:
            adj[e.source].append(e.target)
    while stack:
        n = stack.pop()
        for t in adj.get(n, []):
            if t in graph.nodes and t not in visited:
                visited.add(t)
                stack.append(t)
    return [f"Node '{nid}' unreachable from '{start}'" for nid in graph.nodes if nid not in visited]


def write_dot(graph: Graph, path: str) -> None:
    try:
        from graphviz import Digraph
    except ImportError:
        Digraph = None

    if Digraph is not None:
        dot = Digraph(comment='Dialogue Graph')
        dot.attr(rankdir='TB')
        dot.attr('node', fontname='Arial', fontsize='10')
        dot.attr('edge', fontname='Arial', fontsize='8')
        colors = {
            'Narrator': 'lightyellow', 'Guard': 'lightcoral',
            'Stranger': 'plum', 'Merchant': 'lightgreen',
            'Barkeep': 'peachpuff', 'Kira': 'lightcyan',
        }
        for nid, node in graph.nodes.items():
            if node.type == 'choice':
                dot.node(nid, nid, shape='diamond', style='filled', fillcolor='lightblue')
            else:
                text = node.text[:37] + '...' if len(node.text) > 40 else node.text
                label = f"{nid}\\n{node.speaker}: {text}" if node.speaker else nid
                dot.node(nid, label, shape='box', style='filled,rounded',
                         fillcolor=colors.get(node.speaker, 'white'))
        dot.node('End', 'END', shape='doublecircle', style='filled', fillcolor='lightgray')
        for e in graph.edges:
            if e.text:
                if '[' in e.text and ']' in e.text:
                    dot.edge(e.source, e.target, label=e.text,
                             color='darkblue', fontcolor='darkblue', style='bold')
                else:
                    dot.edge(e.source, e.target, label=e.text,
                             color='gray40', fontcolor='gray40')
            else:
                dot.edge(e.source, e.target)
        Path(path).write_text(dot.source, encoding='utf-8')
    else:
        lines = ['digraph DialogueGraph {', '  rankdir=TB;']
        for nid, node in graph.nodes.items():
            if node.type == 'choice':
                lines.append(f'  "{nid}" [shape=diamond, style=filled, fillcolor=lightblue];')
            else:
                label = f"{nid}\\n{node.speaker}: {node.text}" if node.speaker else nid
                label = label.replace('"', '\\"')
                lines.append(f'  "{nid}" [shape=box, style="filled,rounded", label="{label}"];')
        lines.append('  "End" [shape=doublecircle, style=filled, fillcolor=lightgray];')
        for e in graph.edges:
            lbl = e.text.replace('"', '\\"')
            if lbl:
                lines.append(f'  "{e.source}" -> "{e.target}" [label="{lbl}"];')
            else:
                lines.append(f'  "{e.source}" -> "{e.target}";')
        lines.append('}')
        Path(path).write_text('\n'.join(lines), encoding='utf-8')


def main() -> None:
    script_path = Path('/app/script.txt')
    text = script_path.read_text(encoding='utf-8')
    graph = parse_script(text)

    errors = graph.validate() + check_reachability(graph)
    if errors:
        print("Validation errors:")
        for e in errors:
            print(" -", e)
    else:
        print("Graph validated successfully.")

    Path('/app/dialogue.json').write_text(graph.to_json(), encoding='utf-8')
    write_dot(graph, '/app/dialogue.dot')
    print(f"Nodes: {len(graph.nodes)}, Edges: {len(graph.edges)}")


if __name__ == '__main__':
    main()
