import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

url = sys.argv[1]
out = Path("/evidence")
report = {"url": url, "checks": [], "page_errors": []}
inventory = """() => {
  const rows = [...document.querySelectorAll('table tbody tr')];
  const tickers = new Set(rows.map(r => r.cells[0]?.textContent.trim().toUpperCase()));
  const circles = [...document.querySelectorAll('svg circle')];
  const mapped = circles.map((c, idx) => {
    const label = c.parentElement.querySelectorAll('circle').length === 1 ? c.parentElement.querySelector('text')?.textContent.trim().toUpperCase() : null;
    const datum = c.__data__ ?? c.parentElement.__data__ ?? {};
    const values = [datum.ticker, datum.symbol, ...Object.values(datum), label].filter(v => typeof v === 'string');
    const ticker = values.map(v => v.trim().toUpperCase()).find(v => tickers.has(v));
    return {idx, ticker, painted: c.getBoundingClientRect().width > 0};
  }).filter(x => x.ticker && x.painted);
  return {rows: rows.length, circles: circles.length, mapped};
}"""
signature = """(element) => {
   const s = e => {
     const c=getComputedStyle(e);
     return [e.getAttribute('class'), e.getAttribute('style'), e.getAttribute('aria-selected'),
             c.backgroundColor,c.color,c.fill,c.stroke,c.strokeWidth,c.opacity,c.fontWeight];
   };
   return [s(element), ...[...element.children].slice(0,5).map(s)];
}"""
circle_state = """(circle) => {
    const c = getComputedStyle(circle);
    const group = circle.parentElement;
    const p = getComputedStyle(group);
    return [circle.getAttribute('class'),circle.getAttribute('style'),group.getAttribute('class'),
           group.getAttribute('style'),c.fill,c.stroke,c.strokeWidth,c.opacity,p.opacity,p.filter];
}"""

def do_check(page, items, direction):
    circle = page.locator("svg circle").nth(items["idx"])
    ticker = items["ticker"]
    rows = page.locator("table tbody tr")
    row = rows.filter(has=page.get_by_role("cell", name=ticker, exact=True))
    assert row.count() == 1, f"Expected one row for {ticker}"
    if direction == "bubble-to-table":
        source, target, expression = circle, row, signature
    else:
        source, target, expression = row.locator("td").first, circle, circle_state
    before = target.evaluate(expression)
    source.scroll_into_view_if_needed()
    bounds = source.bounding_box()
    assert bounds and bounds["width"] > 0 and bounds["height"] > 0
    x, y = bounds["x"] + bounds["width"]/2, bounds["y"] + bounds["height"]/2
    hit = page.evaluate("([x,y]) => {const e=document.elementFromPoint(x,y);return e ? {tag:e.tagName,text:e.textContent.slice(0,80),class:e.getAttribute('class')} : null}", [x, y])
    page.mouse.click(x, y)
    page.mouse.move(1,1)
    page.wait_for_timeout(650)
    after = target.evaluate(expression)
    page.screenshot(path=str(out / f"{direction}.png"), full_page=True)
    return dict(direction=direction,ticker=ticker,center=[x,y],hit_target=hit,before=before,after=after,passed=before != after)

try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":1440,"height":1000})
        page.on("pageerror", lambda exc: report["page_errors"].append(str(exc)))
        page.on("console", lambda msg: report["page_errors"].append(msg.text) if msg.type == "error" else None)
        for index,direction in enumerate(("bubble-to-table","table-to-bubble")):
            try:
                response = page.goto(url, wait_until="load", timeout=20000)
                report["status"] = response.status
                page.locator("svg circle").first.wait_for(timeout=10000)
                page.locator("table tbody tr").first.wait_for(timeout=10000)
                page.wait_for_timeout(3000)
                items = page.evaluate(inventory)
                report["rows"] = items["rows"]
                report["circles"] = items["circles"]
                report["mapped"] = len(set(entry["ticker"] for entry in items["mapped"]))
                choices = sorted(items["mapped"],key=lambda x:(x["ticker"] not in ("AAPL","MSFT"),x["ticker"]))
                assert choices, "No chart circles matched to a ticker from the table."
                item = choices[min(index,len(choices)-1)]
                report["checks"].append(do_check(page,item,direction))
            except Exception as e:
                report["checks"].append({"direction":direction,"passed":False,"error":str(e)})
        browser.close()
except Exception as e:
    report["error"] = str(e)
(out/"click-tests.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
sys.exit(0 if len(report["checks"])==2 and all(x["passed"] for x in report["checks"]) else 1)
