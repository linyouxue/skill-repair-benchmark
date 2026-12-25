# Perhaps the page needs full networkidle wait - let me try with timeout handling and capture responses
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36', accept_downloads=True)
    page = ctx.new_page()
    try:
        page.goto('https://www.imf.org/en/publications/weo/weo-database/2025/april/download-entire-database', wait_until='domcontentloaded', timeout=30000)
    except Exception as e:
        print("err:", e)
    import time; time.sleep(5)
    print("URL:", page.url, "title:", page.title())
    content = page.content()
    print("content len:", len(content))
    # Save to inspect
    open('/tmp/weo_page.html','w').write(content)
    # search for ashx
    import re
    for m in re.finditer(r'(?:href|src)="([^"]*ashx[^"]*)"', content):
        print(m.group(1))
    browser.close()
