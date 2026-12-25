# IMF DataMapper API - should be open
import urllib.request as u, json
UA = 'Mozilla/5.0'
# Try WEO DataMapper for Georgia GDP
for url in [
    'https://www.imf.org/external/datamapper/api/v1/NGDP_R/GEO',
    'https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/GEO',
]:
    try:
        r = u.urlopen(u.Request(url, headers={'User-Agent':UA}), timeout=20)
        d = json.loads(r.read())
        print(url)
        print(json.dumps(d, indent=1)[:2000])
    except Exception as e:
        print(url, 'err', e)
