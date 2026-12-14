/* global d3 */
(() => {
  'use strict';

  const DATA_PATH = 'data/stock-descriptions.csv';
  const EMBEDDED_DATA_ID = 'embedded-stock-data';

  const CHART_WIDTH = 780;
  const CHART_HEIGHT = 620;

  const tooltip = d3.select('#tooltip');

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatMarketCap(value) {
    if (!Number.isFinite(value)) {
      return '—';
    }

    const abs = Math.abs(value);
    if (abs >= 1e12) return `${(value / 1e12).toFixed(2)}T`;
    if (abs >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
    if (abs >= 1e3) return `${(value / 1e3).toFixed(2)}K`;
    return value.toFixed(0);
  }

  async function loadRawRows() {
    try {
      const rows = await d3.csv(DATA_PATH);
      if (!rows || rows.length === 0) throw new Error('Empty CSV');
      return rows;
    } catch (err) {
      const embedded = document.getElementById(EMBEDDED_DATA_ID);
      if (!embedded) throw err;
      return JSON.parse(embedded.textContent);
    }
  }

  function normalizeRow(row) {
    const ticker = String(row.ticker ?? '').trim();
    const sector = String(row.sector ?? 'Unknown').trim() || 'Unknown';
    const fullName = String(row['full name'] ?? row.fullName ?? row.fullName ?? '').trim();

    const mcRaw = row.marketCap;
    const marketCap = mcRaw === '' || mcRaw == null ? NaN : Number(mcRaw);

    const isETF = sector === 'ETF' || !Number.isFinite(marketCap);

    return {
      ticker,
      sector,
      fullName,
      marketCap,
      isETF
    };
  }

  function computeSectorCenters(categories, width, height) {
    const n = categories.length;
    const cols = Math.ceil(Math.sqrt(n));
    const rows = Math.ceil(n / cols);

    const padding = 110;
    const innerW = Math.max(1, width - padding * 2);
    const innerH = Math.max(1, height - padding * 2);

    const cellW = innerW / cols;
    const cellH = innerH / rows;

    const centers = new Map();
    categories.forEach((cat, i) => {
      const col = i % cols;
      const row = Math.floor(i / cols);
      centers.set(cat, {
        x: padding + cellW * (col + 0.5),
        y: padding + cellH * (row + 0.5)
      });
    });

    return centers;
  }

  function setTooltipVisible(visible) {
    tooltip.classed('visible', visible);
    tooltip.attr('aria-hidden', visible ? 'false' : 'true');
  }

  async function init() {
    let stocks;
    try {
      const raw = await loadRawRows();
      stocks = raw.map(normalizeRow).filter((d) => d.ticker);
    } catch (err) {
      const container = document.getElementById('bubble-chart');
      if (container) {
        container.innerHTML = `<div style="padding:12px;color:#b91c1c">Failed to load data: ${escapeHtml(err.message || err)}</div>`;
      }
      return;
    }

    const sectors = Array.from(new Set(stocks.map((d) => d.sector))).sort(d3.ascending);
    const palette = sectors.length <= 10
      ? d3.schemeTableau10.slice(0, sectors.length)
      : d3.quantize(d3.interpolateRainbow, sectors.length);

    const color = d3.scaleOrdinal().domain(sectors).range(palette);

    const caps = stocks
      .filter((d) => !d.isETF && Number.isFinite(d.marketCap))
      .map((d) => d.marketCap);

    const rScale = d3.scaleSqrt()
      .domain([d3.min(caps), d3.max(caps)])
      .range([14, 48]);

    const etfRadius = 20;
    stocks.forEach((d) => {
      d.r = d.isETF ? etfRadius : rScale(d.marketCap);
    });

    const centers = computeSectorCenters(sectors, CHART_WIDTH, CHART_HEIGHT);

    const svg = d3.select('#bubble-chart')
      .append('svg')
      .attr('width', CHART_WIDTH)
      .attr('height', CHART_HEIGHT)
      .attr('viewBox', `0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`)
      .attr('role', 'img')
      .attr('aria-label', 'Bubble chart of stocks clustered by sector');

    // Clicking the empty chart background clears selection.
    let selectedTicker = null;

    // Legend
    const legend = svg.append('g')
      .attr('class', 'legend')
      .attr('transform', 'translate(16,16)');

    legend.append('text')
      .attr('class', 'legend-title')
      .attr('x', 0)
      .attr('y', 0)
      .attr('dy', '0.9em')
      .text('Sector');

    const legendItems = legend.selectAll('g.legend-item')
      .data(sectors, (d) => d)
      .join('g')
      .attr('class', 'legend-item')
      .attr('transform', (d, i) => `translate(0, ${22 + i * 16})`);

    legendItems.append('rect')
      .attr('class', 'legend-swatch')
      .attr('width', 12)
      .attr('height', 12)
      .attr('rx', 2)
      .attr('ry', 2)
      .attr('fill', (d) => color(d));

    legendItems.append('text')
      .attr('class', 'legend-label')
      .attr('x', 16)
      .attr('y', 6)
      .attr('dy', '0.35em')
      .text((d) => d);

    // Stable initial positions (avoid d3's internal random init).
    const nodes = stocks.slice().sort((a, b) => {
      const s = d3.ascending(a.sector, b.sector);
      return s !== 0 ? s : d3.ascending(a.ticker, b.ticker);
    });

    const grouped = d3.group(nodes, (d) => d.sector);
    for (const [sector, arr] of grouped) {
      const c = centers.get(sector);
      const cols = Math.ceil(Math.sqrt(arr.length));
      const rows = Math.ceil(arr.length / cols);
      arr.forEach((d, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        d.x = c.x + (col - (cols - 1) / 2) * 6;
        d.y = c.y + (row - (rows - 1) / 2) * 6;
      });
    }

    const simulation = d3.forceSimulation(nodes)
      .force('x', d3.forceX((d) => centers.get(d.sector).x).strength(0.18))
      .force('y', d3.forceY((d) => centers.get(d.sector).y).strength(0.18))
      .force('collide', d3.forceCollide((d) => d.r + 2).iterations(2))
      .force('charge', d3.forceManyBody().strength(-6))
      .force('center', d3.forceCenter(CHART_WIDTH / 2, CHART_HEIGHT / 2))
      .stop();

    for (let i = 0; i < 280; i += 1) simulation.tick();

    nodes.forEach((d) => {
      d.x = Math.max(d.r + 2, Math.min(CHART_WIDTH - d.r - 2, d.x));
      d.y = Math.max(d.r + 2, Math.min(CHART_HEIGHT - d.r - 2, d.y));
    });

    const node = svg.append('g')
      .attr('class', 'nodes')
      .selectAll('g.node')
      .data(nodes, (d) => d.ticker)
      .join('g')
      .attr('class', 'node')
      .attr('transform', (d) => `translate(${d.x},${d.y})`);

    const circles = node.append('circle')
      .attr('r', (d) => d.r)
      .attr('fill', (d) => color(d.sector));

    const labels = node.append('text')
      .attr('class', 'node-label')
      .attr('text-anchor', 'middle')
      .attr('dy', '0.35em')
      .style('font-size', (d) => `${Math.max(9, Math.min(14, d.r / 1.8))}px`)
      .text((d) => d.ticker);

    // Table
    const tableRowsData = nodes.slice().sort((a, b) => d3.ascending(a.ticker, b.ticker));

    const tbody = d3.select('#stock-table tbody');
    const rows = tbody.selectAll('tr')
      .data(tableRowsData, (d) => d.ticker)
      .join('tr')
      .attr('data-ticker', (d) => d.ticker);

    rows.append('td').text((d) => d.ticker);
    rows.append('td').text((d) => d.fullName);
    rows.append('td').text((d) => d.sector);
    rows.append('td').attr('class', 'num').text((d) => formatMarketCap(d.marketCap));

    function setSelected(ticker) {
      selectedTicker = ticker;

      node.classed('selected', (d) => d.ticker === selectedTicker);
      rows.classed('selected', (d) => d.ticker === selectedTicker);

      if (selectedTicker) {
        const el = rows.filter((d) => d.ticker === selectedTicker).node();
        if (el && typeof el.scrollIntoView === 'function') {
          el.scrollIntoView({ block: 'nearest' });
        }
      }
    }

    function onNodeClick(event, d) {
      event.stopPropagation();
      setSelected(d.ticker);
    }

    function onRowClick(event, d) {
      setSelected(d.ticker);
    }

    svg.on('click', () => setSelected(null));

    node.on('click', onNodeClick);
    circles.on('click', onNodeClick);
    labels.on('click', onNodeClick);

    rows.on('click', onRowClick);

    function showTooltip(event, d) {
      if (d.isETF) return;

      setTooltipVisible(true);
      tooltip
        .html(
          `<div class="tt-title">${escapeHtml(d.ticker)}</div>` +
          `<div>${escapeHtml(d.fullName)}</div>` +
          `<div>${escapeHtml(d.sector)}</div>`
        )
        .style('left', `${event.pageX + 12}px`)
        .style('top', `${event.pageY - 10}px`);
    }

    function moveTooltip(event, d) {
      if (d.isETF) return;
      tooltip
        .style('left', `${event.pageX + 12}px`)
        .style('top', `${event.pageY - 10}px`);
    }

    function hideTooltip(event, d) {
      if (d.isETF) return;
      setTooltipVisible(false);
    }

    node
      .on('mouseover', showTooltip)
      .on('mousemove', moveTooltip)
      .on('mouseout', hideTooltip);
  }

  document.addEventListener('DOMContentLoaded', init);
})();
