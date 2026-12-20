/* global d3 */

(() => {
  const STOCKS = [{"ticker":"AMZN","sector":"Information Technology","fullName":"Amazon.com, Inc.","marketCap":1641026945024.0},{"ticker":"MSFT","sector":"Information Technology","fullName":"Microsoft Corporation","marketCap":2252284624896.0},{"ticker":"AAPL","sector":"Information Technology","fullName":"Apple Inc.","marketCap":2676055080960.0},{"ticker":"INTC","sector":"Information Technology","fullName":"Intel Corporation","marketCap":193216397312.0},{"ticker":"NFLX","sector":"Information Technology","fullName":"Netflix, Inc.","marketCap":168972320768.0},{"ticker":"CSCO","sector":"Information Technology","fullName":"Cisco Systems, Inc.","marketCap":232508899328.0},{"ticker":"AMD","sector":"Information Technology","fullName":"Advanced Micro Devices, Inc.","marketCap":184640258048.0},{"ticker":"FB","sector":"Information Technology","fullName":"Meta Platforms, Inc.","marketCap":589272776704.0},{"ticker":"NVDA","sector":"Information Technology","fullName":"NVIDIA Corporation","marketCap":659208732672.0},{"ticker":"TSM","sector":"Information Technology","fullName":"Taiwan Semiconductor Manufacturing Company Limited","marketCap":553428582400.0},{"ticker":"BA","sector":"Industry","fullName":"The Boeing Company","marketCap":113843945472.0},{"ticker":"TSLA","sector":"Industry","fullName":"Tesla, Inc.","marketCap":935729627136.0},{"ticker":"CSL","sector":"Industry","fullName":"Carlisle Companies Incorporated","marketCap":12796552192.0},{"ticker":"FDX","sector":"Industry","fullName":"FedEx Corporation","marketCap":58004361216.0},{"ticker":"GE","sector":"Industry","fullName":"General Electric Company","marketCap":105084002304.0},{"ticker":"HON","sector":"Industry","fullName":"Honeywell International Inc.","marketCap":133542674432.0},{"ticker":"MMM","sector":"Industry","fullName":"3M Company","marketCap":84705558528.0},{"ticker":"NLSN","sector":"Industry","fullName":"Nielsen Holdings plc","marketCap":8785813504.0},{"ticker":"RHI","sector":"Industry","fullName":"Robert Half International Inc.","marketCap":13321060352.0},{"ticker":"UPS","sector":"Industry","fullName":"United Parcel Service, Inc.","marketCap":175445098496.0},{"ticker":"MPC","sector":"Energy","fullName":"Marathon Petroleum Corporation","marketCap":45047865344.0},{"ticker":"CLR","sector":"Energy","fullName":"Continental Resources, Inc.","marketCap":22289037312.0},{"ticker":"HFC","sector":"Energy","fullName":"HF Sinclair Corporation","marketCap":5931642880.0},{"ticker":"MRO","sector":"Energy","fullName":"Marathon Oil Corporation","marketCap":16939173888.0},{"ticker":"PXD","sector":"Energy","fullName":"Pioneer Natural Resources Company","marketCap":58258157568.0},{"ticker":"TRGP","sector":"Energy","fullName":"Targa Resources Corp.","marketCap":16051697664.0},{"ticker":"DVN","sector":"Energy","fullName":"Devon Energy Corporation","marketCap":39456538624.0},{"ticker":"NEE","sector":"Energy","fullName":"NextEra Energy, Inc.","marketCap":161670889472.0},{"ticker":"EOG","sector":"Energy","fullName":"EOG Resources, Inc.","marketCap":67788046336.0},{"ticker":"XOM","sector":"Energy","fullName":"Exxon Mobil Corporation","marketCap":358105841664.0},{"ticker":"JPM","sector":"Financial","fullName":"JPMorgan Chase & Co.","marketCap":413688692736.0},{"ticker":"V","sector":"Financial","fullName":"Visa Inc.","marketCap":425984884736.0},{"ticker":"MA","sector":"Financial","fullName":"Mastercard Incorporated","marketCap":339492438016.0},{"ticker":"C","sector":"Financial","fullName":"Citigroup Inc.","marketCap":113604034560.0},{"ticker":"BAC","sector":"Financial","fullName":"Bank of America Corporation","marketCap":345982500864.0},{"ticker":"WFC","sector":"Financial","fullName":"Wells Fargo & Company","marketCap":196144660480.0},{"ticker":"SCHW","sector":"Financial","fullName":"The Charles Schwab Corporation","marketCap":163315810304.0},{"ticker":"MET","sector":"Financial","fullName":"MetLife, Inc.","marketCap":56476585984.0},{"ticker":"BLK","sector":"Financial","fullName":"BlackRock, Inc.","marketCap":112296706048.0},{"ticker":"RY","sector":"Financial","fullName":"Royal Bank of Canada","marketCap":159908069376.0},{"ticker":"SPY","sector":"ETF","fullName":"SPDR S&P 500 ETF Trust","marketCap":null},{"ticker":"VOO","sector":"ETF","fullName":"Vanguard S&P 500 ETF","marketCap":null},{"ticker":"QQQ","sector":"ETF","fullName":"Invesco QQQ Trust","marketCap":null},{"ticker":"GLD","sector":"ETF","fullName":"SPDR Gold Shares","marketCap":null},{"ticker":"XLF","sector":"ETF","fullName":"Financial Select Sector SPDR Fund","marketCap":null},{"ticker":"VWO","sector":"ETF","fullName":"Vanguard FTSE Emerging Markets Index Fund ETF Shares","marketCap":null},{"ticker":"XLU","sector":"ETF","fullName":"Utilities Select Sector SPDR Fund","marketCap":null},{"ticker":"XLV","sector":"ETF","fullName":"The Select Sector SPDR Trust - The Health Care Select Sector SPDR Fund","marketCap":null},{"ticker":"VEA","sector":"ETF","fullName":"Vanguard FTSE Developed Markets Index Fund ETF Shares","marketCap":null},{"ticker":"VTV","sector":"ETF","fullName":"Vanguard Value Index Fund ETF Shares","marketCap":null}];

  const svg = d3.select('#bubble-chart');
  if (svg.empty()) return;

  const width = 720;
  const height = 560;
  const etfRadius = 14;

  svg.attr('viewBox', `0 0 ${width} ${height}`);

  const sectors = uniqueInOrder(STOCKS.map((d) => d.sector));

  const color = d3
    .scaleOrdinal()
    .domain(sectors)
    .range(d3.schemeTableau10.slice(0, Math.max(1, sectors.length)));

  const capValues = STOCKS.filter((d) => Number.isFinite(d.marketCap)).map((d) => d.marketCap);
  const capExtent = d3.extent(capValues);

  const radiusScale = d3.scaleSqrt().domain(capExtent).range([12, 52]);

  const nodes = STOCKS.map((d) => {
    const isEtf = !Number.isFinite(d.marketCap);
    const radius = isEtf ? etfRadius : radiusScale(d.marketCap);
    return { ...d, isEtf, radius };
  });

  const cx = width / 2;
  const cy = height / 2;
  const orbit = Math.min(width, height) * 0.23;

  const centers = new Map(
    sectors.map((s, i) => {
      const a = (i / sectors.length) * 2 * Math.PI - Math.PI / 2;
      return [s, { x: cx + orbit * Math.cos(a), y: cy + orbit * Math.sin(a) }];
    })
  );

  const grouped = d3.group(nodes, (d) => d.sector);
  for (const [sector, arr] of grouped) {
    arr.sort((a, b) => d3.ascending(a.ticker, b.ticker));
    const c = centers.get(sector);
    const cols = 5;

    arr.forEach((n, i) => {
      const col = i % cols;
      const row = Math.floor(i / cols);
      n.x = c.x + (col - (cols - 1) / 2) * 12;
      n.y = c.y + (row - 1) * 12;
    });
  }

  const simulation = d3
    .forceSimulation(nodes)
    .force('x', d3.forceX((d) => centers.get(d.sector).x).strength(0.11))
    .force('y', d3.forceY((d) => centers.get(d.sector).y).strength(0.11))
    .force('center', d3.forceCenter(cx, cy))
    .force('collide', d3.forceCollide((d) => d.radius + 2).iterations(2))
    .force('charge', d3.forceManyBody().strength(-6))
    .stop();

  for (let i = 0; i < 360; i += 1) simulation.tick();

  nodes.forEach((n) => {
    n.x = clamp(n.x, n.radius, width - n.radius);
    n.y = clamp(n.y, n.radius, height - n.radius);
  });

  const nodeG = svg.append('g').attr('class', 'nodes');

  const node = nodeG
    .selectAll('g.node')
    .data(nodes, (d) => d.ticker)
    .join('g')
    .attr('class', 'node')
    .attr('transform', (d) => `translate(${d.x.toFixed(2)},${d.y.toFixed(2)})`)
    .style('cursor', 'pointer');

  node
    .append('circle')
    .attr('r', (d) => d.radius)
    .attr('fill', (d) => color(d.sector))
    .attr('fill-opacity', 0.92)
    .attr('stroke', 'rgba(255, 255, 255, 0.85)')
    .attr('stroke-width', 1);

  node
    .append('text')
    .attr('text-anchor', 'middle')
    .attr('dy', '0.35em')
    .attr('class', 'bubble-label')
    .style('pointer-events', 'none')
    .style('font-size', (d) => `${Math.max(9, Math.min(14, d.radius / 2.1))}px`)
    .text((d) => d.ticker);

  const legend = svg.append('g').attr('class', 'legend').attr('transform', 'translate(16,16)');

  const legendItems = legend
    .selectAll('g.item')
    .data(sectors)
    .join('g')
    .attr('class', 'item')
    .attr('transform', (d, i) => `translate(0,${i * 22})`);

  legendItems
    .append('rect')
    .attr('x', 0)
    .attr('y', -10)
    .attr('width', 12)
    .attr('height', 12)
    .attr('rx', 2)
    .attr('fill', (d) => color(d));

  legendItems
    .append('text')
    .attr('x', 18)
    .attr('y', 0)
    .attr('dominant-baseline', 'middle')
    .text((d) => d);

  const tooltip = d3.select('#tooltip');

  function hideTooltip() {
    tooltip.classed('visible', false).attr('aria-hidden', 'true');
  }

  function moveTooltip(event) {
    const pad = 12;
    tooltip.style('left', `${event.clientX + pad}px`).style('top', `${event.clientY + pad}px`);
  }

  function showTooltip(event, d) {
    tooltip
      .classed('visible', true)
      .attr('aria-hidden', 'false')
      .html(
        `<div class="tt-title">${escapeHtml(d.ticker)}</div>` +
          `<div>${escapeHtml(d.fullName)}</div>` +
          `<div class="tt-muted">${escapeHtml(d.sector)}</div>`
      );
    moveTooltip(event);
  }

  node.on('mouseenter', (event, d) => {
    if (d.isEtf) return;
    showTooltip(event, d);
  });

  node.on('mousemove', (event, d) => {
    if (d.isEtf) return;
    moveTooltip(event);
  });

  node.on('mouseleave', (event, d) => {
    if (d.isEtf) return;
    hideTooltip();
  });

  const tbody = d3.select('#stock-table tbody');

  const rows = tbody
    .selectAll('tr')
    .data(nodes, (d) => d.ticker)
    .join('tr')
    .attr('data-ticker', (d) => d.ticker)
    .style('cursor', 'pointer');

  rows.append('td').text((d) => d.ticker);
  rows.append('td').text((d) => d.fullName);
  rows.append('td').text((d) => d.sector);
  rows
    .append('td')
    .attr('class', 'num')
    .text((d) => formatMarketCap(d.marketCap));

  let selectedTicker = null;

  function setSelected(ticker) {
    selectedTicker = ticker;
    node.classed('selected', (d) => d.ticker === selectedTicker);
    rows.classed('selected', (d) => d.ticker === selectedTicker);

    if (selectedTicker) {
      const rowEl = tbody.select(`tr[data-ticker="${cssEscape(selectedTicker)}"]`).node();
      if (rowEl) rowEl.scrollIntoView({ block: 'nearest' });
    }
  }

  node.on('click', (event, d) => {
    event.stopPropagation();
    setSelected(d.ticker);
  });

  rows.on('click', (event, d) => {
    event.stopPropagation();
    setSelected(d.ticker);
  });

  d3.select(document.body).on('click', (event) => {
    const t = event.target;
    if (t && t.closest && (t.closest('.node') || t.closest('#stock-table'))) return;
    setSelected(null);
  });

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => {
      switch (c) {
        case '&':
          return '&amp;';
        case '<':
          return '&lt;';
        case '>':
          return '&gt;';
        case '"':
          return '&quot;';
        case "'":
          return '&#39;';
        default:
          return c;
      }
    });
  }

  function trimZeros(str) {
    return str.replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
  }

  function formatMarketCap(value) {
    if (!Number.isFinite(value)) return '—';

    const abs = Math.abs(value);
    if (abs >= 1e12) return `${trimZeros((value / 1e12).toFixed(2))}T`;
    if (abs >= 1e9) return `${trimZeros((value / 1e9).toFixed(2))}B`;
    if (abs >= 1e6) return `${trimZeros((value / 1e6).toFixed(2))}M`;

    return String(Math.round(value));
  }

  function clamp(x, lo, hi) {
    return Math.max(lo, Math.min(hi, x));
  }

  function uniqueInOrder(arr) {
    const seen = new Set();
    const out = [];

    for (const v of arr) {
      if (seen.has(v)) continue;
      seen.add(v);
      out.push(v);
    }

    return out;
  }

  function cssEscape(value) {
    if (window.CSS && typeof window.CSS.escape === 'function') return window.CSS.escape(value);
    return String(value).replace(/[^a-zA-Z0-9_-]/g, '\\$&');
  }
})();
