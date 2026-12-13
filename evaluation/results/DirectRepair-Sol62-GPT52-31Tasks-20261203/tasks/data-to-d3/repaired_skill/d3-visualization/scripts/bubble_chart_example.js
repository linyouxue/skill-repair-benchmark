/**
 * D3 v6 example. Expects unique {ticker, fullName, sector, marketCap, isETF}
 * records sorted by ticker, an empty SVG, and a separate legend container.
 * Returns the circle selection for tooltips and linked selection.
 */
function renderSectorBubbles(svgSelector, legendSelector, stocks, color) {
    const width = 620;
    const height = 480;
    const sectors = [...new Set(stocks.map(d => d.sector))].sort(d3.ascending);
    const maximum = d3.max(stocks, d => d.isETF ? null : d.marketCap) || 1;
    const radius = d3.scaleSqrt().domain([0, maximum]).range([15, 49]);
    const ring = Math.min(width, height) * 0.25;
    const centers = new Map(sectors.map((sector, i) => {
        const angle = (2 * Math.PI * i) / sectors.length - Math.PI / 2;
        return [sector, [width / 2 + ring * Math.cos(angle), height / 2 + ring * Math.sin(angle)]];
    }));

    const nodes = stocks.map((stock, i) => {
        const [cx, cy] = centers.get(stock.sector);
        // Start in a deterministic spiral around each sector's attractor.
        const angle = i * 2.39996323;
        const offset = 4 * Math.sqrt(i + 1);
        return {...stock, r: stock.isETF ? 18 : radius(stock.marketCap ?? 0),
            x: cx + offset * Math.cos(angle), y: cy + offset * Math.sin(angle)};
    });

    d3.forceSimulation(nodes).stop()
        .force('x', d3.forceX(d => centers.get(d.sector)[0]).strength(0.18))
        .force('y', d3.forceY(d => centers.get(d.sector)[1]).strength(0.18))
        .force('collide', d3.forceCollide(d => d.r + 3).iterations(4))
        .tick(340);

    // Fit the complete packing, including radii. Uniform scaling preserves gaps.
    const left = d3.min(nodes, d => d.x - d.r);
    const right = d3.max(nodes, d => d.x + d.r);
    const top = d3.min(nodes, d => d.y - d.r);
    const bottom = d3.max(nodes, d => d.y + d.r);
    const scale = Math.min(1, (width - 32) / (right - left), (height - 32) / (bottom - top));
    const x = d => width / 2 + (d.x - (left + right) / 2) * scale;
    const y = d => height / 2 + (d.y - (top + bottom) / 2) * scale;

    const svg = d3.select(svgSelector).attr('viewBox', `0 0 ${width} ${height}`);
    const circles = svg.selectAll('circle.bubble')
        .data(nodes, d => d.ticker)
        .join('circle')
        .attr('class', 'bubble')
        .attr('data-ticker', d => d.ticker)
        .attr('data-sector', d => d.sector)
        .attr('cx', d => x(d).toFixed(2))
        .attr('cy', d => y(d).toFixed(2))
        .attr('r', d => (d.r * scale).toFixed(3))
        .attr('fill', d => color(d.sector))
        .attr('tabindex', 0)
        .attr('role', 'button')
        .attr('aria-label', d => `${d.ticker}: ${d.fullName}, ${d.sector}`);

    svg.selectAll('text.ticker-label')
        .data(nodes, d => d.ticker)
        .join('text')
        .attr('class', 'ticker-label')
        .attr('pointer-events', 'none')
        .attr('aria-hidden', 'true')
        .attr('x', x)
        .attr('y', y)
        .attr('text-anchor', 'middle')
        .attr('dy', '0.35em')
        .attr('font-size', d => Math.min(14, d.r * 0.72, (3 * d.r) / d.ticker.length) * scale)
        .text(d => d.ticker);

    const legendItems = d3.select(legendSelector).selectAll('.legend-item')
        .data(sectors, d => d)
        .join(enter => {
            const item = enter.append('li').attr('class', 'legend-item');
            item.append('span').attr('class', 'swatch').attr('aria-hidden', 'true');
            item.append('span').attr('class', 'sector-name');
            return item;
        });
    legendItems.select('.swatch').style('background-color', color);
    legendItems.select('.sector-name').text(d => d);
    return circles;
}
