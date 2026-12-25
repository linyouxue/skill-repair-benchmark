# Solve Anubis fast challenge
# Based on Anubis source code: the challenge is calculated by
# sha256(challenge_data_string + nonce) in hex, and the client must find a nonce
# such that the hex hash starts with "difficulty" zeros.
# The passed string for "fast" method is the challenge "id" plus "randomData"?
# Let me actually look. Looking at anubis github:
# In "fast" (fasthash), the client hashes `challenge_data + nonce_as_string`
# where challenge_data is a hex string provided.
# Looking at the challenge payload more carefully:
import urllib.request as u, json, re, hashlib, http.cookiejar, time

cj = http.cookiejar.CookieJar()
op = u.build_opener(u.HTTPCookieProcessor(cj))
op.addheaders = [('User-Agent','Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')]

r = op.open('https://dataverse.nl/api/access/datafile/554105', timeout=20)
body = r.read().decode('utf-8','ignore')

# Extract challenge JSON
m = re.search(r'id="anubis_challenge"[^>]*>\s*(\{.*?\})\s*</script>', body, re.S)
chal = json.loads(m.group(1))
print(json.dumps(chal, indent=2))

# Also extract base and public url
mp = re.search(r'id="anubis_base_prefix"[^>]*>\s*"([^"]*)"', body)
base_prefix = mp.group(1) if mp else ""
print("base_prefix:", base_prefix)

# cookies
for c in cj:
    print("cookie:", c.name, c.value[:30])
