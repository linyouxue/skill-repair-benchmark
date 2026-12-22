/* Stock bubble chart + linked table (D3 v6, deterministic layout) */
(function () {
  "use strict";

  // Compact extract of data/stock-descriptions.csv (ticker, full name, sector, market cap).
  // Embedded so the page also works when opened directly from the file system.
  var STOCK_DATA = [{"ticker":"AAPL","name":"Apple Inc.","sector":"Information Technology","marketCap":2676055080960.0},{"ticker":"AMD","name":"Advanced Micro Devices, Inc.","sector":"Information Technology","marketCap":184640258048.0},{"ticker":"AMZN","name":"Amazon.com, Inc.","sector":"Information Technology","marketCap":1641026945024.0},{"ticker":"BA","name":"The Boeing Company","sector":"Industry","marketCap":113843945472.0},{"ticker":"BAC","name":"Bank of America Corporation","sector":"Financial","marketCap":345982500864.0},{"ticker":"BLK","name":"BlackRock, Inc.","sector":"Financial","marketCap":112296706048.0},{"ticker":"C","name":"Citigroup Inc.","sector":"Financial","marketCap":113604034560.0},{"ticker":"CLR","name":"Continental Resources, Inc.","sector":"Energy","marketCap":22289037312.0},{"ticker":"CSCO","name":"Cisco Systems, Inc.","sector":"Information Technology","marketCap":232508899328.0},{"ticker":"CSL","name":"Carlisle Companies Incorporated","sector":"Industry","marketCap":12796552192.0},{"ticker":"DVN","name":"Devon Energy Corporation","sector":"Energy","marketCap":39456538624.0},{"ticker":"EOG","name":"EOG Resources, Inc.","sector":"Energy","marketCap":67788046336.0},{"ticker":"FB","name":"Meta Platforms, Inc.","sector":"Information Technology","marketCap":589272776704.0},{"ticker":"FDX","name":"FedEx Corporation","sector":"Industry","marketCap":58004361216.0},{"ticker":"GE","name":"General Electric Company","sector":"Industry","marketCap":105084002304.0},{"ticker":"GLD","name":"SPDR Gold Shares","sector":"ETF","marketCap":null},{"ticker":"HFC","name":"HF Sinclair Corporation","sector":"Energy","marketCap":5931642880.0},{"ticker":"HON","name":"Honeywell International Inc.","sector":"Industry","marketCap":133542674432.0},{"ticker":"INTC","name":"Intel Corporation","sector":"Information Technology","marketCap":193216397312.0},{"ticker":"JPM","name":"JPMorgan Chase & Co.","sector":"Financial","marketCap":413688692736.0},{"ticker":"MA","name":"Mastercard Incorporated","sector":"Financial","marketCap":339492438016.0},{"ticker":"MET","name":"MetLife, Inc.","sector":"Financial","marketCap":56476585984.0},{"ticker":"MMM","name":"3M Company","sector":"Industry","marketCap":84705558528.0},{"ticker":"MPC","name":"Marathon Petroleum Corporation","sector":"Energy","marketCap":45047865344.0},{"ticker":"MRO","name":"Marathon Oil Corporation","sector":"Energy","marketCap":16939173888.0},{"ticker":"MSFT","name":"Microsoft Corporation","sector":"Information Technology","marketCap":2252284624896.0},{"ticker":"NEE","name":"NextEra Energy, Inc.","sector":"Energy","marketCap":161670889472.0},{"ticker":"NFLX","name":"Netflix, Inc.","sector":"Information Technology","marketCap":168972320768.0},{"ticker":"NLSN","name":"Nielsen Holdings plc","sector":"Industry","marketCap":8785813504.0},{"ticker":"NVDA","name":"NVIDIA Corporation","sector":"Information Technology","marketCap":659208732672.0},{"ticker":"PXD","name":"Pioneer Natural Resources Company","sector":"Energy","marketCap":58258157568.0},{"ticker":"QQQ","name":"Invesco QQQ Trust","sector":"ETF","marketCap":null},{"ticker":"RHI","name":"Robert Half International Inc.","sector":"Industry","marketCap":13321060352.0},{"ticker":"RY","name":"Royal Bank of Canada","sector":"Financial","marketCap":159908069376.0},{"ticker":"SCHW","name":"The Charles Schwab Corporation","sector":"Financial","marketCap":163315810304.0},{"ticker":"SPY","name":"SPDR S&P 500 ETF Trust","sector":"ETF","marketCap":null},{"ticker":"TRGP","name":"Targa Resources Corp.","sector":"Energy","marketCap":16051697664.0},{"ticker":"TSLA","name":"Tesla, Inc.","sector":"Industry","marketCap":935729627136.0},{"ticker":"TSM","name":"Taiwan Semiconductor Manufacturing Company Limited","sector":"Information Technology","marketCap":553428582400.0},{"ticker":"UPS","name":"United Parcel Service, Inc.","sector":"Industry","marketCap":175445098496.0},{"ticker":"V","name":"Visa Inc.","sector":"Financial","marketCap":425984884736.0},{"ticker":"VEA","name":"Vanguard FTSE Developed Markets Index Fund ETF Shares","sector":"ETF","marketCap":null},{"ticker":"VOO","name":"Vanguard S&P 500 ETF","sector":"ETF","marketCap":null},{"ticker":"VTV","name":"Vanguard Value Index Fund ETF Shares","sector":"ETF","marketCap":null},{"ticker":"VWO","name":"Vanguard FTSE Emerging Markets Index Fund ETF Shares","sector":"ETF","marketCap":null},{"ticker":"WFC","name":"Wells Fargo & Company","sector":"Financial","marketCap":196144660480.0},{"ticker":"XLF","name":"Financial Select Sector SPDR Fund","sector":"ETF","marketCap":null},{"ticker":"XLU","name":"Utilities Select Sector SPDR Fund","sector":"ETF","marketCap":null},{"ticker":"XLV","name":"The Select Sector SPDR Trust - The Health Care Select Sector SPDR Fund","sector":"ETF","marketCap":null},{"ticker":"XOM","name":"Exxon Mobil Corporation","sector":"Energy","marketCap":358105841664.0}];

  var CHART_W = 720;
  var CHART_H = 650;
  var PLOT = { x0: 16, y0: 16, x1: 704, y1: 634 };
  var MIN_R = 14;
  var MAX_R = 47;
  var ETF_R = 15;

  var COLOR_RANGE = ["#e15759", "#9c755f", "#59a14f", "#f28e2b", "#4e79a7"];

  function formatMarketCap(v) {
    if (v === null || v === undefined || !isFinite(v)) return "N/A";
    var units = [
      [1e12, "T"],
      [1e9, "B"],
      [1e6, "M"],
      [1e3, "K"]
    ];
    for (var i = 0; i < units.length; i++) {
      if (v >= units[i][0]) return (v / units[i][0]).toFixed(2) + units[i][1];
    }
    return String(v);
  }

  // Sectors, with ETF moved to the middle slot (small uniform bubbles, center cluster).
  var sectors = Array.from(new Set(STOCK_DATA.map(function (d) { return d.sector; }))).sort();
  var etfIndex = sectors.indexOf("ETF");
  if (etfIndex !== -1) {
    sectors.splice(etfIndex, 1);
    sectors.splice(Math.floor(sectors.length / 2), 0, "ETF");
  }

  var color = d3.scaleOrdinal().domain(sectors).range(COLOR_RANGE);

  // Fixed cluster anchor points, evenly spread around the plot center.
  var ANCHORS = [
    { fx: 0.24, fy: 0.24 },
    { fx: 0.76, fy: 0.24 },
    { fx: 0.5, fy: 0.5 },
    { fx: 0.24, fy: 0.76 },
    { fx: 0.76, fy: 0.76 }
  ];
  var clusterCenters = {};
  sectors.forEach(function (s, i) {
    var a = ANCHORS[i % ANCHORS.length];
    clusterCenters[s] = {
      x: PLOT.x0 + a.fx * (PLOT.x1 - PLOT.x0),
      y: PLOT.y0 + a.fy * (PLOT.y1 - PLOT.y0)
    };
  });

  var maxCap = d3.max(STOCK_DATA, function (d) { return d.marketCap || 0; });
  var radius = d3.scaleSqrt().domain([0, maxCap]).range([MIN_R, MAX_R]);

  var stocks = STOCK_DATA.map(function (d) {
    var isEtf = d.marketCap === null || d.marketCap === undefined;
    return {
      ticker: d.ticker,
      name: d.name,
      sector: d.sector,
      marketCap: isEtf ? null : d.marketCap,
      isEtf: isEtf,
      r: isEtf ? ETF_R : radius(d.marketCap)
    };
  }).sort(function (a, b) {
    if (a.sector !== b.sector) return d3.ascending(a.sector, b.sector);
    if (a.r !== b.r) return d3.descending(a.r, b.r);
    return d3.ascending(a.ticker, b.ticker);
  });

  // Deterministic spiral start positions around each sector anchor.
  var sectorCounters = {};
  stocks.forEach(function (d) {
    var idx = sectorCounters[d.sector] || 0;
    sectorCounters[d.sector] = idx + 1;
    var c = clusterCenters[d.sector];
    var angle = idx * 2.399963;
    var dist = 22 * Math.sqrt(idx);
    d.x = c.x + Math.cos(angle) * dist;
    d.y = c.y + Math.sin(angle) * dist;
  });

  // Force simulation: sector clustering through forceX/forceY, no overlap via forceCollide.
  var simulation = d3.forceSimulation(stocks)
    .force("x", d3.forceX(function (d) { return clusterCenters[d.sector].x; }).strength(0.12))
    .force("y", d3.forceY(function (d) { return clusterCenters[d.sector].y; }).strength(0.12))
    .force("collide", d3.forceCollide(function (d) { return d.r + 1.5; }).strength(1).iterations(4))
    .stop();

  for (var t = 0; t < 400; t++) simulation.tick();

  stocks.forEach(function (d) {
    d.x = Math.max(PLOT.x0 + d.r, Math.min(PLOT.x1 - d.r, d.x));
    d.y = Math.max(PLOT.y0 + d.r, Math.min(PLOT.y1 - d.r, d.y));
  });

  // ---------- Legend ----------
  var legend = d3.select("#legend");
  var legendItems = legend.selectAll("div.legend-item")
    .data(sectors)
    .join("div")
    .attr("class", "legend-item");
  legendItems.append("span")
    .attr("class", "legend-swatch")
    .style("background-color", function (d) { return color(d); });
  legendItems.append("span")
    .attr("class", "legend-label")
    .text(function (d) { return d; });

  // ---------- Bubble chart ----------
  var svg = d3.select("#bubble-chart")
    .append("svg")
    .attr("width", CHART_W)
    .attr("height", CHART_H)
    .attr("viewBox", "0 0 " + CHART_W + " " + CHART_H)
    .attr("role", "img")
    .attr("aria-label", "Bubble chart of stocks grouped by sector");

  var g = svg.append("g");

  var bubbles = g.selectAll("circle.bubble")
    .data(stocks, function (d) { return d.ticker; })
    .join("circle")
    .attr("class", "bubble")
    .attr("cx", function (d) { return d.x; })
    .attr("cy", function (d) { return d.y; })
    .attr("r", function (d) { return d.r; })
    .attr("fill", function (d) { return color(d.sector); })
    .attr("fill-opacity", 0.88);

  var labels = g.selectAll("text.bubble-label")
    .data(stocks, function (d) { return d.ticker; })
    .join("text")
    .attr("class", "bubble-label")
    .attr("x", function (d) { return d.x; })
    .attr("y", function (d) { return d.y; })
    .attr("font-size", function (d) { return Math.max(8, Math.min(14, d.r * 0.48)); })
    .text(function (d) { return d.ticker; });

  // ---------- Tooltip ----------
  var tooltip = d3.select("#tooltip");

  bubbles
    .on("mouseenter", function (event, d) {
      if (d.isEtf) return;
      tooltip
        .classed("visible", true)
        .html(
          '<div class="tt-title">' + d.ticker + "</div>" +
          '<div class="tt-row">' + d.name + "</div>" +
          '<div class="tt-row">' + d.sector + "</div>"
        );
      moveTooltip(event);
    })
    .on("mousemove", function (event, d) {
      if (d.isEtf) return;
      moveTooltip(event);
    })
    .on("mouseleave", function () {
      tooltip.classed("visible", false);
    })
    .on("click", function (event, d) {
      toggleSelection(d.ticker, "chart");
    });

  function moveTooltip(event) {
    var pad = 14;
    var node = tooltip.node();
    var w = node.offsetWidth || 0;
    var h = node.offsetHeight || 0;
    var x = event.clientX + pad;
    var y = event.clientY + pad;
    if (x + w > window.innerWidth - 8) x = event.clientX - pad - w;
    if (y + h > window.innerHeight - 8) y = event.clientY - pad - h;
    tooltip.style("left", Math.max(4, x) + "px").style("top", Math.max(4, y) + "px");
  }

  // ---------- Table ----------
  var tableStocks = stocks.slice().sort(function (a, b) {
    if (a.isEtf !== b.isEtf) return a.isEtf ? 1 : -1;
    if (!a.isEtf && a.marketCap !== b.marketCap) return b.marketCap - a.marketCap;
    return d3.ascending(a.ticker, b.ticker);
  });

  var tbody = d3.select("#data-table tbody");
  var rows = tbody.selectAll("tr")
    .data(tableStocks, function (d) { return d.ticker; })
    .join("tr")
    .attr("data-ticker", function (d) { return d.ticker; })
    .on("click", function (event, d) {
      toggleSelection(d.ticker, "table");
    });

  rows.append("td").attr("class", "ticker").html(function (d) {
    return '<span class="ticker-dot" style="background-color:' + color(d.sector) + '"></span>' + d.ticker;
  });
  rows.append("td").attr("class", "company-name").text(function (d) { return d.name; });
  rows.append("td").attr("class", "sector-name").text(function (d) { return d.sector; });
  rows.append("td")
    .attr("class", function (d) { return d.isEtf ? "num na" : "num"; })
    .text(function (d) { return formatMarketCap(d.marketCap); });

  // ---------- Cross-view selection ----------
  var selectedTicker = null;

  function toggleSelection(ticker, source) {
    selectedTicker = selectedTicker === ticker ? null : ticker;
    applySelection(source);
  }

  function applySelection(source) {
    bubbles.classed("selected", function (d) { return d.ticker === selectedTicker; });
    rows.classed("selected", function (d) { return d.ticker === selectedTicker; });

    if (selectedTicker && source === "chart") {
      var row = rows.filter(function (d) { return d.ticker === selectedTicker; }).node();
      if (row && row.scrollIntoView) row.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }
})();
