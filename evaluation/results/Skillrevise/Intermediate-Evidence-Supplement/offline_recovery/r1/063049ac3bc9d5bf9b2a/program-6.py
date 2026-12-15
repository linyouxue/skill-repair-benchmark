import urllib.request as u, json
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
hdrs = {'User-Agent':UA, 'Accept':'application/json','Accept-Language':'en-US,en;q=0.9',
        'Referer':'https://www.imf.org/external/datamapper/'}
for url in [
    'https://www.imf.org/external/datamapper/api/v1/NGDP_R/GEO',
    'https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/GEO',
]:
    try:
        r = u.urlopen(u.Request(url, headers=hdrs), timeout=20)
        d = json.loads(r.read())
        print(url)
        print(json.dumps(d)[:2000])
    except u.HTTPError as e:
        print(url, 'err', e.code, e.read()[:200])
    except Exception as e:
        print(url, 'err', e)
