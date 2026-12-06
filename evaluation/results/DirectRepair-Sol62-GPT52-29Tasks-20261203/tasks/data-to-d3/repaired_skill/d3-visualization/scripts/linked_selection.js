/** Connect the actual circle and row elements after both views render. */
function createLinkedSelection(scrollport = null) {
    let selectedTicker = null;
    let listeners;

    function indexByTicker(elements) {
        const byTicker = new Map();
        for (const element of elements) {
            const ticker = element.dataset.ticker;
            if (!ticker || byTicker.has(ticker)) {
                throw new Error(`Expected one element per ticker; found missing or duplicate key: ${ticker}`);
            }
            byTicker.set(ticker, element);
        }
        return byTicker;
    }

    function reveal(row) {
        if (!scrollport) return;
        // Scroll this panel only, and keep the row below the sticky header.
        const bounds = scrollport.getBoundingClientRect();
        const top = bounds.top + scrollport.clientTop;
        const headerHeight = row.closest('table').tHead?.offsetHeight ?? 0;
        const rect = row.getBoundingClientRect();
        if (rect.top < top + headerHeight) scrollport.scrollTop += rect.top - top - headerHeight;
        else if (rect.bottom > top + scrollport.clientHeight) {
            scrollport.scrollTop += rect.bottom - top - scrollport.clientHeight;
        }
    }

    return {
        bind(circleElements, rowElements) {
            const circles = indexByTicker(circleElements);
            const rows = indexByTicker(rowElements);
            if (circles.size !== rows.size || [...circles.keys()].some(key => !rows.has(key))) {
                throw new Error('Bubble and table ticker keys must match');
            }

            listeners?.abort();
            listeners = new AbortController();
            const options = {signal: listeners.signal};
            if (!circles.has(selectedTicker)) selectedTicker = null;

            function paint() {
                for (const [ticker, circle] of circles) {
                    const active = ticker === selectedTicker;
                    circle.classList.toggle('selected', active);
                    circle.setAttribute('aria-pressed', String(active));
                    const row = rows.get(ticker);
                    row.classList.toggle('selected', active);
                    if (active) row.setAttribute('aria-current', 'true');
                    else row.removeAttribute('aria-current');
                }
            }

            function listen(element, ticker, fromBubble) {
                function select() {
                    selectedTicker = ticker;
                    paint();
                    if (fromBubble) reveal(rows.get(ticker));
                }
                element.addEventListener('click', select, options);
                element.addEventListener('keydown', event => {
                    if (event.target !== element || (event.key !== 'Enter' && event.key !== ' ')) return;
                    event.preventDefault();
                    select();
                }, options);
            }

            for (const [ticker, circle] of circles) {
                listen(circle, ticker, true);
                listen(rows.get(ticker), ticker, false);
            }
            paint();
        }
    };
}
