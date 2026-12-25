from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
    ctx = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36')
    page = ctx.new_page()
    # First visit the landing page
    page.goto('https://www.imf.org/en/Publications/WEO/weo-database/2025/april', timeout=60000)
    print("title:", page.title())
    import time; time.sleep(3)
    # Try to directly fetch the ashx 
    r = ctx.request.get('https://www.imf.org/-/media/Files/Publications/WEO/WEO-Database/2025/April/WEOApr2025all.ashx', timeout=60000)
    print("ashx status:", r.status, "len:", len(r.body()))
    if r.status==200 and len(r.body())>1_000_000:
        open('/root/weo.xls','wb').write(r.body())
        print("SAVED weo.xls")
    browser.close()
