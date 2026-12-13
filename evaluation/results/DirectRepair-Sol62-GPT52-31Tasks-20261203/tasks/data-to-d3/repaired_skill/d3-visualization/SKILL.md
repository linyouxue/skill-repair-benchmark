---
name: d3-visualization
description: Build reproducible charts and linked views with D3.js (v6) and local CSV, TSV, or JSON. Use for SVG charts, legends, tooltips, or chart-to-table interactions. Deliver browser-ready HTML and verify it with real interactions.
---

# D3.js Visualization

Use for charts, plots, axes, scales, legends, tooltips, and data-driven SVG. Prefer a plain table or spreadsheet for a data-only summary. Inspect the input schema and row count before implementing; follow the requested encodings and output paths. If unspecified, choose reasonable dimensions, labels, units, and ordering.

## Deliver a page that opens locally

- Honor the requested D3 major version. For v6, vendor the pinned **6.7.0** distribution (e.g., `package/dist/d3.min.js` from `npm pack d3@6.7.0`). Check `d3.version` in the browser. Link the local bundle before the app script using relative paths; no runtime CDN.
- For a requested `index.html` + `js/` + `css/` + `data/` layout, use those entry points, copy the original data files unchanged, and keep referenced assets with the page. If no layout is specified, use `dist/chart.html` and add an SVG or PNG export if useful or requested. Do not substitute a static export for an interactive app.
- `fetch()` of a sibling CSV often fails when a browser opens `file://`. If direct file opening is required, generate a minimal snapshot from the input with a CSV parser at build time, embed it in HTML or a classic script, and skip `fetch()` on `file:`. Under HTTP use the relative data URL. Use a status message for load failures rather than silently showing an empty visualization.
- Sort records and categories deterministically; use fixed formatters for numeric and time fields. Use a fixed `viewBox` plus CSS for responsive SVG. Avoid random starts and transitions by default. For forces, use deterministic initial positions, stop the timer, and settle with a fixed number of ticks before drawing. Keep SVG IDs stable and round geometry consistently.

## Linked marks and table rows: implement and verify together

For bidirectional selection, render both views from the **same normalized records**. Use a unique business key (ticker for stock data), not a row index, sort order, label text, or display name. The same `data-ticker` belongs on the **actual** `circle.bubble` and `tr.stock-row`. Keep ticker labels in separate SVG `<text>` elements with `pointer-events: none` so a click in the middle hits the circle. Legends and other overlays must not cover marks.

1. Bind click handlers directly to the rendered circles and rows. Both must call into a **single selection state** keyed by ticker. D3 v6 listener signatures are `(event, datum)`. If using a shared DOM controller, bind it to the nodes returned by the D3 selections after both views render.
2. On selection, immediately set `.selected` on the matching **circle and row** and remove it from the previous pair. Don't set it only on an SVG wrapper `<g>`. Style `circle.bubble.selected` (e.g., a thicker contrasting stroke that preserves sector fill) and `tr.stock-row.selected` (e.g., a contrasting background). Persistent selection should remain visible when the pointer moves away and not be overridden by hover styles. If blank-chart click clears selection, guard it so a bubble click cannot also clear it due to bubbling.
3. When a bubble is clicked, reveal its row **within the table scrollport**, accounting for a sticky header. Avoid scrolling the whole document. Keep selection separate from tooltips; suppressing an ETF tooltip must not disable that ETF's clicks. Provide keyboard equivalents and focus styles where feasible.
4. If you sort, filter, or redraw, use keyed joins and repaint both views from the selected key. Avoid tearing down nodes on resize: let the SVG `viewBox` scale. If rerendering is necessary, rebind once and restore the selection without triggering a scroll.
5. Verify **actual browser input** in both directions before delivery (see below). Syntax checks, directly calling a selection function, or marking a wrapper with a class do not verify visible linked behavior.

### Use the linked stock view example

Copy/adapt the four JavaScript helpers below into the requested app script (e.g., `js/visualization.js`; concatenate them before the initializer). They have no side effects until called. Include `scripts/linked_views.css` rules in the app stylesheet.

- `scripts/bubble_chart_example.js`: `renderSectorBubbles` returns actual SVG circles, labels them, and renders the legend outside the plot. It uses one `forceX`/`forceY` attractor per sector, compact anchors around the center, `forceCollide` with padding, and a final uniform fit. Radius uses a square-root scale with a readable minimum; ETFs get a fixed radius. Inspect the settled layout: check extrema against the viewBox, measure pairwise distance versus summed radii if needed, and tune anchors, radii or padding to eliminate overlap while keeping clusters distinct.
- `scripts/interactive_table_example.js`: `renderStockTable` returns keyed rows, with readable market caps (`1.64T`, `345.20B`, `—` when unavailable). Keep the table header names and order requested. Match chart and table records even when sorting.
- `scripts/tooltip_handler.js`: attaches hover listeners to circles, uses text (not raw CSV HTML), hides explicitly for excluded records, and positions from `clientX/Y` for `position: fixed`. Use the same coordinate system as the tooltip's positioning container. Keep `pointer-events: none` and verify both visible and hidden states with the pointer.
- `scripts/linked_selection.js`: `createLinkedSelection(tableScrollport)` owns the active ticker. `bind(circles.nodes(), rows.nodes())` installs click and keyboard handlers, validates one mark and one row per key, and applies class and accessibility state to both. Keep the same controller and call `bind` again after a data redraw.

Minimal body structure (add your page title, styles and scripts; the snapshot block below is populated when building the page):

```html
<main class="linked-views">
  <section aria-labelledby="chart-title">
    <h2 id="chart-title">Sector clusters</h2>
    <p>Bubble size shows market cap; ETFs use a fixed size.</p>
    <svg id="chart" class="bubble-chart" role="group" aria-label="Stocks grouped by sector"></svg>
    <ul id="legend" aria-label="Sector colors"></ul>
  </section>
  <section aria-labelledby="table-title">
    <h2 id="table-title">Stocks and ETFs</h2>
    <div id="table-scroll" class="table-scroll">
      <table class="stock-table" aria-labelledby="table-title">
        <thead><tr>
          <th scope="col">Ticker symbol</th><th scope="col">Full company name</th>
          <th scope="col">Sector</th><th scope="col" class="number">Market cap</th>
        </tr></thead>
        <tbody id="stock-rows"></tbody>
      </table>
    </div>
  </section>
</main>
<p id="status" role="status"></p>
<div id="tooltip" class="tooltip" role="tooltip" aria-hidden="true">
  <strong class="tooltip-ticker"></strong>
  <span class="tooltip-name"></span>
  <span class="tooltip-sector"></span>
</div>
<script type="application/json" id="stock-snapshot">[]</script>
<script src="js/d3.v6.min.js"></script>
<script src="js/visualization.js"></script>
```

For the stock descriptions schema, project the fields `ticker`, `full name`, `sector`, and `marketCap` into the embedded snapshot; do not copy a long descriptions column into the JS. For example, parse the input with Python's `csv.DictReader` (UTF-8, `newline=''`), keep those four original fields, and replace the contents of the JSON block with `json.dumps(records, ensure_ascii=True).replace('<', r'\u003c')`. This escapes possible HTML delimiters in the JSON block. Do not hand-enter records. Copy the original stock description CSV and individual-history directory as supplied; a market-cap snapshot does not encode daily prices. If exposing histories, map ticker to the actual case-sensitive filename (ETF CSVs may be lowercase); keep history access separate from the four requested table columns.

Initializer (adapt schema/paths to the source files):

```js
async function main() {
    const source = location.protocol === 'file:'
        ? JSON.parse(document.getElementById('stock-snapshot').textContent)
        : await d3.csv('data/stock-descriptions.csv');
    const stocks = source.map(row => {
        const ticker = String(row.ticker ?? '').trim().toUpperCase();
        const sector = String(row.sector ?? '').trim() || 'Unknown';
        const isETF = sector.toUpperCase() === 'ETF';
        const cap = Number(row.marketCap);
        return { ticker, sector: isETF ? 'ETF' : sector, isETF,
            fullName: String(row['full name'] ?? '').trim(),
            marketCap: !isETF && Number.isFinite(cap) && cap > 0 ? cap : null };
    }).filter(d => d.ticker).sort((a, b) => d3.ascending(a.ticker, b.ticker));
    if (!stocks.length || new Set(stocks.map(d => d.ticker)).size !== stocks.length) {
        throw new Error('Expected a nonempty stock list with unique tickers');
    }
    const sectors = [...new Set(stocks.map(d => d.sector))].sort(d3.ascending);
    const color = d3.scaleOrdinal(sectors, d3.schemeSet2);
    const circles = renderSectorBubbles('#chart', '#legend', stocks, color);
    const rows = renderStockTable('#stock-rows', stocks);
    const linked = createLinkedSelection(document.getElementById('table-scroll'));
    linked.bind(circles.nodes(), rows.nodes());
    new TooltipHandler().attach(circles);
}
main().catch(error => {
    document.getElementById('status').textContent = 'Could not load or render the stock data.';
    console.error(error);
});
```

## Browser acceptance checks

Use `scripts/check_linked_views.py` against the generated page (requires Python Playwright and its Chromium browser). It uses the markup contract above and actual pointer input, verifies one matching selected circle and row, computed stroke and background, removal of the previous selection, row reveal, persistence on resize, and optional ETF/non-ETF hover behavior. Adapt selectors or checked styles for different markup rather than weakening the assertions. Supply `--count N` from the input; for the 50-entry stock dataset:

```sh
python3 /path/to/d3-visualization/scripts/check_linked_views.py /root/output/index.html --count 50 --check-tooltips
```

Also run on a local HTTP URL if the HTTP path loads data differently. If automation is unavailable, manually do the same sequence in a browser: click a late ticker's circle center; see its row highlighted and revealed; click a **different** row/cell; move the pointer away; verify the new circle and row stay highlighted and the previous pair returns to normal. Repeat with an ETF and check resize. Do not report verified clicks after only `node --check`.

Separately check page rendering against the input: one circle and one row per ticker, labels inside circles, sector colors and full legend, no overlaps or clipping, readable market cap units, and the two panels side by side at desktop width. Check that all copied inputs (including nested files) match the originals and that the page does not rely on external network requests.
