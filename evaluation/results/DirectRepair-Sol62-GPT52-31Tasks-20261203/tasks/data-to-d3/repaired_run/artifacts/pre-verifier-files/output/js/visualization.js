function stableHash(value) {
  let hash = 2166136261;
  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function formatMarketCap(marketCap) {
  if (marketCap == null || !Number.isFinite(marketCap)) return '—';
  const abs = Math.abs(marketCap);
  const f = d3.format('.2f');
  if (abs >= 1e12) return `${f(marketCap / 1e12)}T`;
  if (abs >= 1e9) return `${f(marketCap / 1e9)}B`;
  if (abs >= 1e6) return `${f(marketCap / 1e6)}M`;
  if (abs >= 1e3) return `${f(marketCap / 1e3)}K`;
  return d3.format(',')(marketCap);
}

function renderSectorBubbles(svgSelector, legendSelector, stocks, color) {
  const width = 640;
  const height = 520;
  const center = { x: width / 2, y: height / 2 };

  const svg = d3
    .select(svgSelector)
    .attr('viewBox', `0 0 ${width} ${height}`)
    .attr('role', 'group')
    .attr('aria-label', 'Stocks grouped into sector clusters');

  svg.selectAll('*').remove();

  const sectors = color.domain();
  const legend = d3.select(legendSelector);
  legend.selectAll('*').remove();

  const legendItems = legend
    .selectAll('li')
    .data(sectors, (d) => d)
    .join('li');

  legendItems
    .append('span')
    .attr('class', 'swatch')
    .style('background-color', (d) => color(d));

  legendItems.append('span').text((d) => d);

  const nonEtfCaps = stocks
    .filter((d) => !d.isETF && d.marketCap != null)
    .map((d) => d.marketCap);

  const capExtent = d3.extent(nonEtfCaps);
  const radiusScale = d3
    .scaleSqrt()
    .domain([capExtent[0] ?? 1, capExtent[1] ?? 1])
    .range([12, 44]);

  const etfRadius = 14;
  for (const d of stocks) {
    d.r = d.isETF ? etfRadius : radiusScale(d.marketCap ?? capExtent[0] ?? 1);
  }

  const sectorCenters = new Map();
  const clusterRadius = Math.min(width, height) * 0.24;
  const step = (2 * Math.PI) / sectors.length;
  for (let i = 0; i < sectors.length; i += 1) {
    const angle = -Math.PI / 2 + i * step;
    sectorCenters.set(sectors[i], {
      x: center.x + clusterRadius * Math.cos(angle),
      y: center.y + clusterRadius * Math.sin(angle),
    });
  }

  for (const d of stocks) {
    const anchor = sectorCenters.get(d.sector) ?? center;
    const hx = (stableHash(`${d.ticker}-x`) / 0xffffffff - 0.5) * 30;
    const hy = (stableHash(`${d.ticker}-y`) / 0xffffffff - 0.5) * 30;
    d.x = anchor.x + hx;
    d.y = anchor.y + hy;
  }

  const simulation = d3
    .forceSimulation(stocks)
    .randomSource(d3.randomLcg(0.42))
    .force(
      'x',
      d3
        .forceX((d) => (sectorCenters.get(d.sector) ?? center).x)
        .strength(0.18),
    )
    .force(
      'y',
      d3
        .forceY((d) => (sectorCenters.get(d.sector) ?? center).y)
        .strength(0.18),
    )
    .force('collide', d3.forceCollide((d) => d.r + 1.5).iterations(3))
    .force('charge', d3.forceManyBody().strength(-4))
    .force('center', d3.forceCenter(center.x, center.y));

  for (let i = 0; i < 320; i += 1) simulation.tick();
  simulation.stop();

  const plot = svg.append('g').attr('class', 'plot');

  const nodes = plot
    .selectAll('g.node')
    .data(stocks, (d) => d.ticker)
    .join((enter) => {
      const g = enter.append('g').attr('class', 'node');

      g.append('circle')
        .attr('class', 'bubble')
        .attr('data-ticker', (d) => d.ticker)
        .attr('r', (d) => d.r)
        .attr('fill', (d) => color(d.sector))
        .attr('tabindex', 0)
        .attr('role', 'button')
        .attr('aria-pressed', 'false')
        .attr('aria-label', (d) => `Select ${d.ticker}`);

      g.append('text')
        .attr('class', 'bubble-label')
        .text((d) => d.ticker);

      return g;
    });

  nodes.attr('transform', (d) => `translate(${d.x},${d.y})`);

  return nodes.select('circle');
}

function renderStockTable(tbodySelector, stocks) {
  const tbody = d3.select(tbodySelector);

  const rows = tbody
    .selectAll('tr.stock-row')
    .data(stocks, (d) => d.ticker)
    .join((enter) => {
      const tr = enter
        .append('tr')
        .attr('class', 'stock-row')
        .attr('data-ticker', (d) => d.ticker)
        .attr('tabindex', 0)
        .attr('aria-selected', 'false');

      tr.append('td').attr('class', 'ticker');
      tr.append('td').attr('class', 'name');
      tr.append('td').attr('class', 'sector');
      tr.append('td').attr('class', 'number cap');

      return tr;
    });

  rows.select('td.ticker').text((d) => d.ticker);
  rows.select('td.name').text((d) => d.fullName);
  rows.select('td.sector').text((d) => d.sector);
  rows.select('td.cap').text((d) => formatMarketCap(d.marketCap));

  return rows;
}

class TooltipHandler {
  constructor(tooltipSelector = '#tooltip') {
    this.el = document.querySelector(tooltipSelector);
    this.tickerEl = this.el?.querySelector('.tooltip-ticker') ?? null;
    this.nameEl = this.el?.querySelector('.tooltip-name') ?? null;
    this.sectorEl = this.el?.querySelector('.tooltip-sector') ?? null;
  }

  attach(circles) {
    if (!this.el) return;

    circles
      .on('mouseenter.tooltip', (event, d) => this.show(event, d))
      .on('mousemove.tooltip', (event, d) => this.move(event, d))
      .on('mouseleave.tooltip', () => this.hide());
  }

  show(event, d) {
    if (!this.el) return;
    if (d.isETF) return this.hide();

    if (this.tickerEl) this.tickerEl.textContent = d.ticker;
    if (this.nameEl) this.nameEl.textContent = d.fullName;
    if (this.sectorEl) this.sectorEl.textContent = d.sector;

    this.el.classList.add('visible');
    this.el.setAttribute('aria-hidden', 'false');
    this.position(event.clientX, event.clientY);
  }

  move(event, d) {
    if (!this.el) return;
    if (d.isETF) return;
    this.position(event.clientX, event.clientY);
  }

  position(x, y) {
    if (!this.el) return;
    const pad = 14;
    const rect = this.el.getBoundingClientRect();
    const maxX = window.innerWidth - rect.width - 8;
    const maxY = window.innerHeight - rect.height - 8;

    const left = Math.min(maxX, x + pad);
    const top = Math.min(maxY, y + pad);
    this.el.style.transform = `translate(${left}px, ${top}px)`;
  }

  hide() {
    if (!this.el) return;
    this.el.classList.remove('visible');
    this.el.setAttribute('aria-hidden', 'true');
    this.el.style.transform = 'translate(-9999px, -9999px)';
  }
}

function createLinkedSelection(tableScrollport) {
  let activeTicker = null;
  let circlesByTicker = new Map();
  let rowsByTicker = new Map();

  function revealRow(row) {
    if (!tableScrollport || !row) return;

    const header = tableScrollport.querySelector('thead');
    const headerHeight = header ? header.getBoundingClientRect().height : 0;

    const containerRect = tableScrollport.getBoundingClientRect();
    const rowRect = row.getBoundingClientRect();
    const rowTop = rowRect.top - containerRect.top + tableScrollport.scrollTop;
    const rowBottom = rowTop + rowRect.height;

    const viewTop = tableScrollport.scrollTop + headerHeight;
    const viewBottom = tableScrollport.scrollTop + tableScrollport.clientHeight;

    if (rowTop < viewTop) {
      tableScrollport.scrollTop = Math.max(0, rowTop - headerHeight - 6);
      return;
    }

    if (rowBottom > viewBottom) {
      tableScrollport.scrollTop = rowBottom - tableScrollport.clientHeight + 6;
    }
  }

  function updateClasses() {
    for (const [ticker, node] of circlesByTicker.entries()) {
      const selected = ticker === activeTicker;
      node.classList.toggle('selected', selected);
      node.setAttribute('aria-pressed', selected ? 'true' : 'false');
    }

    for (const [ticker, row] of rowsByTicker.entries()) {
      const selected = ticker === activeTicker;
      row.classList.toggle('selected', selected);
      row.setAttribute('aria-selected', selected ? 'true' : 'false');
    }
  }

  function select(ticker, { scroll = true } = {}) {
    const normalized = ticker ? String(ticker).trim().toUpperCase() : null;
    if (normalized === activeTicker) return;

    activeTicker = normalized;
    updateClasses();

    if (scroll && activeTicker) {
      revealRow(rowsByTicker.get(activeTicker));
    }
  }

  function clear({ scroll = false } = {}) {
    select(null, { scroll });
  }

  function bind(circleNodes, rowNodes) {
    circlesByTicker = new Map(
      circleNodes
        .map((node) => [node.getAttribute('data-ticker'), node])
        .filter(([ticker]) => ticker),
    );

    rowsByTicker = new Map(
      rowNodes
        .map((node) => [node.getAttribute('data-ticker'), node])
        .filter(([ticker]) => ticker),
    );

    d3.selectAll(circleNodes)
      .on('click.linked', (event, d) => {
        event.stopPropagation();
        select(d.ticker, { scroll: true });
      })
      .on('keydown.linked', (event, d) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        event.stopPropagation();
        select(d.ticker, { scroll: true });
      });

    d3.selectAll(rowNodes)
      .on('click.linked', (event, d) => {
        event.stopPropagation();
        select(d.ticker, { scroll: false });
      })
      .on('keydown.linked', (event, d) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        select(d.ticker, { scroll: false });
      });

    d3.select('#chart').on('click.linked', (event) => {
      if (event.target === event.currentTarget) clear();
    });

    updateClasses();
  }

  return { bind, select, clear };
}

async function loadStockRows() {
  const snapshotEl = document.getElementById('stock-snapshot');
  const snapshot = snapshotEl ? JSON.parse(snapshotEl.textContent) : [];

  if (location.protocol === 'file:') return snapshot;

  try {
    return await d3.csv('data/stock-descriptions.csv');
  } catch (error) {
    console.warn('Could not fetch CSV; using the embedded snapshot instead.', error);
    return snapshot;
  }
}

async function main() {
  const statusEl = document.getElementById('status');
  if (statusEl) statusEl.textContent = '';

  const source = await loadStockRows();

  const stocks = source
    .map((row) => {
      const ticker = String(row.ticker ?? '').trim().toUpperCase();
      const sectorRaw = String(row.sector ?? '').trim();
      const sector = sectorRaw || 'Unknown';
      const isETF = sector.toUpperCase() === 'ETF';
      const fullName = String(row['full name'] ?? '').trim();
      const cap = Number(row.marketCap);

      return {
        ticker,
        sector: isETF ? 'ETF' : sector,
        isETF,
        fullName,
        marketCap: !isETF && Number.isFinite(cap) && cap > 0 ? cap : null,
      };
    })
    .filter((d) => d.ticker)
    .sort((a, b) => d3.ascending(a.ticker, b.ticker));

  const unique = new Set(stocks.map((d) => d.ticker));
  if (!stocks.length || unique.size !== stocks.length) {
    throw new Error('Expected a non-empty stock list with unique tickers.');
  }

  const sectors = [...new Set(stocks.map((d) => d.sector))].sort((a, b) => {
    if (a === 'ETF' && b !== 'ETF') return 1;
    if (a !== 'ETF' && b === 'ETF') return -1;
    return d3.ascending(a, b);
  });

  const color = d3.scaleOrdinal(sectors, d3.schemeTableau10);

  const circles = renderSectorBubbles('#chart', '#legend', stocks, color);
  const rows = renderStockTable('#stock-rows', stocks);

  const linked = createLinkedSelection(document.getElementById('table-scroll'));
  linked.bind(circles.nodes(), rows.nodes());

  new TooltipHandler('#tooltip').attach(circles);
}

main().catch((error) => {
  const statusEl = document.getElementById('status');
  if (statusEl) {
    statusEl.textContent =
      'Could not load or render the stock data. Please check the console.';
  }
  console.error(error);
});
