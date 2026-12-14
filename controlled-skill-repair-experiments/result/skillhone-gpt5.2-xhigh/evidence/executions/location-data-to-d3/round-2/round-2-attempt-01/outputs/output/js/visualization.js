(() => {
  const CHART_WIDTH = 720;
  const CHART_HEIGHT = 560;

  function isFiniteNumber(v) {
    return typeof v === 'number' && Number.isFinite(v);
  }

  function normalizeMarketCap(v) {
    const n = typeof v === 'string' ? Number(v) : v;
    return isFiniteNumber(n) ? n : null;
  }

  function formatMarketCap(v) {
    const n = normalizeMarketCap(v);
    if (!isFiniteNumber(n)) return '—';

    const abs = Math.abs(n);
    const trim = (s) => s.replace(/\.0+$/, '').replace(/\.$/, '');

    if (abs >= 1e12) return trim((n / 1e12).toFixed(2)) + 'T';
    if (abs >= 1e9) return trim((n / 1e9).toFixed(2)) + 'B';
    if (abs >= 1e6) return trim((n / 1e6).toFixed(2)) + 'M';
    if (abs >= 1e3) return trim((n / 1e3).toFixed(2)) + 'K';
    return String(Math.round(n));
  }

  function parseStockRow(d) {
    return {
      ticker: (d.ticker || '').trim(),
      sector: (d.sector || '').trim(),
      fullName: (d.fullName || d['full name'] || '').trim(),
      marketCap: normalizeMarketCap(d.marketCap)
    };
  }

  async function loadStockData() {
    try {
      const rows = await d3.csv('data/stock-descriptions.csv', parseStockRow);
      if (!rows || !rows.length) throw new Error('Empty CSV');
      return rows;
    } catch (err) {
      const fallback = document.getElementById('fallback-stock-data');
      if (!fallback) throw err;
      return JSON.parse(fallback.textContent).map(parseStockRow);
    }
  }

  function computeSectorCenters(sectors, width, height) {
    const cx = width / 2;
    const cy = height / 2;
    const r = Math.min(width, height) * 0.22;
    const step = (2 * Math.PI) / sectors.length;

    const centers = new Map();
    sectors.forEach((s, i) => {
      const angle = -Math.PI / 2 + i * step;
      centers.set(s, {
        x: cx + r * Math.cos(angle),
        y: cy + r * Math.sin(angle)
      });
    });

    return centers;
  }

  function createBubbleChart({ container, data, colorScale, onSelect, getSelected }) {
    const svg = container
      .append('svg')
      .attr('width', CHART_WIDTH)
      .attr('height', CHART_HEIGHT)
      .attr('viewBox', `0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`)
      .attr('role', 'img')
      .attr('aria-label', 'Bubble chart of stocks by sector and market cap');

    svg
      .append('rect')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', CHART_WIDTH)
      .attr('height', CHART_HEIGHT)
      .attr('fill', 'transparent')
      .on('click', () => onSelect(null));

    const sectors = colorScale.domain();

    const legend = svg
      .append('g')
      .attr('class', 'legend')
      .attr('transform', 'translate(16,16)');

    legend
      .append('text')
      .attr('class', 'legend-title')
      .attr('x', 0)
      .attr('y', 0)
      .attr('dy', '0.8em')
      .text('Sector');

    const legendItems = legend
      .selectAll('g.legend-item')
      .data(sectors, (d) => d)
      .join('g')
      .attr('class', 'legend-item')
      .attr('transform', (d, i) => `translate(0, ${20 + i * 16})`);

    legendItems
      .append('rect')
      .attr('class', 'legend-swatch')
      .attr('width', 12)
      .attr('height', 12)
      .attr('rx', 2)
      .attr('ry', 2)
      .attr('fill', (d) => colorScale(d));

    legendItems
      .append('text')
      .attr('class', 'legend-label')
      .attr('x', 16)
      .attr('y', 6)
      .attr('dy', '0.35em')
      .text((d) => d);

    const tooltip = d3.select('#tooltip');

    const nonEtfs = data.filter((d) => isFiniteNumber(d.marketCap));
    const extent = d3.extent(nonEtfs, (d) => d.marketCap);
    const radiusScale = d3
      .scaleSqrt()
      .domain(extent[0] === undefined ? [0, 1] : extent)
      .range([12, 46]);

    const etfRadius = 18;

    const nodes = data.map((d, i) => {
      const isEtf = d.sector === 'ETF' || !isFiniteNumber(d.marketCap);
      const r = isEtf ? etfRadius : radiusScale(d.marketCap);
      return {
        ...d,
        isEtf,
        r,
        x: CHART_WIDTH / 2 + ((i % 10) - 4.5) * 10,
        y: CHART_HEIGHT / 2 + (Math.floor(i / 10) - 2.5) * 10
      };
    });

    const centers = computeSectorCenters(sectors, CHART_WIDTH, CHART_HEIGHT);

    const simulation = d3
      .forceSimulation(nodes)
      .force('x', d3.forceX((d) => centers.get(d.sector).x).strength(0.14))
      .force('y', d3.forceY((d) => centers.get(d.sector).y).strength(0.14))
      .force('collide', d3.forceCollide((d) => d.r + 1.2).iterations(2))
      .stop();

    for (let i = 0; i < 320; i += 1) simulation.tick();

    const nodeG = svg.append('g').attr('transform', 'translate(0,0)');

    const node = nodeG
      .selectAll('g.node')
      .data(nodes, (d) => d.ticker)
      .join('g')
      .attr('class', 'node')
      .attr('transform', (d) => `translate(${d.x},${d.y})`)
      .on('click', (event, d) => {
        event.stopPropagation();
        onSelect(d.ticker);
      })
      .on('mouseenter', (event, d) => {
        if (d.isEtf) return;
        tooltip
          .classed('visible', true)
          .html(
            `<div class="t">${d.ticker}</div>` +
              `<div>${d.fullName}</div>` +
              `<div class="muted">${d.sector}</div>`
          );
      })
      .on('mousemove', (event, d) => {
        if (d.isEtf) return;

        const pad = 12;
        const pageW = document.documentElement.clientWidth;
        const pageH = document.documentElement.clientHeight;
        const tip = tooltip.node();
        const tipW = tip ? tip.offsetWidth : 180;
        const tipH = tip ? tip.offsetHeight : 80;

        const left = Math.min(event.pageX + pad, pageW - tipW - pad);
        const top = Math.min(event.pageY + pad, pageH - tipH - pad);

        tooltip.style('left', `${left}px`).style('top', `${top}px`);
      })
      .on('mouseleave', (event, d) => {
        if (d.isEtf) return;
        tooltip.classed('visible', false);
      });

    node
      .append('circle')
      .attr('r', (d) => d.r)
      .attr('fill', (d) => colorScale(d.sector));

    node.append('text').text((d) => d.ticker);

    function updateSelection() {
      const selected = getSelected();
      node.classed('selected', (d) => d.ticker === selected);
    }

    updateSelection();

    return { updateSelection };
  }

  function createTable({ tableEl, data, onSelect, getSelected }) {
    tableEl.html('');

    const thead = tableEl.append('thead');
    thead
      .append('tr')
      .selectAll('th')
      .data(['Ticker symbol', 'Full company name', 'Sector', 'Market cap'])
      .join('th')
      .text((d) => d);

    const tbody = tableEl.append('tbody');

    const rows = tbody
      .selectAll('tr')
      .data(data, (d) => d.ticker)
      .join('tr')
      .attr('data-ticker', (d) => d.ticker)
      .on('click', (event, d) => onSelect(d.ticker));

    rows.append('td').text((d) => d.ticker);
    rows.append('td').text((d) => d.fullName);
    rows.append('td').text((d) => d.sector);
    rows.append('td').attr('class', 'mc').text((d) => formatMarketCap(d.marketCap));

    function updateSelection() {
      const selected = getSelected();
      rows.classed('selected', (d) => d.ticker === selected);

      if (selected) {
        const row = rows.filter((d) => d.ticker === selected).node();
        if (row && row.scrollIntoView) row.scrollIntoView({ block: 'nearest' });
      }
    }

    updateSelection();

    return { updateSelection };
  }

  function init(stockData) {
    const data = stockData.map(parseStockRow).filter((d) => d.ticker);

    const sectors = Array.from(new Set(data.map((d) => d.sector))).sort(d3.ascending);

    const colorScale = d3
      .scaleOrdinal()
      .domain(sectors)
      .range(d3.schemeTableau10.slice(0, sectors.length));

    let selectedTicker = null;

    const getSelected = () => selectedTicker;

    const setSelected = (ticker) => {
      selectedTicker = ticker && ticker === selectedTicker ? null : ticker;
      bubble.updateSelection();
      table.updateSelection();
    };

    const bubble = createBubbleChart({
      container: d3.select('#bubble-chart'),
      data,
      colorScale,
      onSelect: setSelected,
      getSelected
    });

    const table = createTable({
      tableEl: d3.select('#stock-table'),
      data,
      onSelect: setSelected,
      getSelected
    });
  }

  window.addEventListener('DOMContentLoaded', () => {
    loadStockData()
      .then(init)
      .catch((err) => {
        console.error(err);
        const el = document.getElementById('app-error');
        if (el) el.textContent = String(err);
      });
  });
})();
