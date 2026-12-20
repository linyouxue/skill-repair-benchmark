# Linked selection contract for two views (chart ↔ table)

Use this when two UI components must stay in sync (e.g., clicking a bubble highlights a table row, and clicking a table row highlights a bubble).

## Goal

- One **canonical key** links records across views.
- One **single source of truth** (`selectedKey`).
- One small API (`setSelected`, `clearSelected`) used by *both* components.

## Algorithm (with runtime branches)

### 1) Choose linking key (branch)

- **Branch A:** the dataset already has a unique ID → use it.
- **Branch B:** no unique ID → derive a stable key (e.g., concatenation of fields) and verify uniqueness.

### 2) Implement (runnable example)

```python
# Writes a small standalone HTML demonstrating chart<->table selection.
# Run: python write_linked_selection_demo.py

from pathlib import Path
import json

rows = [
    {"key": "k1", "name": "Alpha", "value": 10},
    {"key": "k2", "name": "Beta", "value": 20},
    {"key": "k3", "name": "Gamma", "value": 15},
]

html = f"""<!doctype html>
<meta charset='utf-8'/>
<style>
  .row {{ cursor: pointer; padding: 4px 8px; }}
  .row.selected {{ background: #ffe08a; }}
  svg {{ border: 1px solid #ddd; }}
  .node circle {{ fill: steelblue; }}
  .node.selected circle {{ stroke: #000; stroke-width: 3px; fill: orange; }}
  .node text {{ pointer-events: none; user-select: none; font-size: 12px; }}
</style>
<body>
  <div id='table'></div>
  <svg id='chart' width='360' height='120'></svg>

  <script>
    const data = {json.dumps(rows)};
    const keyOf = d => d.key;

    // Single source of truth
    let selectedKey = null;

    function setSelected(key) {{
      // Branch: toggle off when clicking the same key
      selectedKey = (selectedKey === key) ? null : key;
      renderSelection();
    }}

    function renderSelection() {{
      // Table update
      document.querySelectorAll('.row').forEach(el => {{
        el.classList.toggle('selected', el.dataset.key === selectedKey);
      }});

      // Chart update
      document.querySelectorAll('g.node').forEach(el => {{
        el.classList.toggle('selected', el.dataset.key === selectedKey);
      }});
    }}

    // Build table
    const table = document.querySelector('#table');
    data.forEach(d => {{
      const row = document.createElement('div');
      row.className = 'row';
      row.dataset.key = keyOf(d);
      row.textContent = `${{d.name}}: ${{d.value}}`;
      row.addEventListener('click', () => setSelected(keyOf(d)));
      table.appendChild(row);
    }});

    // Build chart (simple nodes)
    const svg = document.querySelector('#chart');
    data.forEach((d, i) => {{
      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      g.setAttribute('class', 'node');
      g.dataset.key = keyOf(d);
      g.setAttribute('transform', `translate(${{60 + i*110}},60)`);

      const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      c.setAttribute('r', 22);
      const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      t.setAttribute('text-anchor', 'middle');
      t.setAttribute('dy', '0.35em');
      t.textContent = d.name;

      g.appendChild(c);
      g.appendChild(t);
      g.addEventListener('click', () => setSelected(keyOf(d)));
      svg.appendChild(g);
    }});

    renderSelection();
  </script>
</body>"""

Path('dist').mkdir(exist_ok=True)
Path('dist/linked-selection-demo.html').write_text(html, encoding='utf-8')
print('Wrote dist/linked-selection-demo.html')
```

### 3) Verify (and correct on failure)

1. Open `dist/linked-selection-demo.html`.
2. Click a chart node: the corresponding table row highlights.
3. Click the table row: the corresponding node highlights.
4. Click the same item again: selection clears (toggle branch).

If any direction fails:
- Ensure both components call the same `setSelected(key)` function (no duplicate selection logic).
- Ensure both components use the same `keyOf(d)` and the key is unique; if not unique, fix Branch B by deriving a unique key or deduplicating input before rendering.
