import json
import re
from collections import defaultdict

import pandas as pd

Q2_DIR = '/root/2025-q2'
Q3_DIR = '/root/2025-q3'
COVER_COL_ACCESSION = 'ACCESSION_NUMBER'
COVER_COL_NAME = 'FILINGMANAGER_NAME'
INFO_COL_ACCESSION = 'ACCESSION_NUMBER'
INFO_COL_CUSIP = 'CUSIP'
INFO_COL_VALUE = 'VALUE'
INFO_COL_PUTCALL = 'PUTCALL'
INFO_COL_ISSUER = 'NAMEOFISSUER'

q2_cover_path = f'{Q2_DIR}/COVERPAGE.tsv'
q3_cover_path = f'{Q3_DIR}/COVERPAGE.tsv'
q2_info_path = f'{Q2_DIR}/INFOTABLE.tsv'
q3_info_path = f'{Q3_DIR}/INFOTABLE.tsv'

q2_cover = pd.read_csv(q2_cover_path, sep='\t', dtype=str)
q3_cover = pd.read_csv(q3_cover_path, sep='\t', dtype=str)

try:
    from rapidfuzz import fuzz
    def score(a, b):
        return fuzz.token_set_ratio(a, b)
except Exception:
    import difflib
    def score(a, b):
        return int(100 * difflib.SequenceMatcher(None, a, b).ratio())

_generic_tokens = {
    'capital','partners','partner','management','advisors','advisor','investments','investment',
    'asset','assets','fund','funds','lp','l.p','llc','l.l.c','inc','co','company','corp','corporation'
}

def norm(s: str) -> str:
    s = '' if s is None else str(s)
    s = s.lower()
    s = re.sub(r'[^a-z0-9\s]+', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def fuzzy_candidates(cover_df: pd.DataFrame, query: str, topk: int = 10):
    q = norm(query)
    names = cover_df[COVER_COL_NAME].fillna('')
    scored = []
    for i, name in enumerate(names):
        s = norm(name)
        sc = score(q, s)
        scored.append((sc, i, name, cover_df.at[i, COVER_COL_ACCESSION]))
    scored.sort(reverse=True, key=lambda x: x[0])
    return scored[:topk]


def non_option_mask(series: pd.Series) -> pd.Series:
    # non-option if PUTCALL is NaN/None/empty after strip
    s = series.fillna('')
    return s.astype(str).str.strip().eq('')


def validate_accessions_have_holdings(info_path: str, accessions):
    accessions = [a for a in accessions if isinstance(a, str) and a.strip()]
    acc_set = set(accessions)
    counts = defaultdict(int)
    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        dtype={INFO_COL_ACCESSION: str, INFO_COL_PUTCALL: str},
        usecols=[INFO_COL_ACCESSION, INFO_COL_PUTCALL],
        chunksize=1_000_000,
        low_memory=True,
    ):
        chunk = chunk[chunk[INFO_COL_ACCESSION].isin(acc_set)]
        if chunk.empty:
            continue
        chunk = chunk[non_option_mask(chunk[INFO_COL_PUTCALL])]
        if chunk.empty:
            continue
        vc = chunk[INFO_COL_ACCESSION].value_counts()
        for acc, c in vc.items():
            counts[acc] += int(c)
    return counts


def pick_best_accession(cover_df, info_path, query: str):
    cands = fuzzy_candidates(cover_df, query, topk=10)
    cand_accessions = [c[3] for c in cands]
    counts = validate_accessions_have_holdings(info_path, cand_accessions)
    for sc, i, name, acc in cands:
        if counts.get(acc, 0) > 0:
            return {
                'accession': acc,
                'manager_name': name,
                'score': sc,
                'non_option_rows': counts.get(acc, 0),
                'top_candidates': cands,
            }
    raise RuntimeError(f'No validated accession found for query={query!r}')


def fund_aum_and_stockcount(info_path: str, accession: str):
    value_sum = 0.0
    cusips = set()
    raw_rows = 0
    filt_rows = 0

    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        dtype={INFO_COL_ACCESSION: str, INFO_COL_CUSIP: str, INFO_COL_PUTCALL: str},
        usecols=[INFO_COL_ACCESSION, INFO_COL_CUSIP, INFO_COL_VALUE, INFO_COL_PUTCALL],
        chunksize=1_000_000,
        low_memory=True,
    ):
        c = chunk[chunk[INFO_COL_ACCESSION].eq(accession)]
        if c.empty:
            continue
        raw_rows += len(c)
        c = c[non_option_mask(c[INFO_COL_PUTCALL])]
        if c.empty:
            continue
        filt_rows += len(c)
        v = pd.to_numeric(c[INFO_COL_VALUE], errors='coerce').fillna(0)
        value_sum += float(v.sum())
        for cusip in c[INFO_COL_CUSIP].dropna().astype(str):
            cusip = cusip.strip().upper()
            if cusip:
                cusips.add(cusip)

    return {
        'aum': value_sum,
        'distinct_cusips': len(cusips),
        'raw_rows': raw_rows,
        'filtered_rows': filt_rows,
    }


def cusip_value_map_for_fund(info_path: str, accession: str):
    agg = defaultdict(float)
    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        dtype={INFO_COL_ACCESSION: str, INFO_COL_CUSIP: str, INFO_COL_PUTCALL: str},
        usecols=[INFO_COL_ACCESSION, INFO_COL_CUSIP, INFO_COL_VALUE, INFO_COL_PUTCALL],
        chunksize=1_000_000,
        low_memory=True,
    ):
        c = chunk[chunk[INFO_COL_ACCESSION].eq(accession)]
        if c.empty:
            continue
        c = c[non_option_mask(c[INFO_COL_PUTCALL])]
        if c.empty:
            continue
        c[INFO_COL_VALUE] = pd.to_numeric(c[INFO_COL_VALUE], errors='coerce').fillna(0)
        g = c.groupby(INFO_COL_CUSIP, dropna=True)[INFO_COL_VALUE].sum()
        for cusip, val in g.items():
            if cusip is None:
                continue
            cusip_s = str(cusip).strip().upper()
            if not cusip_s:
                continue
            agg[cusip_s] += float(val)
    return agg


def find_palantir_cusip_q3(info_path: str):
    # Prefer holdings-grounded search on issuer name
    totals = defaultdict(float)
    samples = {}
    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        dtype={INFO_COL_CUSIP: str, INFO_COL_PUTCALL: str, INFO_COL_ISSUER: str},
        usecols=[INFO_COL_ISSUER, INFO_COL_CUSIP, INFO_COL_VALUE, INFO_COL_PUTCALL],
        chunksize=1_000_000,
        low_memory=True,
    ):
        c = chunk[non_option_mask(chunk[INFO_COL_PUTCALL])]
        if c.empty:
            continue
        mask = c[INFO_COL_ISSUER].fillna('').astype(str).str.contains('palantir', case=False, regex=False)
        c = c[mask]
        if c.empty:
            continue
        c[INFO_COL_VALUE] = pd.to_numeric(c[INFO_COL_VALUE], errors='coerce').fillna(0)
        g = c.groupby(INFO_COL_CUSIP, dropna=True)[INFO_COL_VALUE].sum()
        for cusip, val in g.items():
            if cusip is None:
                continue
            cusip_s = str(cusip).strip().upper()
            if not cusip_s:
                continue
            totals[cusip_s] += float(val)
        # store a sample issuer per cusip for audit
        for cusip_s, issuer in zip(
            c[INFO_COL_CUSIP].fillna('').astype(str).str.strip().str.upper().tolist(),
            c[INFO_COL_ISSUER].fillna('').astype(str).tolist(),
        ):
            if cusip_s and cusip_s not in samples:
                samples[cusip_s] = issuer

    if not totals:
        raise RuntimeError('No Palantir matches found in NAMEOFISSUER')

    best = max(totals.items(), key=lambda kv: kv[1])
    return {
        'cusip': best[0],
        'total_value': best[1],
        'issuer_sample': samples.get(best[0], ''),
        'all_candidates': sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:10],
    }


def top_holders_by_value(info_path: str, cover_df: pd.DataFrame, target_cusip: str, topk: int = 3):
    target_cusip = target_cusip.strip().upper()
    agg = defaultdict(float)
    matched_rows = 0

    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        dtype={INFO_COL_ACCESSION: str, INFO_COL_CUSIP: str, INFO_COL_PUTCALL: str},
        usecols=[INFO_COL_ACCESSION, INFO_COL_CUSIP, INFO_COL_VALUE, INFO_COL_PUTCALL],
        chunksize=1_000_000,
        low_memory=True,
    ):
        c = chunk[chunk[INFO_COL_CUSIP].fillna('').astype(str).str.strip().str.upper().eq(target_cusip)]
        if c.empty:
            continue
        c = c[non_option_mask(c[INFO_COL_PUTCALL])]
        if c.empty:
            continue
        matched_rows += len(c)
        c[INFO_COL_VALUE] = pd.to_numeric(c[INFO_COL_VALUE], errors='coerce').fillna(0)
        g = c.groupby(INFO_COL_ACCESSION, dropna=True)[INFO_COL_VALUE].sum()
        for acc, val in g.items():
            if acc is None:
                continue
            acc_s = str(acc).strip()
            if not acc_s:
                continue
            agg[acc_s] += float(val)

    if not agg:
        raise RuntimeError(f'No holders found for CUSIP={target_cusip}')

    top = sorted(agg.items(), key=lambda kv: kv[1], reverse=True)[:topk]

    cover_map = (
        cover_df[[COVER_COL_ACCESSION, COVER_COL_NAME]]
        .dropna(subset=[COVER_COL_ACCESSION])
        .astype({COVER_COL_ACCESSION: str, COVER_COL_NAME: str})
        .set_index(COVER_COL_ACCESSION)[COVER_COL_NAME]
        .to_dict()
    )

    names = []
    missing = []
    for acc, _ in top:
        nm = cover_map.get(acc)
        if nm is None:
            missing.append(acc)
        else:
            names.append(nm)

    if missing:
        raise RuntimeError(f'Missing coverpage names for accessions: {missing[:5]}')

    return {
        'names': names,
        'matched_rows': matched_rows,
        'top_accessions': top,
    }

# Q1/Q2: Renaissance (Q3)
rena = pick_best_accession(q3_cover, q3_info_path, 'renaissance technologies')
rena_metrics = fund_aum_and_stockcount(q3_info_path, rena['accession'])

# Q3: Berkshire deltas
brk_q2 = pick_best_accession(q2_cover, q2_info_path, 'berkshire hathaway')
brk_q3 = pick_best_accession(q3_cover, q3_info_path, 'berkshire hathaway')

brk2_map = cusip_value_map_for_fund(q2_info_path, brk_q2['accession'])
brk3_map = cusip_value_map_for_fund(q3_info_path, brk_q3['accession'])

all_cusips = set(brk2_map) | set(brk3_map)
deltas = []
for cusip in all_cusips:
    d = brk3_map.get(cusip, 0.0) - brk2_map.get(cusip, 0.0)
    if d > 0:
        deltas.append((cusip, d))
deltas.sort(key=lambda x: x[1], reverse=True)
top5_buys = [c for c, _ in deltas[:5]]

# Q4: Palantir top holders (Q3)
pltr = find_palantir_cusip_q3(q3_info_path)
pltr_holders = top_holders_by_value(q3_info_path, q3_cover, pltr['cusip'], topk=3)

answers = {
    'q1_answer': float(rena_metrics['aum']),
    'q2_answer': int(rena_metrics['distinct_cusips']),
    'q3_answer': top5_buys,
    'q4_answer': pltr_holders['names'],
}

# Prefer integer output for AUM when it is effectively integral
if abs(answers['q1_answer'] - round(answers['q1_answer'])) < 1e-6:
    answers['q1_answer'] = int(round(answers['q1_answer']))

out_path = '/root/answers.json'
with open(out_path, 'w') as f:
    json.dump(answers, f, indent=4)

print('Selected Renaissance accession:', rena)
print('Renaissance metrics:', rena_metrics)
print('Selected Berkshire Q2 accession:', brk_q2)
print('Selected Berkshire Q3 accession:', brk_q3)
print('Top 5 increased CUSIPs:', top5_buys)
print('Palantir CUSIP selection:', pltr)
print('Palantir top holders:', pltr_holders)
print('Wrote', out_path)
