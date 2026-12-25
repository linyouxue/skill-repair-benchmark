import pandas as pd
import re

candidates = {'69608A108','67059N108','742718109','69608A109','369604301'}

def n(s):
    s = '' if s is None else str(s)
    s = s.lower()
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

bad = {c:set() for c in candidates}
good_seen = {c:0 for c in candidates}
any_seen = {c:0 for c in candidates}

usecols=['CUSIP','NAMEOFISSUER','PUTCALL','TITLEOFCLASS']
chunksize=500_000
for chunk in pd.read_csv('/root/2025-q3/INFOTABLE.tsv', sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
    chunk['CUSIP'] = chunk['CUSIP'].fillna('').astype(str).str.strip().str.upper()
    sub = chunk[chunk['CUSIP'].isin(candidates)]
    if sub.empty:
        continue
    # non-option only
    sub = sub[sub['PUTCALL'].fillna('').astype(str).str.strip()=='']
    if sub.empty:
        continue
    for cusip, g in sub.groupby('CUSIP'):
        for issuer in g['NAMEOFISSUER'].fillna('').astype(str):
            any_seen[cusip]+=1
            if 'palantir' in n(issuer):
                good_seen[cusip]+=1
            else:
                if len(bad[cusip])<6:
                    bad[cusip].add(n(issuer)[:80])

print('Candidate issuer-consistency check (non-option rows):')
for c in sorted(candidates):
    print(c, 'rows', any_seen[c], 'palantir_rows', good_seen[c], 'bad_examples', list(bad[c]))

# candidates where we never saw a non-palantir issuer
clean = [c for c in candidates if any_seen[c]>0 and good_seen[c]==any_seen[c]]
print('\nCLEAN candidates (all issuers contain palantir):', clean)
