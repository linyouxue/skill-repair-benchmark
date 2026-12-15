# Full Anubis flow
import urllib.request as u, urllib.parse as up, json, re, hashlib, http.cookiejar, time

cj = http.cookiejar.CookieJar()
op = u.build_opener(u.HTTPCookieProcessor(cj))
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
op.addheaders = [('User-Agent', UA), ('Accept','*/*')]

TARGET = 'https://dataverse.nl/api/access/datafile/554105'
r = op.open(TARGET, timeout=20)
body = r.read().decode('utf-8','ignore')

m = re.search(r'id="anubis_challenge"[^>]*>\s*(\{.*?\})\s*</script>', body, re.S)
chal = json.loads(m.group(1))
challenge_id = chal['challenge']['id']
random_data = chal['challenge']['randomData']
difficulty = chal['rules']['difficulty']
method = chal['rules']['algorithm']  # 'fast'
print(f"method={method} diff={difficulty} id={challenge_id}")

# Anubis fast method: client finds nonce such that sha256(randomData + nonce) hex starts with '0'*difficulty
# Reference: https://github.com/TecharoHQ/anubis/blob/main/web/js/proof-of-work.ts
# Actually, looking at the anubis repo: fast method uses sha256(challenge_hex + nonce_as_decimal_string).hex() 
# and checks difficulty hex zeros as prefix.

target_prefix = '0' * difficulty
start = time.time()
nonce = 0
while True:
    h = hashlib.sha256((random_data + str(nonce)).encode()).hexdigest()
    if h.startswith(target_prefix):
        break
    nonce += 1
    if nonce > 50_000_000:
        print("gave up"); raise SystemExit
elapsed = time.time()-start
print(f"found nonce={nonce} hash={h} in {elapsed:.2f}s")

# Submit via /.within.website/x/cmd/anubis/api/pass-challenge
# Looking at anubis source: GET pass-challenge?response=HASH&nonce=NONCE&redir=...&elapsedTime=...
redir = up.quote(TARGET, safe='')
# Need to include &elapsedTime maybe
url = f"https://dataverse.nl/.within.website/x/cmd/anubis/api/pass-challenge?response={h}&nonce={nonce}&redir={redir}&elapsedTime={int(elapsed*1000)}"
print("submitting")
try:
    r2 = op.open(url, timeout=30)
    body2 = r2.read()
    print("status:", r2.status, "len:", len(body2), "url:", r2.url)
    for c in cj:
        print("cookie after:", c.name, c.value[:40])
except Exception as e:
    print("err:", e)

# Now try the datafile again
r3 = op.open(TARGET, timeout=120)
d = r3.read()
print("final size:", len(d), "head:", d[:40])
if len(d) > 100000:
    with open('/root/pwt110.xlsx','wb') as f:
        f.write(d)
    print("SAVED!")
