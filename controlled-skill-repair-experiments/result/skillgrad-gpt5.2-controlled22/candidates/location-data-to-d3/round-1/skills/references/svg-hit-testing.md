# SVG hit-testing for labeled marks (D3)

Use this when hover/click handlers are defined but interaction fails specifically when the pointer is over an overlaid SVG label (commonly `<text>` on top of a `<circle>`).

## Procedure: make labeled marks clickable

### 1) Decide where events should attach (branch)

- **Branch A (recommended): handlers on a parent `<g>`** containing both mark and label.
- **Branch B: handlers on the mark only**, with the label made transparent to pointer events.

### 2) Implement (runnable example)

```python
# This script writes an HTML file demonstrating the two common fixes.
# Run: python write_hit_testing_demo.py

from pathlib import Path

html = """<!doctype html>
<meta charset='utf-8'/>
<style>
  svg { font-family: sans-serif; }
  .node text.label { pointer-events: none; user-select: none; }
  .node circle { fill: steelblue; }
  .node.hover circle { fill: orange; }
</style>
<body>
  <svg id='s' width='320' height='120'></svg>
  <script>
    const svg = document.querySelector('#s');

    function makeNode(x, label) {
      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      g.setAttribute('class', 'node');
      g.setAttribute('transform', `translate(${x},60)`);

      const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      c.setAttribute('r', '28');

      const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      t.setAttribute('class', 'label');
      t.setAttribute('text-anchor', 'middle');
      t.setAttribute('dy', '0.35em');
      t.textContent = label;

      g.appendChild(c);
      g.appendChild(t);

      // Branch A: attach listeners to the group, so label never blocks interaction.
      g.addEventListener('mouseenter', () => g.classList.add('hover'));
      g.addEventListener('mouseleave', () => g.classList.remove('hover'));
      g.addEventListener('click', () => alert(`clicked: ${label}`));

      return g;
    }

    svg.appendChild(makeNode(80, 'A'));
    svg.appendChild(makeNode(200, 'B'));
  </script>
</body>"""

Path('dist').mkdir(exist_ok=True)
Path('dist/hit-testing-demo.html').write_text(html, encoding='utf-8')
print('Wrote dist/hit-testing-demo.html')
```

### 3) Verify (and correct on failure)

1. Open `dist/hit-testing-demo.html`.
2. Hover directly over the text glyphs and confirm the circle changes color.
3. Click directly on the text glyphs and confirm the click handler fires.

If hover/click still fails over the label:
- Confirm you set `text { pointer-events: none; }` on the label (or attach listeners to the parent `<g>`), **and**
- Check you did not add a transparent overlay rectangle (e.g., for layout) above the mark; if you did, set `pointer-events: none` on that overlay too.
