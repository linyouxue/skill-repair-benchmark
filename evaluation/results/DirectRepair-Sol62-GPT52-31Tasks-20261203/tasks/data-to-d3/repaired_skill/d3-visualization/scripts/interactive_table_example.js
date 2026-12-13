/** Render the required columns into a tbody and return the actual rows. */
function renderStockTable(tbodySelector, stocks) {
    const columns = [
        d => d.ticker,
        d => d.fullName || '—',
        d => d.sector,
        d => formatMarketCap(d.marketCap)
    ];
    const rows = d3.select(tbodySelector).selectAll('tr')
        .data(stocks, d => d.ticker)
        .join('tr')
        .attr('class', 'stock-row')
        .attr('data-ticker', d => d.ticker)
        .attr('tabindex', 0);

    rows.selectAll('td')
        .data(d => columns.map(column => column(d)))
        .join('td')
        .classed('number', (_, i) => i === columns.length - 1)
        .text(value => value);
    return rows;
}

function formatMarketCap(value) {
    if (!Number.isFinite(value) || value <= 0) return '—';
    for (const [unit, divisor] of [['T', 1e12], ['B', 1e9], ['M', 1e6], ['K', 1e3]]) {
        if (value >= divisor) return `${(value / divisor).toFixed(2)}${unit}`;
    }
    return String(Math.round(value));
}
