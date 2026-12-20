(() => {
  const STOCKS = Array.isArray(window.STOCKS_DATA) ? window.STOCKS_DATA.slice() : [];
  const PRICE = window.PRICE_DATA && typeof window.PRICE_DATA === 'object' ? window.PRICE_DATA : {};

  const BUBBLE_W = 720;
  const BUBBLE_H = 600;
  const SPARK_H = 120;

  const bubbleSvg = d3
    .select('#bubbleChart')
    .attr('viewBox', `0 0 ${BUBBLE_W} ${BUBBLE_H}`)
    .attr('preserveAspectRatio', 'xMidYMid meet');

  const sparkSvg = d3
    .select('#sparkline')
    .attr('viewBox', `0 0 ${BUBBLE_W} ${SPARK_H}`)
    .attr('preserveAspectRatio', 'xMidYMid meet');

  const detailsLabel = d3.select('#detailsLabel');

  if (!STOCKS.length) {
    bubbleSvg
      .append('text')
      .attr('x', 18)
      .attr('y', 28)
      .attr('fill', '#666')
      .text('No stock data found.');
    return;
  }

  const sectors = Array.from(new Set(STOCKS.map((d) => d.sector))).sort(d3.ascending);
  const color = d3
    .scaleOrdinal()
    .domain(sectors)
    .range(sectors.map((_, i) => d3.schemeTableau10[i % d3.schemeTableau10.length]));

  const legend = d3.select('#legend');
  legend
    .selectAll('.legend-item')
    .data(sectors)
    .enter()
    .append('div')
    .attr('class', 'legend-item')
    .each(function (sector) {
      const item = d3.select(this);
      item.append('span').attr('class', 'legend-swatch').style('background', color(sector));
      item.append('span').text(sector);
    });

  const marketCaps = STOCKS.filter((d) => d.marketCap != null && Number.isFinite(+d.marketCap)).map(
    (d) => +d.marketCap
  );
  const capExtent = d3.extent(marketCaps);
  const rScale = d3.scaleSqrt().domain(capExtent).range([10, 52]);
  const etfRadius = 16;

  const center = { x: BUBBLE_W / 2, y: BUBBLE_H / 2 };
  const ringR = Math.min(BUBBLE_W, BUBBLE_H) * 0.23;

  const sectorCenters = new Map(
    sectors.map((sector, i) => {
      const a = (2 * Math.PI * i) / sectors.length - Math.PI / 2;
      return [sector, { x: center.x + ringR * Math.cos(a), y: center.y + ringR * Math.sin(a) }];
    })
  );

  const rng = d3.randomLcg(0.42);

  const nodes = STOCKS.map((d) => {
    const marketCap = d.marketCap != null && Number.isFinite(+d.marketCap) ? +d.marketCap : null;
    return {
      ticker: String(d.ticker || '').toUpperCase(),
      sector: String(d.sector || ''),
      fullName: String(d.fullName || ''),
      isETF: !!d.isETF || marketCap == null || String(d.sector || '') === 'ETF',
      marketCap,
      r: marketCap != null ? rScale(marketCap) : etfRadius,
      x: center.x + (rng() - 0.5) * 60,
      y: center.y + (rng() - 0.5) * 60,
    };
  });

  const nodesByTicker = new Map(nodes.map((d) => [d.ticker, d]));

  const chartRoot = bubbleSvg.append('g').attr('class', 'chart-root');

  const nodeSel = chartRoot
    .selectAll('g.node')
    .data(nodes, (d) => d.ticker)
    .enter()
    .append('g')
    .attr('class', (d) => `node${d.isETF ? ' etf' : ''}`)
    .style('cursor', 'pointer');

  nodeSel
    .append('circle')
    .attr('r', (d) => d.r)
    .attr('fill', (d) => color(d.sector));

  nodeSel
    .append('text')
    .text((d) => d.ticker)
    .attr('text-anchor', 'middle')
    .attr('dy', '0.35em')
    .attr('pointer-events', 'none');

  const simulation = d3
    .forceSimulation(nodes)
    .force(
      'x',
      d3
        .forceX((d) => sectorCenters.get(d.sector)?.x ?? center.x)
        .strength(0.18)
    )
    .force(
      'y',
      d3
        .forceY((d) => sectorCenters.get(d.sector)?.y ?? center.y)
        .strength(0.18)
    )
    .force('collide', d3.forceCollide((d) => d.r + 1.6).iterations(2))
    .force('charge', d3.forceManyBody().strength(-6))
    .force('center', d3.forceCenter(center.x, center.y))
    .stop();

  for (let i = 0; i < 300; i += 1) simulation.tick();

  nodeSel.attr('transform', (d) => `translate(${d.x},${d.y})`);

  const tooltip = d3.select('#tooltip');

  function escapeHtml(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function moveTooltip(event) {
    const node = tooltip.node();
    if (!node) return;

    const pad = 12;
    const offset = 14;
    const rect = node.getBoundingClientRect();

    const vw = window.innerWidth;
    const vh = window.innerHeight;

    let x = event.clientX + offset;
    let y = event.clientY + offset;

    if (x + rect.width + pad > vw) x = event.clientX - rect.width - offset;
    if (y + rect.height + pad > vh) y = event.clientY - rect.height - offset;

    tooltip.style('left', `${Math.max(pad, x)}px`).style('top', `${Math.max(pad, y)}px`);
  }

  function showTooltip(event, d) {
    tooltip
      .html(
        `<div class="tt-title">${escapeHtml(d.ticker)} — ${escapeHtml(d.fullName)}</div>` +
          `<div class="tt-sub">Sector: ${escapeHtml(d.sector)}</div>`
      )
      .classed('visible', true)
      .attr('aria-hidden', 'false');

    moveTooltip(event);
  }

  function hideTooltip() {
    tooltip.classed('visible', false).attr('aria-hidden', 'true');
  }

  nodeSel
    .on('mouseenter', (event, d) => {
      if (d.isETF) return;
      showTooltip(event, d);
    })
    .on('mousemove', (event, d) => {
      if (d.isETF) return;
      moveTooltip(event);
    })
    .on('mouseleave', (event, d) => {
      if (d.isETF) return;
      hideTooltip();
    })
    .on('click', (event, d) => {
      setSelected(d.ticker);
    });

  const tableData = nodes
    .slice()
    .sort((a, b) => d3.ascending(a.sector, b.sector) || d3.ascending(a.ticker, b.ticker));

  const columns = [
    { label: 'Ticker symbol', value: (d) => d.ticker, className: '' },
    { label: 'Full company name', value: (d) => d.fullName, className: '' },
    { label: 'Sector', value: (d) => d.sector, className: '' },
    { label: 'Market cap', value: (d) => formatMarketCap(d.marketCap), className: 'num' },
  ];

  const table = d3.select('#tableContainer').append('table');

  table
    .append('thead')
    .append('tr')
    .selectAll('th')
    .data(columns)
    .enter()
    .append('th')
    .attr('class', (d) => d.className)
    .text((d) => d.label);

  const rows = table
    .append('tbody')
    .selectAll('tr')
    .data(tableData, (d) => d.ticker)
    .enter()
    .append('tr')
    .attr('data-ticker', (d) => d.ticker)
    .on('click', (event, d) => {
      setSelected(d.ticker);
    });

  columns.forEach((col) => {
    rows.append('td').attr('class', col.className).text((d) => col.value(d));
  });

  let selectedTicker = null;

  function setSelected(ticker) {
    selectedTicker = ticker;
    updateSelection();
    updateSparkline();
  }

  function updateSelection() {
    nodeSel
      .classed('selected', (d) => d.ticker === selectedTicker)
      .classed('dimmed', (d) => selectedTicker != null && d.ticker !== selectedTicker);

    rows.classed('selected', (d) => d.ticker === selectedTicker);

    if (selectedTicker) {
      const rowNode = rows.filter((d) => d.ticker === selectedTicker).node();
      if (rowNode && rowNode.scrollIntoView) {
        rowNode.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      }
    }
  }

  function updateSparkline() {
    sparkSvg.selectAll('*').remove();

    const d = selectedTicker ? nodesByTicker.get(selectedTicker) : null;
    if (!d) {
      detailsLabel.text('Select a stock to see its sparkline.');
      return;
    }

    const series = PRICE[d.ticker];

    sparkSvg
      .append('rect')
      .attr('class', 'sparkline-bg')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', BUBBLE_W)
      .attr('height', SPARK_H)
      .attr('rx', 10)
      .attr('ry', 10);

    if (!series || !Array.isArray(series) || series.length === 0) {
      detailsLabel.text(`${d.ticker} — no price history found.`);
      sparkSvg
        .append('text')
        .attr('x', 12)
        .attr('y', 34)
        .attr('fill', '#6a6f87')
        .attr('font-size', 12)
        .text('No price history data available.');
      return;
    }

    detailsLabel.text(`${d.ticker} — ${d.fullName}`);

    const data = series
      .slice(-220)
      .map(([dateStr, close]) => ({
        date: new Date(`${dateStr}T00:00:00Z`),
        close: +close,
      }))
      .filter((p) => Number.isFinite(p.close) && !Number.isNaN(p.date.getTime()));

    if (!data.length) {
      detailsLabel.text(`${d.ticker} — no usable price history points.`);
      return;
    }

    const margin = { top: 10, right: 14, bottom: 22, left: 42 };
    const innerW = BUBBLE_W - margin.left - margin.right;
    const innerH = SPARK_H - margin.top - margin.bottom;

    const x = d3
      .scaleTime()
      .domain(d3.extent(data, (p) => p.date))
      .range([margin.left, margin.left + innerW]);

    const y = d3
      .scaleLinear()
      .domain(d3.extent(data, (p) => p.close))
      .nice()
      .range([margin.top + innerH, margin.top]);

    const xAxis = d3.axisBottom(x).ticks(5).tickSizeOuter(0);
    const yAxis = d3.axisLeft(y).ticks(4).tickSizeOuter(0);

    sparkSvg
      .append('g')
      .attr('class', 'sparkline-axis')
      .attr('transform', `translate(0,${margin.top + innerH})`)
      .call(xAxis);

    sparkSvg
      .append('g')
      .attr('class', 'sparkline-axis')
      .attr('transform', `translate(${margin.left},0)`)
      .call(yAxis);

    const line = d3
      .line()
      .x((p) => x(p.date))
      .y((p) => y(p.close));

    sparkSvg.append('path').datum(data).attr('class', 'sparkline-path').attr('d', line);

    const last = data[data.length - 1];
    sparkSvg
      .append('circle')
      .attr('cx', x(last.date))
      .attr('cy', y(last.close))
      .attr('r', 2.8)
      .attr('fill', '#2b5cff');

    sparkSvg
      .append('text')
      .attr('x', BUBBLE_W - 12)
      .attr('y', margin.top + 12)
      .attr('text-anchor', 'end')
      .attr('fill', '#444a66')
      .attr('font-size', 11)
      .text(`Last close: ${last.close.toFixed(2)}`);
  }

  function trimZeros(str) {
    return String(str).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
  }

  function formatMarketCap(value) {
    if (value == null || !Number.isFinite(+value)) return '—';

    const v = +value;
    const abs = Math.abs(v);

    if (abs >= 1e12) return `${trimZeros((v / 1e12).toFixed(2))}T`;
    if (abs >= 1e9) return `${trimZeros((v / 1e9).toFixed(2))}B`;
    if (abs >= 1e6) return `${trimZeros((v / 1e6).toFixed(2))}M`;
    if (abs >= 1e3) return `${trimZeros((v / 1e3).toFixed(2))}K`;

    return trimZeros(v.toFixed(0));
  }

  const initial = tableData.find((d) => !d.isETF) || tableData[0];
  setSelected(initial?.ticker ?? null);
})();
