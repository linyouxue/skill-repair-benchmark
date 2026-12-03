#!/usr/bin/env python3
"""Smoke-test the linked stock view contract with real Chromium clicks and hovers."""
import argparse
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

CIRCLES = 'circle.bubble[data-ticker]'
ROWS = 'tr.stock-row[data-ticker]'
SELECTED = '.selected'


def keyed(page, selector):
    keys = page.locator(selector).evaluate_all('(els) => els.map(el => el.dataset.ticker)')
    assert all(keys) and len(keys) == len(set(keys)), f'Empty or duplicate ticker: {keys}'
    escaped = page.evaluate('(keys) => keys.map(key => CSS.escape(key))', keys)
    return {key: page.locator(f'{selector}[data-ticker={value}]') for key, value in zip(keys, escaped)}


def paint(element, property_name):
    return element.evaluate('(el, property) => getComputedStyle(el).getPropertyValue(property)', property_name)


def assert_selected(page, ticker):
    for selector in (CIRCLES, ROWS):
        selected = page.locator(selector + SELECTED)
        expect(selected).to_have_count(1)
        expect(selected).to_have_attribute('data-ticker', ticker)


def check(page, count, check_tooltips):
    circle_elements = page.locator(CIRCLES)
    row_elements = page.locator(ROWS)
    expect(circle_elements.first).to_be_visible()
    expect(row_elements.first).to_be_attached()
    if count is not None:
        expect(circle_elements).to_have_count(count)
        expect(row_elements).to_have_count(count)
    bubbles, rows = keyed(page, CIRCLES), keyed(page, ROWS)
    assert len(bubbles) >= 2 and bubbles.keys() == rows.keys(), 'Expected matching ticker sets'
    expect(page.locator(CIRCLES + SELECTED)).to_have_count(0)
    expect(page.locator(ROWS + SELECTED)).to_have_count(0)

    # Use distinct tickers, with a late row to exercise reveal in a scrollable table.
    initial, last = list(rows)[0], list(rows)[-1]
    styles = {key: (paint(bubbles[key], 'stroke-width'), paint(rows[key], 'background-color'))
              for key in (initial, last)}

    def check_paint(ticker, other):
        page.mouse.move(0, 0)  # Do not mistake hover styles for persistent highlighting.
        assert_selected(page, ticker)
        assert paint(bubbles[ticker], 'stroke-width') != styles[ticker][0], 'Circle stroke did not highlight'
        assert paint(rows[ticker], 'background-color') != styles[ticker][1], 'Row background did not highlight'
        assert paint(bubbles[other], 'stroke-width') == styles[other][0], 'Old circle is still highlighted'
        assert paint(rows[other], 'background-color') == styles[other][1], 'Old row is still highlighted'

    window_scroll = page.evaluate('window.scrollY')
    bubbles[last].click()
    check_paint(last, initial)
    assert page.evaluate('window.scrollY') == window_scroll, 'Selecting a bubble scrolled the page'
    assert rows[last].evaluate('''row => {
        const scroll = row.closest('.table-scroll');
        if (!scroll) return true;
        const rect = row.getBoundingClientRect();
        const top = scroll.getBoundingClientRect().top + scroll.clientTop;
        const visibleTop = top + (row.closest('table').tHead?.offsetHeight ?? 0);
        return rect.top >= visibleTop - 2 && rect.bottom <= top + scroll.clientHeight + 2;
    }'''), 'Selected row is not fully visible in the table scrollport'

    rows[initial].locator('td').first.click()
    check_paint(initial, last)
    page.set_viewport_size({'width': 1000, 'height': 800})
    assert_selected(page, initial)

    if check_tooltips:
        sectors = circle_elements.evaluate_all('(els) => els.map(el => el.dataset.sector)')
        assert all(sectors), 'Missing data-sector attributes on circles'
        equity = next((key for key, bubble in bubbles.items() if bubble.get_attribute('data-sector') != 'ETF'), None)
        etf = next((key for key, bubble in bubbles.items() if bubble.get_attribute('data-sector') == 'ETF'), None)
        assert equity and etf, 'Tooltip checks require both an ETF and a non-ETF'
        bubbles[equity].hover()
        tooltip = page.locator('#tooltip')
        expect(tooltip).to_be_visible()
        expect(tooltip).to_have_css('opacity', '1')
        expect(tooltip).to_contain_text(equity)
        expect(tooltip).to_contain_text(rows[equity].locator('td').nth(1).inner_text())
        expect(tooltip).to_contain_text(bubbles[equity].get_attribute('data-sector'))
        bubbles[etf].hover()
        expect(tooltip).to_have_css('opacity', '0')
        bubbles[etf].click()
        assert_selected(page, etf)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', help='Local HTML path or running app URL')
    parser.add_argument('--count', type=int, help='Expected number of tickers')
    parser.add_argument('--check-tooltips', action='store_true', help='Test stock and ETF hovers')
    args = parser.parse_args()
    url = args.page if urlparse(args.page).scheme else Path(args.page).resolve(strict=True).as_uri()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 850})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(url)
        check(page, args.count, args.check_tooltips)
        assert not errors, f'Uncaught browser errors: {errors}'
        browser.close()
    print('Linked views passed in Chromium.')


if __name__ == '__main__':
    main()
