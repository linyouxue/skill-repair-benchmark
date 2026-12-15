import pandas as pd
import re
from collections import defaultdict

pat = re.compile(r'\bpalantir\b', re.IGNORECASE)

def n(s):
    s = '' if s is None else str(s)
    s = s.lower()
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

usecols = ['NAMEOFISSUER','TITLEOFCLASS','CUSIP','PUTCALL']
chunksize = 500_000

hits = []
for chunk in pd.read_csv('/root/2025-q3/INFOTABLE.tsv', sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
    m = chunk['NAMEOFISSUER'].fillna('').str.contains(pat)
    sub = chunk[m].copy()
    if sub.empty:
        continue
    sub['CUSIP'] = sub['CUSIP'].fillna('').astype(str).str.strip().str.upper()
    sub['PUTCALL'] = sub['PUTCALL'].fillna('').astype(str).str.strip()
    sub['NAME_N'] = sub['NAMEOFISSUER'].map(n)
    sub['TITLE_N'] = sub['TITLEOFCLASS'].fillna('').astype(str).map(n)
    hits.append(sub)

pal = pd.concat(hits, ignore_index=True)
# non-option, class a-ish
pal = pal[pal['PUTCALL'] == '']
pal = pal[pal['TITLE_N'].str.contains('cl a|class a|common|com', regex=True, na=False)]

# group by cusip with some samples
by = pal.groupby('CUSIP')
print('Distinct CUSIPs:', len(by))
for cusip, g in by:
    names = sorted(set(g['NAME_N']))
    titles = sorted(set(g['TITLE_N']))
    print('\nCUSIP', cusip)
    print(' sample NAMEOFISSUER normalized (up to 8):')
    for s in names[:8]:
        print('  ', s)
    print(' sample TITLEOFCLASS normalized (up to 8):')
    for s in titles[:8]:
        print('  ', s)

# strict rule: issuer exactly palantir technologies inc
strict = pal[pal['NAME_N'] == 'palantir technologies inc']
print('\nStrict issuer=="palantir technologies inc" cusips:', sorted(set(strict['CUSIP'])))
# slightly looser: startswith
loose = pal[pal['NAME_N'].str.startswith('palantir technologies', na=False)]
print('Loose issuer startswith "palantir technologies" cusips:', sorted(set(loose['CUSIP'])))
