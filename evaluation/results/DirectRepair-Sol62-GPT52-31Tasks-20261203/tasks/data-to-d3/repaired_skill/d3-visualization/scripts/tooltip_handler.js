/** Fixed-position tooltip attached to actual mark hit targets (D3 v6 events). */
class TooltipHandler {
    constructor(selector = '#tooltip', shouldShow = d => !d.isETF) {
        this.tooltip = d3.select(selector);
        this.shouldShow = shouldShow;
    }

    show(event, data) {
        if (!this.shouldShow(data)) {
            this.hide();
            return;
        }
        this.tooltip.select('.tooltip-ticker').text(data.ticker);
        this.tooltip.select('.tooltip-name').text(data.fullName);
        this.tooltip.select('.tooltip-sector').text(`Sector: ${data.sector}`);
        this.tooltip.classed('visible', true).attr('aria-hidden', 'false');
        this.move(event);
    }

    hide() {
        this.tooltip.classed('visible', false).attr('aria-hidden', 'true');
    }

    move(event) {
        if (!this.tooltip.classed('visible')) return;
        const tooltip = this.tooltip.node();
        const gap = 12;
        const fit = (point, size, limit) => {
            const side = point + gap + size <= limit ? point + gap : point - gap - size;
            return Math.max(4, side);
        };
        this.tooltip.style('left', `${fit(event.clientX, tooltip.offsetWidth, document.documentElement.clientWidth)}px`)
            .style('top', `${fit(event.clientY, tooltip.offsetHeight, document.documentElement.clientHeight)}px`);
    }

    attach(circles) {
        circles.on('mouseover.tooltip', (event, d) => this.show(event, d))
            .on('mousemove.tooltip', event => this.move(event))
            .on('mouseout.tooltip', () => this.hide());
    }
}
