/* global d3 */
(() => {
  'use strict';

  const STOCKS = [{"ticker":"GLD","sector":"ETF","fullName":"SPDR Gold Shares","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":102.89,"priceEndClose":121.13,"priceChangePct":0.17727670327534262},{"ticker":"QQQ","sector":"ETF","fullName":"Invesco QQQ Trust","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":107.55,"priceEndClose":153.68,"priceChangePct":0.42891678289167845},{"ticker":"SPY","sector":"ETF","fullName":"SPDR S&P 500 ETF Trust","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":194.03,"priceEndClose":258.09,"priceChangePct":0.3301551306498993},{"ticker":"VEA","sector":"ETF","fullName":"Vanguard FTSE Developed Markets Index Fund ETF Shares","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":34.388,"priceEndClose":44.04,"priceChangePct":0.2806793067349076},{"ticker":"VOO","sector":"ETF","fullName":"Vanguard S&P 500 ETF","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":177.92,"priceEndClose":237.04,"priceChangePct":0.3322841726618706},{"ticker":"VTV","sector":"ETF","fullName":"Vanguard Value Index Fund ETF Shares","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":77.025,"priceEndClose":101.56,"priceChangePct":0.31853294384939956},{"ticker":"VWO","sector":"ETF","fullName":"Vanguard FTSE Emerging Markets Index Fund ETF Shares","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":30.387,"priceEndClose":44.59,"priceChangePct":0.46740382400368596},{"ticker":"XLF","sector":"ETF","fullName":"Financial Select Sector SPDR Fund","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":18.411,"priceEndClose":26.08,"priceChangePct":0.416544457118027},{"ticker":"XLU","sector":"ETF","fullName":"Utilities Select Sector SPDR Fund","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":40.796,"priceEndClose":55.51,"priceChangePct":0.3606726149622512},{"ticker":"XLV","sector":"ETF","fullName":"The Select Sector SPDR Trust - The Health Care Select Sector SPDR Fund","marketCap":null,"isETF":true,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":68.844,"priceEndClose":81.2,"priceChangePct":0.17947824066004303},{"ticker":"CLR","sector":"Energy","fullName":"Continental Resources, Inc.","marketCap":22289037312.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":23.290000915527344,"priceEndClose":46.68999862670898,"priceChangePct":1.0047229193357805},{"ticker":"DVN","sector":"Energy","fullName":"Devon Energy Corporation","marketCap":39456538624.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":32.31999969482422,"priceEndClose":40.40999984741211,"priceChangePct":0.25030941302525567},{"ticker":"EOG","sector":"Energy","fullName":"EOG Resources, Inc.","marketCap":67788046336.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":69.68000030517578,"priceEndClose":104.58000183105467,"priceChangePct":0.5008610989240558},{"ticker":"HFC","sector":"Energy","fullName":"HF Sinclair Corporation","marketCap":5931642880.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":40.2400016784668,"priceEndClose":42.04999923706055,"priceChangePct":0.044980056736983576},{"ticker":"MPC","sector":"Energy","fullName":"Marathon Petroleum Corporation","marketCap":45047865344.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":51.2400016784668,"priceEndClose":61.720001220703125,"priceChangePct":0.2045276970910106},{"ticker":"MRO","sector":"Energy","fullName":"Marathon Oil Corporation","marketCap":16939173888.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":12.81999969482422,"priceEndClose":15.619999885559082,"priceChangePct":0.21840875642651514},{"ticker":"NEE","sector":"Energy","fullName":"NextEra Energy, Inc.","marketCap":161670889472.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":25.89249992370605,"priceEndClose":38.790000915527344,"priceChangePct":0.4981172551829536},{"ticker":"PXD","sector":"Energy","fullName":"Pioneer Natural Resources Company","marketCap":58258157568.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":124.3499984741211,"priceEndClose":158.92999267578125,"priceChangePct":0.27808600422988117},{"ticker":"TRGP","sector":"Energy","fullName":"Targa Resources Corp.","marketCap":16051697664.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":26.799999237060547,"priceEndClose":44.130001068115234,"priceChangePct":0.6466418777762422},{"ticker":"XOM","sector":"Energy","fullName":"Exxon Mobil Corporation","marketCap":358105841664.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":77.45999908447266,"priceEndClose":82.94000244140625,"priceChangePct":0.07074623575656735},{"ticker":"BAC","sector":"Financial","fullName":"Bank of America Corporation","marketCap":345982500864.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":16.43000030517578,"priceEndClose":26.51000022888184,"priceChangePct":0.6135118524940413},{"ticker":"BLK","sector":"Financial","fullName":"BlackRock, Inc.","marketCap":112296706048.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":333.1000061035156,"priceEndClose":465.8299865722656,"priceChangePct":0.3984688623136867},{"ticker":"C","sector":"Financial","fullName":"Citigroup Inc.","marketCap":113604034560.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":51.130001068115234,"priceEndClose":72.25,"priceChangePct":0.4130647074258569},{"ticker":"JPM","sector":"Financial","fullName":"JPMorgan Chase & Co.","marketCap":413688692736.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":63.619998931884766,"priceEndClose":97.51000213623048,"priceChangePct":0.5326941806558392},{"ticker":"MA","sector":"Financial","fullName":"Mastercard Incorporated","marketCap":339492438016.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":94.80999755859376,"priceEndClose":149.5399932861328,"priceChangePct":0.5772597525246768},{"ticker":"MET","sector":"Financial","fullName":"MetLife, Inc.","marketCap":56476585984.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":42.174686431884766,"priceEndClose":52.20000076293945,"priceChangePct":0.23770927964684008},{"ticker":"RY","sector":"Financial","fullName":"Royal Bank of Canada","marketCap":159908069376.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":52.400001525878906,"priceEndClose":78.73999786376953,"priceChangePct":0.5026716711998955},{"ticker":"SCHW","sector":"Financial","fullName":"The Charles Schwab Corporation","marketCap":163315810304.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":31.979999542236328,"priceEndClose":44.27000045776367,"priceChangePct":0.38430272330979265},{"ticker":"V","sector":"Financial","fullName":"Visa Inc.","marketCap":425984884736.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":75.69999694824219,"priceEndClose":111.87999725341795,"priceChangePct":0.47793925711665297},{"ticker":"WFC","sector":"Financial","fullName":"Wells Fargo & Company","marketCap":196144660480.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":52.90999984741211,"priceEndClose":53.810001373291016,"priceChangePct":0.017010045898212756},{"ticker":"BA","sector":"Industry","fullName":"The Boeing Company","marketCap":113843945472.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":140.5,"priceEndClose":260.8500061035156,"priceChangePct":0.8565836733346308},{"ticker":"CSL","sector":"Industry","fullName":"Carlisle Companies Incorporated","marketCap":12796552192.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":86.38999938964844,"priceEndClose":109.06999969482422,"priceChangePct":0.2625303908486123},{"ticker":"FDX","sector":"Industry","fullName":"FedEx Corporation","marketCap":58004361216.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":143.42999267578125,"priceEndClose":218.1499938964844,"priceChangePct":0.5209510216569921},{"ticker":"GE","sector":"Industry","fullName":"General Electric Company","marketCap":105084002304.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":236.23077392578125,"priceEndClose":157.61538696289062,"priceChangePct":-0.332790625270482},{"ticker":"HON","sector":"Industry","fullName":"Honeywell International Inc.","marketCap":133542674432.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":97.787109375,"priceEndClose":139.69398498535156,"priceChangePct":0.4285521463738591},{"ticker":"MMM","sector":"Industry","fullName":"3M Company","marketCap":84705558528.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":146.82000732421875,"priceEndClose":227.4499969482422,"priceChangePct":0.5491757635318077},{"ticker":"NLSN","sector":"Industry","fullName":"Nielsen Holdings plc","marketCap":8785813504.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":45.66999816894531,"priceEndClose":36.619998931884766,"priceChangePct":-0.1981607094351575},{"ticker":"RHI","sector":"Industry","fullName":"Robert Half International Inc.","marketCap":13321060352.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":46.13999938964844,"priceEndClose":52.900001525878906,"priceChangePct":0.1465106680895858},{"ticker":"TSLA","sector":"Industry","fullName":"Tesla, Inc.","marketCap":935729627136.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":44.68199920654297,"priceEndClose":60.59799957275391,"priceChangePct":0.35620609303176165},{"ticker":"UPS","sector":"Industry","fullName":"United Parcel Service, Inc.","marketCap":175445098496.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":94.83999633789062,"priceEndClose":113.2300033569336,"priceChangePct":0.19390560659159117},{"ticker":"AAPL","sector":"Information Technology","fullName":"Apple Inc.","marketCap":2676055080960.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":26.337499618530277,"priceEndClose":43.66749954223633,"priceChangePct":0.6579971589828968},{"ticker":"AMD","sector":"Information Technology","fullName":"Advanced Micro Devices, Inc.","marketCap":184640258048.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":2.7699999809265137,"priceEndClose":11.260000228881836,"priceChangePct":3.0649820600776954},{"ticker":"AMZN","sector":"Information Technology","fullName":"Amazon.com, Inc.","marketCap":1641026945024.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":636.989990234375,"priceEndClose":1125.3499755859375,"priceChangePct":0.766668225307394},{"ticker":"CSCO","sector":"Information Technology","fullName":"Cisco Systems, Inc.","marketCap":232508899328.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":26.40999984741211,"priceEndClose":33.9900016784668,"priceChangePct":0.28701256625707416},{"ticker":"FB","sector":"Information Technology","fullName":"Meta Platforms, Inc.","marketCap":589272776704.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":102.22000122070312,"priceEndClose":178.4600067138672,"priceChangePct":0.7458423457514378},{"ticker":"INTC","sector":"Information Technology","fullName":"Intel Corporation","marketCap":193216397312.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":33.9900016784668,"priceEndClose":45.58000183105469,"priceChangePct":0.3409826296045857},{"ticker":"MSFT","sector":"Information Technology","fullName":"Microsoft Corporation","marketCap":2252284624896.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":54.79999923706055,"priceEndClose":83.87000274658203,"priceChangePct":0.5304745239825077},{"ticker":"NFLX","sector":"Information Technology","fullName":"Netflix, Inc.","marketCap":168972320768.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":109.95999908447266,"priceEndClose":192.0200042724609,"priceChangePct":0.7462714248019293},{"ticker":"NVDA","sector":"Information Technology","fullName":"NVIDIA Corporation","marketCap":659208732672.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":8.092499732971191,"priceEndClose":54.03499984741211,"priceChangePct":5.6771704208105},{"ticker":"TSM","sector":"Information Technology","fullName":"Taiwan Semiconductor Manufacturing Company Limited","marketCap":553428582400.0,"isETF":false,"priceStartDate":"2016-01-04","priceEndDate":"2017-11-10","priceStartClose":22.09000015258789,"priceEndClose":41.720001220703125,"priceChangePct":0.8886374346998607}];

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function hashCode(str) {
    let h = 0;
    for (let i = 0; i < str.length; i += 1) {
      h = (Math.imul(31, h) + str.charCodeAt(i)) | 0;
    }
    return h >>> 0;
  }

  function formatMarketCap(value) {
    if (value == null || !Number.isFinite(value)) return '—';

    const abs = Math.abs(value);
    const units = [
      { v: 1e12, s: 'T' },
      { v: 1e9, s: 'B' },
      { v: 1e6, s: 'M' },
      { v: 1e3, s: 'K' },
    ];

    for (const u of units) {
      if (abs >= u.v) {
        const x = value / u.v;
        const str = x.toFixed(2).replace(/\.00$/, '').replace(/(\.[0-9])0$/, '$1');
        return `${str}${u.s}`;
      }
    }

    return String(Math.round(value));
  }

  const stocks = STOCKS.map((d) => ({
    ticker: d.ticker,
    sector: d.sector,
    fullName: d.fullName,
    marketCap: d.marketCap == null ? null : +d.marketCap,
    isETF: !!d.isETF,
    priceStartDate: d.priceStartDate,
    priceEndDate: d.priceEndDate,
    priceStartClose: d.priceStartClose == null ? null : +d.priceStartClose,
    priceEndClose: d.priceEndClose == null ? null : +d.priceEndClose,
    priceChangePct: d.priceChangePct == null ? null : +d.priceChangePct,
    r: 0,
    x: 0,
    y: 0,
  }));

  const sectorDomain = Array.from(new Set(stocks.map((d) => d.sector))).sort(d3.ascending);
  const color = d3.scaleOrdinal(sectorDomain, d3.schemeTableau10.slice(0, sectorDomain.length));

  // ----- Legend -----
  const legend = d3.select('#legend');
  const legendItems = legend
    .selectAll('div.legend-item')
    .data(sectorDomain, (d) => d)
    .join('div')
    .attr('class', 'legend-item');

  legendItems
    .append('span')
    .attr('class', 'legend-swatch')
    .style('background', (d) => color(d));

  legendItems
    .append('span')
    .text((d) => d);

  // ----- Bubble chart -----
  const width = 760;
  const height = 560;

  const chart = d3.select('#chart');
  const svg = chart
    .append('svg')
    .attr('viewBox', `0 0 ${width} ${height}`)
    .attr('role', 'img');

  const plot = svg.append('g');

  const nonEtfCaps = stocks.filter((d) => !d.isETF && d.marketCap != null).map((d) => d.marketCap);
  const capExtent = d3.extent(nonEtfCaps);
  const capMedian = d3.median(nonEtfCaps);

  const rScale = d3.scaleSqrt().domain(capExtent).range([12, 58]);
  const etfRadius = capMedian ? rScale(capMedian) * 0.82 : 22;

  for (const d of stocks) {
    d.r = d.isETF ? etfRadius : rScale(d.marketCap);
  }

  const center = { x: width / 2, y: height / 2 };
  const ring = Math.min(width, height) * 0.18;

  const sectorCenters = new Map();
  sectorDomain.forEach((s, i) => {
    const a = (i / sectorDomain.length) * 2 * Math.PI - Math.PI / 2;
    sectorCenters.set(s, {
      x: center.x + ring * Math.cos(a),
      y: center.y + ring * Math.sin(a),
    });
  });

  // Deterministic initial positions (keeps clusters close and centered)
  for (const d of stocks) {
    const h = hashCode(d.ticker);
    const base = sectorCenters.get(d.sector) || center;
    const jx = ((h % 97) - 48) * 1.6;
    const jy = ((((h / 97) | 0) % 97) - 48) * 1.6;
    d.x = base.x + jx;
    d.y = base.y + jy;
  }

  const sim = d3
    .forceSimulation(stocks)
    .force('x', d3.forceX((d) => (sectorCenters.get(d.sector) || center).x).strength(0.24))
    .force('y', d3.forceY((d) => (sectorCenters.get(d.sector) || center).y).strength(0.24))
    .force('collide', d3.forceCollide((d) => d.r + 2.2))
    .force('charge', d3.forceManyBody().strength(-8))
    .force('center', d3.forceCenter(center.x, center.y))
    .stop();

  for (let i = 0; i < 260; i += 1) sim.tick();

  const tooltip = d3.select('#tooltip');

  function moveTooltip(event) {
    const pad = 12;
    tooltip
      .style('transform', `translate(${event.clientX + pad}px, ${event.clientY + pad}px)`);
  }

  function hideTooltip() {
    tooltip.classed('visible', false).attr('aria-hidden', 'true');
  }

  function showTooltip(event, d) {
    if (d.isETF) {
      hideTooltip();
      return;
    }

    const extra =
      d.priceStartDate && d.priceEndDate && d.priceChangePct != null
        ? `<div class="tt-metric">Price change (${escapeHtml(d.priceStartDate)}→${escapeHtml(d.priceEndDate)}): <span class="num">${(d.priceChangePct * 100).toFixed(1)}%</span></div>`
        : '';

    tooltip
      .html(
        `<div class="tt-ticker">${escapeHtml(d.ticker)}</div>` +
          `<div class="tt-name">${escapeHtml(d.fullName)}</div>` +
          `<div class="tt-sector">Sector: ${escapeHtml(d.sector)}</div>` +
          extra,
      )
      .classed('visible', true)
      .attr('aria-hidden', 'false');

    moveTooltip(event);
  }

  // Shared selection state (true two-way linking)
  let selectedTicker = null;

  const nodes = plot
    .selectAll('g.node')
    .data(stocks, (d) => d.ticker)
    .join('g')
    .attr('class', 'node')
    .attr('transform', (d) => `translate(${d.x},${d.y})`)
    .on('mouseover', (event, d) => showTooltip(event, d))
    .on('mousemove', (event, d) => {
      if (!d.isETF) moveTooltip(event);
    })
    .on('mouseout', () => hideTooltip())
    .on('click', (event, d) => {
      event.stopPropagation();
      setSelected(d.ticker);
    });

  nodes
    .append('circle')
    .attr('r', (d) => d.r)
    .attr('fill', (d) => color(d.sector));

  nodes
    .append('text')
    .attr('text-anchor', 'middle')
    .attr('dy', '0.35em')
    .style('font-size', (d) => `${Math.max(9, Math.min(16, d.r * 0.55))}px`)
    .style('fill', (d) => (d3.hsl(color(d.sector)).l < 0.55 ? '#ffffff' : '#0b1020'))
    .text((d) => d.ticker);

  svg.on('click', () => setSelected(null));

  // ----- Table -----
  const tbody = d3.select('#data-table tbody');

  const rows = tbody
    .selectAll('tr')
    .data(stocks, (d) => d.ticker)
    .join('tr')
    .attr('data-ticker', (d) => d.ticker)
    .on('click', (event, d) => {
      event.stopPropagation();
      setSelected(d.ticker);
    });

  rows.append('td').text((d) => d.ticker);
  rows.append('td').text((d) => d.fullName);
  rows.append('td').text((d) => d.sector);
  rows.append('td').attr('class', 'num').text((d) => formatMarketCap(d.marketCap));

  function setSelected(ticker) {
    selectedTicker = ticker;

    nodes.classed('selected', (d) => d.ticker === selectedTicker);
    rows.classed('selected', (d) => d.ticker === selectedTicker);

    if (selectedTicker) {
      const selector = `#data-table tbody tr[data-ticker="${CSS.escape(selectedTicker)}"]`;
      const rowEl = document.querySelector(selector);
      if (rowEl) rowEl.scrollIntoView({ block: 'nearest' });
    }
  }

  // Clear tooltip if the user selects something else.
  document.addEventListener('scroll', () => hideTooltip(), { passive: true });
})();
