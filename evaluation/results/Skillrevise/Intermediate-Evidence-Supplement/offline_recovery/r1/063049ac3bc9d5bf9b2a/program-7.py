import requests
# Browser-like headers
h = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate, br',
    'DNT': '1',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
    'Sec-Fetch-User': '?1',
    'sec-ch-ua': '"Chromium";v="127", "Not;A=Brand";v="24"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
}
s = requests.Session()
# First visit the WEO landing page
r = s.get('https://www.imf.org/en/Publications/WEO/weo-database/2025/april', headers=h, timeout=30, allow_redirects=True)
print("landing:", r.status_code, len(r.content))
# Now get the all-ashx
r = s.get('https://www.imf.org/-/media/Files/Publications/WEO/WEO-Database/2025/April/WEOApr2025all.ashx', headers=h, timeout=60)
print("ashx:", r.status_code, len(r.content), r.content[:40])
if r.status_code==200 and len(r.content) > 1_000_000:
    open('/root/weo.xls','wb').write(r.content)
    print("saved weo.xls")
