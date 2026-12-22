/* Stock Market Cap & Sector Explorer — D3.js v6
 * Data: data/stock-descriptions.csv (embedded copy used as fallback when opened via file://)
 */
(function () {
  "use strict";

  // Fallback dataset (same content as data/stock-descriptions.csv) so the page also works when
  // opened directly from disk, where browsers block fetching local CSV files.
  var EMBEDDED_DATA = [{"ticker":"AMZN","sector":"Information Technology","name":"Amazon.com, Inc.","marketCap":1641026945024.0},{"ticker":"MSFT","sector":"Information Technology","name":"Microsoft Corporation","marketCap":2252284624896.0},{"ticker":"AAPL","sector":"Information Technology","name":"Apple Inc.","marketCap":2676055080960.0},{"ticker":"INTC","sector":"Information Technology","name":"Intel Corporation","marketCap":193216397312.0},{"ticker":"NFLX","sector":"Information Technology","name":"Netflix, Inc.","marketCap":168972320768.0},{"ticker":"CSCO","sector":"Information Technology","name":"Cisco Systems, Inc.","marketCap":232508899328.0},{"ticker":"AMD","sector":"Information Technology","name":"Advanced Micro Devices, Inc.","marketCap":184640258048.0},{"ticker":"FB","sector":"Information Technology","name":"Meta Platforms, Inc.","marketCap":589272776704.0},{"ticker":"NVDA","sector":"Information Technology","name":"NVIDIA Corporation","marketCap":659208732672.0},{"ticker":"TSM","sector":"Information Technology","name":"Taiwan Semiconductor Manufacturing Company Limited","marketCap":553428582400.0},{"ticker":"BA","sector":"Industry","name":"The Boeing Company","marketCap":113843945472.0},{"ticker":"TSLA","sector":"Industry","name":"Tesla, Inc.","marketCap":935729627136.0},{"ticker":"CSL","sector":"Industry","name":"Carlisle Companies Incorporated","marketCap":12796552192.0},{"ticker":"FDX","sector":"Industry","name":"FedEx Corporation","marketCap":58004361216.0},{"ticker":"GE","sector":"Industry","name":"General Electric Company","marketCap":105084002304.0},{"ticker":"HON","sector":"Industry","name":"Honeywell International Inc.","marketCap":133542674432.0},{"ticker":"MMM","sector":"Industry","name":"3M Company","marketCap":84705558528.0},{"ticker":"NLSN","sector":"Industry","name":"Nielsen Holdings plc","marketCap":8785813504.0},{"ticker":"RHI","sector":"Industry","name":"Robert Half International Inc.","marketCap":13321060352.0},{"ticker":"UPS","sector":"Industry","name":"United Parcel Service, Inc.","marketCap":175445098496.0},{"ticker":"MPC","sector":"Energy","name":"Marathon Petroleum Corporation","marketCap":45047865344.0},{"ticker":"CLR","sector":"Energy","name":"Continental Resources, Inc.","marketCap":22289037312.0},{"ticker":"HFC","sector":"Energy","name":"HF Sinclair Corporation","marketCap":5931642880.0},{"ticker":"MRO","sector":"Energy","name":"Marathon Oil Corporation","marketCap":16939173888.0},{"ticker":"PXD","sector":"Energy","name":"Pioneer Natural Resources Company","marketCap":58258157568.0},{"ticker":"TRGP","sector":"Energy","name":"Targa Resources Corp.","marketCap":16051697664.0},{"ticker":"DVN","sector":"Energy","name":"Devon Energy Corporation","marketCap":39456538624.0},{"ticker":"NEE","sector":"Energy","name":"NextEra Energy, Inc.","marketCap":161670889472.0},{"ticker":"EOG","sector":"Energy","name":"EOG Resources, Inc.","marketCap":67788046336.0},{"ticker":"XOM","sector":"Energy","name":"Exxon Mobil Corporation","marketCap":358105841664.0},{"ticker":"JPM","sector":"Financial","name":"JPMorgan Chase & Co.","marketCap":413688692736.0},{"ticker":"V","sector":"Financial","name":"Visa Inc.","marketCap":425984884736.0},{"ticker":"MA","sector":"Financial","name":"Mastercard Incorporated","marketCap":339492438016.0},{"ticker":"C","sector":"Financial","name":"Citigroup Inc.","marketCap":113604034560.0},{"ticker":"BAC","sector":"Financial","name":"Bank of America Corporation","marketCap":345982500864.0},{"ticker":"WFC","sector":"Financial","name":"Wells Fargo & Company","marketCap":196144660480.0},{"ticker":"SCHW","sector":"Financial","name":"The Charles Schwab Corporation","marketCap":163315810304.0},{"ticker":"MET","sector":"Financial","name":"MetLife, Inc.","marketCap":56476585984.0},{"ticker":"BLK","sector":"Financial","name":"BlackRock, Inc.","marketCap":112296706048.0},{"ticker":"RY","sector":"Financial","name":"Royal Bank of Canada","marketCap":159908069376.0},{"ticker":"SPY","sector":"ETF","name":"SPDR S&P 500 ETF Trust","marketCap":null},{"ticker":"VOO","sector":"ETF","name":"Vanguard S&P 500 ETF","marketCap":null},{"ticker":"QQQ","sector":"ETF","name":"Invesco QQQ Trust","marketCap":null},{"ticker":"GLD","sector":"ETF","name":"SPDR Gold Shares","marketCap":null},{"ticker":"XLF","sector":"ETF","name":"Financial Select Sector SPDR Fund","marketCap":null},{"ticker":"VWO","sector":"ETF","name":"Vanguard FTSE Emerging Markets Index Fund ETF Shares","marketCap":null},{"ticker":"XLU","sector":"ETF","name":"Utilities Select Sector SPDR Fund","marketCap":null},{"ticker":"XLV","sector":"ETF","name":"The Select Sector SPDR Trust - The Health Care Select Sector SPDR Fund","marketCap":null},{"ticker":"VEA","sector":"ETF","name":"Vanguard FTSE Developed Markets Index Fund ETF Shares","marketCap":null},{"ticker":"VTV","sector":"ETF","name":"Vanguard Value Index Fund ETF Shares","marketCap":null}];

  var SECTOR_COLORS = d3.schemeTableau10;

  var state = {
    selectedTicker: null,
    sortKey: null,
    sortDir: 1
  };

  // ---------- Formatting helpers ----------
  function formatMarketCap(v) {
    if (v === null || v === undefined || isNaN(v)) return "\u2014";
    if (v >= 1e12) return (v / 1e12).toFixed(2) + "T";
    if (v >= 1e9) return (v / 1e9).toFixed(2) + "B";
    if (v >= 1e6) return (v / 1e6).toFixed(2) + "M";
    return String(v);
  }

  function isEtf(d) {
    return d.sector === "ETF" || d.marketCap === null || d.marketCap === undefined;
  }

  // ---------- Load data ----------
  function loadData() {
    var source = window.location.protocol === "file:"
      ? Promise.reject(new Error("file protocol"))
      : d3.csv("data/stock-descriptions.csv", function (r) {
          return {
            ticker: r.ticker,
            sector: r.sector,
            name: r["full name"],
            marketCap: r.marketCap ? +r.marketCap : null,
            country: r.country || null,
            website: r.website || null
          };
        });
    return source.catch(function () {
      return EMBEDDED_DATA.slice();
    }).then(function (rows) {
      return rows.filter(function (d) {
        return d.ticker && d.ticker.trim().length > 0;
      }).map(function (d, i) {
        d._index = i;
        return d;
      });
    });
  }

  // ---------- Bubble chart ----------
  function buildBubbleChart(data) {
    var width = 760;
    var height = 660;
    var margin = 14;

    var sectors = Array.from(new Set(data.map(function (d) { return d.sector; }))).sort();

    // Fixed sector color mapping (deterministic order).
    var color = d3.scaleOrdinal().domain(sectors).range(SECTOR_COLORS);

    // Uniform size for ETFs; sqrt scale by market cap for the rest.
    var caps = data.filter(function (d) { return !isEtf(d); }).map(function (d) { return d.marketCap; });
    var radiusScale = d3.scaleSqrt()
      .domain([d3.min(caps), d3.max(caps)])
      .range([9, 32]);
    var ETF_RADIUS = 13.5;

    data.forEach(function (d) {
      d.r = isEtf(d) ? ETF_RADIUS : radiusScale(d.marketCap);
    });

    // Cluster centers: sectors ordered by total bubble area (largest cluster first),
    // laid out in two rows (three on top, two on the bottom) so clusters sit near the center.
    var sectorArea = d3.rollup(data, function (v) {
      return d3.sum(v, function (d) { return Math.PI * d.r * d.r; });
    }, function (d) { return d.sector; });
    var orderedSectors = Array.from(sectorArea.keys()).sort(function (a, b) {
      return sectorArea.get(b) - sectorArea.get(a) || d3.ascending(a, b);
    });

    var slotPositions = [
      [0.20, 0.27], [0.50, 0.25], [0.80, 0.27],
      [0.33, 0.74], [0.67, 0.74]
    ];
    var centers = new Map();
    orderedSectors.forEach(function (s, i) {
      var p = slotPositions[i % slotPositions.length];
      centers.set(s, { x: p[0] * width, y: p[1] * height });
    });

    // Deterministic initial placement on a small circle around each cluster center.
    var bySector = d3.group(data, function (d) { return d.sector; });
    bySector.forEach(function (members, sector) {
      var c = centers.get(sector);
      var sorted = members.slice().sort(function (a, b) { return d3.descending(a.r, b.r) || d3.ascending(a.ticker, b.ticker); });
      sorted.forEach(function (d, i) {
        var a = (2 * Math.PI * i) / sorted.length;
        var ring = 12 + 4 * Math.sqrt(i);
        d.x = c.x + Math.cos(a) * ring;
        d.y = c.y + Math.sin(a) * ring;
      });
    });

    var simulation = d3.forceSimulation(data)
      .randomSource(d3.randomLcg(0.42))
      .force("x", d3.forceX(function (d) { return centers.get(d.sector).x; }).strength(0.10))
      .force("y", d3.forceY(function (d) { return centers.get(d.sector).y; }).strength(0.10))
      .force("collide", d3.forceCollide(function (d) { return d.r + 1.5; }).strength(1).iterations(3))
      .stop();

    // Run a fixed number of ticks (no animation) for a stable layout.
    for (var t = 0; t < 400; t++) {
      simulation.tick();
      data.forEach(function (d) {
        d.x = Math.max(margin + d.r, Math.min(width - margin - d.r, d.x));
        d.y = Math.max(margin + d.r, Math.min(height - margin - d.r, d.y));
      });
    }

    // Legend
    var legend = d3.select("#legend");
    legend.selectAll("span.legend-item")
      .data(sectors)
      .join("span")
      .attr("class", "legend-item")
      .html(function (s) {
        return '<span class="legend-swatch" style="background:' + color(s) + '"></span>' +
          '<span>' + s + '</span>';
      });

    // SVG
    var svg = d3.select("#bubble-chart")
      .append("svg")
      .attr("viewBox", "0 0 " + width + " " + height)
      .attr("role", "img")
      .attr("aria-label", "Bubble chart of stocks sized by market cap and clustered by sector");

    var bubbles = svg.append("g")
      .selectAll("circle")
      .data(data.slice().sort(function (a, b) {
        return d3.ascending(a.sector, b.sector) || d3.ascending(a.ticker, b.ticker);
      }), function (d) { return d.ticker; })
      .join("circle")
      .attr("class", "bubble")
      .attr("cx", function (d) { return d.x; })
      .attr("cy", function (d) { return d.y; })
      .attr("r", function (d) { return d.r; })
      .attr("fill", function (d) { return color(d.sector); })
      .attr("fill-opacity", 0.88)
      .attr("stroke-opacity", 1);

    // Ticker labels inside bubbles (pointer-events: none in CSS).
    svg.append("g")
      .selectAll("text")
      .data(data.slice().sort(function (a, b) {
        return d3.ascending(a.sector, b.sector) || d3.ascending(a.ticker, b.ticker);
      }), function (d) { return d.ticker; })
      .join("text")
      .attr("class", "bubble-label")
      .attr("x", function (d) { return d.x; })
      .attr("y", function (d) { return d.y; })
      .attr("font-size", function (d) { return Math.max(5.5, Math.min(11, d.r * 0.48)); })
      .text(function (d) { return d.ticker; });

    var tooltip = d3.select("#tooltip");

    function showTooltip(event, d) {
      if (isEtf(d)) return; // ETF entries have no marketCap/country/website -> no tooltip
      tooltip
        .classed("visible", true)
        .html(
          "<strong>" + d.ticker + "</strong>" +
          escapeHtml(d.name) + "<br/>" +
          "Sector: " + escapeHtml(d.sector) + "<br/>" +
          "Market cap: " + formatMarketCap(d.marketCap)
        );
      moveTooltip(event);
    }

    function moveTooltip(event) {
      var pad = 14;
      var node = tooltip.node();
      var tw = node.offsetWidth || 0;
      var th = node.offsetHeight || 0;
      var x = event.clientX + pad;
      var y = event.clientY + pad;
      if (x + tw > window.innerWidth - 8) x = event.clientX - tw - pad;
      if (y + th > window.innerHeight - 8) y = event.clientY - th - pad;
      tooltip.style("left", Math.max(4, x) + "px").style("top", Math.max(4, y) + "px");
    }

    function hideTooltip() {
      tooltip.classed("visible", false);
    }

    bubbles
      .on("mouseover", function (event, d) { showTooltip(event, d); })
      .on("mousemove", function (event, d) { if (!isEtf(d)) moveTooltip(event); })
      .on("mouseout", hideTooltip)
      .on("click", function (event, d) {
        event.stopPropagation();
        toggleSelection(d.ticker);
      });

    svg.on("click", function () {
      if (state.selectedTicker) setSelection(null);
    });
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c];
    });
  }

  // ---------- Table ----------
  function renderTable(rows) {
    var tbody = d3.select("#stock-table tbody");
    var trs = tbody.selectAll("tr")
      .data(rows, function (d) { return d.ticker; })
      .join("tr")
      .attr("data-ticker", function (d) { return d.ticker; })
      .on("click", function (event, d) {
        event.stopPropagation();
        toggleSelection(d.ticker);
      });

    trs.html(function (d) {
      return "<td>" + escapeHtml(d.ticker) + "</td>" +
        '<td title="' + escapeHtml(d.name) + '">' + escapeHtml(d.name) + "</td>" +
        "<td>" + escapeHtml(d.sector) + "</td>" +
        '<td class="num">' + formatMarketCap(d.marketCap) + "</td>";
    });

    d3.selectAll("#stock-table thead th").on("click", function () {
      var key = this.getAttribute("data-col");
      if (state.sortKey === key) state.sortDir *= -1;
      else { state.sortKey = key; state.sortDir = 1; }
      applySortAndRender(rows);
    });

    applySelectionStyles();
  }

  function applySortAndRender(rows) {
    var k = state.sortKey;
    var dir = state.sortDir;
    var sorted = rows.slice();
    if (k) {
      sorted.sort(function (a, b) {
        var av = a[k], bv = b[k];
        if (k === "marketCap") {
          // Missing market caps (ETFs) always sort last.
          if (av == null && bv == null) return 0;
          if (av == null) return 1;
          if (bv == null) return -1;
          return dir * d3.ascending(av, bv);
        }
        return dir * d3.ascending(String(av), String(bv));
      });
    }
    renderTable(sorted);
  }

  // ---------- Cross-view selection ----------
  function toggleSelection(ticker) {
    if (state.selectedTicker === ticker) setSelection(null);
    else setSelection(ticker);
  }

  function setSelection(ticker) {
    state.selectedTicker = ticker;
    applySelectionStyles();
    if (ticker) {
      var row = document.querySelector('#stock-table tbody tr[data-ticker="' + cssEscape(ticker) + '"]');
      if (row) row.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }

  function cssEscape(s) {
    return String(s).replace(/([^a-zA-Z0-9_-])/g, "\\$1");
  }

  function applySelectionStyles() {
    var sel = state.selectedTicker;
    d3.selectAll("circle.bubble")
      .classed("selected", function (d) { return sel !== null && d.ticker === sel; })
      .classed("dimmed", function (d) { return sel !== null && d.ticker !== sel; });
    d3.selectAll("#stock-table tbody tr")
      .classed("selected", function (d) { return sel !== null && d.ticker === sel; })
      .classed("dimmed", function (d) { return sel !== null && d.ticker !== sel; });
  }

  // ---------- Init ----------
  loadData().then(function (rows) {
    buildBubbleChart(rows);
    applySortAndRender(rows);
  }).catch(function (err) {
    console.error("Failed to load stock data:", err);
    d3.select("#bubble-chart").append("p").text("Unable to load stock data.");
  });
})();
