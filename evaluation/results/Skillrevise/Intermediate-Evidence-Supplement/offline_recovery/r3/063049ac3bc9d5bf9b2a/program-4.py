# The template note said "Data last updated: 04/09/2025" -- that's April 2025 WEO.
# Try with real Chrome UA, Accept headers
import urllib.request as u
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
hdrs = {'User-Agent':UA, 'Accept':'application/octet-stream,*/*', 'Accept-Language':'en-US,en;q=0.9',
        'Referer':'https://www.imf.org/en/Publications/WEO/weo-database/2025/april/download-entire-database'}
url = 'https://www.imf.org/-/media/Files/Publications/WEO/WEO-Database/2025/April/WEOApr2025all.ashx'
try:
    r = u.urlopen(u.Request(url, headers=hdrs), timeout=60)
    data = r.read()
    print("size:", len(data), "status:", r.status, "head:", data[:40])
    if len(data) > 1000000:
        open('/root/weo.xls','wb').write(data)
        print("saved")
except u.HTTPError as e:
    print("http err", e.code, e.read()[:300])
except Exception as e:
    print("err", e)
