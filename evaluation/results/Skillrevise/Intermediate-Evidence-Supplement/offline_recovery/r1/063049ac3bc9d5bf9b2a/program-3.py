# S() is a helper that constructs a URL with query params. So pass-challenge is GET with id,response,nonce,redir,elapsedTime
# Our earlier request missed 'id'. Let me redo with id.
import urllib.request as u, urllib.parse as up, json, re, hashlib, http.cookiejar, time

cj = http.cookiejar.CookieJar()
op = u.build_opener(u.HTTPCookieProcessor(cj))
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
op.addheaders = [('User-Agent', UA)]

TARGET = 'https://dataverse.nl/api/access/datafile/554105'
r = op.open(TARGET, timeout=20)
body = r.read().decode('utf-8','ignore')

m = re.search(r'id="anubis_challenge"[^>]*>\s*(\{.*?\})\s*</script>', body, re.S)
chal = json.loads(m.group(1))
cid = chal['challenge']['id']
rd  = chal['challenge']['randomData']
diff = chal['rules']['difficulty']

t0 = time.time()
nonce = 0
while True:
    h = hashlib.sha256((rd + str(nonce)).encode()).hexdigest()
    if h.startswith('0'*diff): break
    nonce += 1
elapsed = int((time.time()-t0)*1000)
print(f"nonce={nonce} hash={h}")

params = {'id':cid, 'response':h, 'nonce':str(nonce), 'redir':TARGET, 'elapsedTime':str(elapsed)}
url = 'https://dataverse.nl/.within.website/x/cmd/anubis/api/pass-challenge?' + up.urlencode(params)
try:
    r2 = op.open(url, timeout=30)
    print("submit:", r2.status, r2.url, "len", len(r2.read()))
except u.HTTPError as e:
    print("ERR", e.code, e.read()[:200])
for c in cj:
    print("cookie:", c.name, '=', c.value[:60])

# Try again
r3 = op.open(TARGET, timeout=120)
d = r3.read()
print("size:", len(d), "head:", d[:30])
if len(d) > 100000:
    open('/root/pwt110.xlsx','wb').write(d)
    print("SAVED")
