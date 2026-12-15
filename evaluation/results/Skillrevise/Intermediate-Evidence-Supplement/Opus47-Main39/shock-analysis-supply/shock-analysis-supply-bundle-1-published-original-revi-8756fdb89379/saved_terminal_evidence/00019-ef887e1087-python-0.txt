# Try harder - maybe wait, retry with cookies, or try the DOI
import urllib.request as u, urllib.error, http.cookiejar
cj = http.cookiejar.CookieJar()
op = u.build_opener(u.HTTPCookieProcessor(cj))
op.addheaders = [('User-Agent','Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'),
                 ('Accept','*/*'),
                 ('Accept-Language','en-US,en;q=0.9')]
# First visit the dataset page to get cookies
try:
    r = op.open('https://dataverse.nl/dataset.xhtml?persistentId=doi:10.34894/FABVLR', timeout=20)
    print("dataset page:", r.status, len(r.read()))
except Exception as e:
    print("err1:", e)
# Now try data file
try:
    r = op.open('https://dataverse.nl/api/access/datafile/554105', timeout=60)
    data = r.read()
    print("datafile:", r.status, len(data), repr(data[:50]))
    if len(data) > 100000:
        with open('/root/pwt110.xlsx','wb') as f:
            f.write(data)
        print("saved!")
except Exception as e:
    print("err2:", e)
