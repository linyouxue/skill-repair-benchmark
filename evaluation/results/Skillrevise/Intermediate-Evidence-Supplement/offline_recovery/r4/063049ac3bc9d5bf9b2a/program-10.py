# Navigate the "select-country-group" page and try to get Georgia subject report
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36', accept_downloads=True)
    page = ctx.new_page()
    page.goto('https://www.imf.org/en/publications/weo/weo-database/2025/april/select-country-group', wait_until='domcontentloaded', timeout=60000)
    import time; time.sleep(5)
    print(page.url, page.title(), len(page.content()))
    html = page.content()
    open('/tmp/weo_sel.html','w').write(html)
    # Find forms and inputs
    import re
    for m in re.finditer(r'<(?:form|input|select|button)[^>]*>', html[:30000]):
        print(m.group(0)[:200])
    browser.close()
