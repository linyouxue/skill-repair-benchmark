import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

Q2_DIR = Path('/root/2025-q2')
Q3_DIR = Path('/root/2025-q3')

ACC_COL = 'ACCESSION_NUMBER'
NAME_COL = 'FILINGMANAGER_NAME'
CITY_COL = 'FILINGMANAGER_CITY'
STATE_COL = 'FILINGMANAGER_STATEORCOUNTRY'
QTR_COL = 'REPORTCALENDARORQUARTER'

Q2_QTR_END = '30-JUN-2025'
Q3_QTR_END = '30-SEP-2025'


def norm(s: str) -> str:
    s = '' if s is None else str(s)
    s = s.lower()
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def token_sort_ratio(a: str, b: str) -> float:
    ta = ' '.join(sorted(norm(a).split()))
    tb = ' '.join(sorted(norm(b).split()))
    if not ta or not tb:
        return 0.0
    return SequenceMatcher(None, ta, tb).ratio()


def read_tsv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, sep='\t', dtype=str, low_memory=False)


def fuzzy_best_accession(
    cover_df: pd.DataFrame,
    term: str,
    quarter_end: str,
    prefer_city: str | None = None,
    prefer_state: str | None = None,
    topk: int = 12,
):
    df = cover_df[cover_df[QTR_COL].fillna('') == quarter_end]
    if df.empty:
        raise RuntimeError(f'No COVERPAGE rows match quarter_end={quarter_end}')

    rows = []
    for _, r in df[[ACC_COL, NAME_COL, CITY_COL, STATE_COL]].iterrows():
        score = token_sort_ratio(term, r[NAME_COL])
        if prefer_city and norm(prefer_city) in norm(r[CITY_COL]):
            score += 0.03
        if prefer_state and norm(prefer_state) == norm(r[STATE_COL]):
            score += 0.02
        rows.append((score, r[ACC_COL], r[NAME_COL], r[CITY_COL], r[STATE_COL]))

    rows.sort(reverse=True, key=lambda x: x[0])
    top = rows[:topk]
    best = top[0]
    ambiguous = len(top) > 1 and (best[0] - top[1][0]) < 0.01
    return best, top, ambiguous


def summary_tablevaluetotal(summary_df: pd.DataFrame, accession: str) -> int:
    row = summary_df.loc[summary_df[ACC_COL] == accession]
    if row.empty:
        raise RuntimeError(f'No SUMMARYPAGE row for accession {accession}')
    if len(row) != 1:
        row = row.iloc[[0]]
    v = row.iloc[0]['TABLEVALUETOTAL']
    return int(float(str(v).replace(',', '').strip()))


def distinct_cusip_count(infotable_path: Path, accession: str) -> int:
    usecols = [ACC_COL, 'CUSIP']
    seen = set()
    chunksize = 500_000
    for i, chunk in enumerate(pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize), start=1):
        sub = chunk[chunk[ACC_COL] == accession]
        if not sub.empty:
            for c in sub['CUSIP'].dropna().astype(str):
                c = c.strip().upper()
                if c:
                    seen.add(c)
        if i % 40 == 0:
            print(f'  scanned {i*chunksize:,} rows for distinct CUSIPs... found {len(seen)} so far')
    return len(seen)


def value_by_cusip(infotable_path: Path, accession: str) -> dict[str, float]:
    usecols = [ACC_COL, 'CUSIP', 'VALUE']
    out: dict[str, float] = {}
    chunksize = 500_000
    for i, chunk in enumerate(pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize), start=1):
        sub = chunk[chunk[ACC_COL] == accession]
        if not sub.empty:
            sub = sub.dropna(subset=['CUSIP', 'VALUE'])
            if not sub.empty:
                vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
                sub = sub.assign(_val=vals).dropna(subset=['_val'])
                if not sub.empty:
                    grp = sub.groupby(sub['CUSIP'].astype(str).str.strip().str.upper())['_val'].sum()
                    for cusip, v in grp.items():
                        if cusip:
                            out[cusip] = out.get(cusip, 0.0) + float(v)
        if i % 40 == 0:
            print(f'  scanned {i*chunksize:,} rows for value_by_cusip... distinct cusips {len(out)}')
    return out


def find_palantir_cusip(infotable_path: Path) -> str:
    # Pass 1: discover candidate CUSIPs from Palantir-labeled issuer rows
    pat = re.compile(r'\bpalantir\b', re.IGNORECASE)
    usecols = ['CUSIP', 'NAMEOFISSUER', 'PUTCALL', 'TITLEOFCLASS']
    chunksize = 500_000
    candidates = set()
    for i, chunk in enumerate(pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize), start=1):
        mask = chunk['NAMEOFISSUER'].fillna('').str.contains(pat)
        sub = chunk[mask]
        if not sub.empty:
            cus = sub['CUSIP'].fillna('').astype(str).str.strip().str.upper()
            candidates |= set(c for c in cus if c and c != '000000NAN')
        if i % 40 == 0:
            print(f'  palantir scan pass1: scanned {i*chunksize:,} rows; candidates so far {len(candidates)}')

    if not candidates:
        raise RuntimeError('No Palantir CUSIP candidates found')

    # Pass 2: sample issuer-consistency for candidates (stop sampling after cap per CUSIP)
    sample_cap = 200
    min_sample = 50

    any_seen = {c: 0 for c in candidates}
    good_seen = {c: 0 for c in candidates}

    def issuer_has_palantir(x: str) -> bool:
        return 'palantir' in norm(x)

    remaining = set(candidates)

    for i, chunk in enumerate(pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=['CUSIP','NAMEOFISSUER','PUTCALL'], chunksize=chunksize), start=1):
        chunk['CUSIP'] = chunk['CUSIP'].fillna('').astype(str).str.strip().str.upper()
        sub = chunk[chunk['CUSIP'].isin(remaining)]
        if sub.empty:
            if i % 60 == 0:
                print(f'  palantir scan pass2: scanned {i*chunksize:,} rows; remaining candidates {len(remaining)}')
            continue

        sub = sub[sub['PUTCALL'].fillna('').astype(str).str.strip() == '']
        if sub.empty:
            continue

        for cusip, g in sub.groupby('CUSIP'):
            if cusip not in remaining:
                continue
            need = sample_cap - any_seen[cusip]
            if need <= 0:
                continue
            take = g.head(need)
            for issuer in take['NAMEOFISSUER'].fillna('').astype(str):
                any_seen[cusip] += 1
                if issuer_has_palantir(issuer):
                    good_seen[cusip] += 1
            if any_seen[cusip] >= sample_cap:
                remaining.discard(cusip)

        if not remaining:
            break
        if i % 60 == 0:
            print(f'  palantir scan pass2: scanned {i*chunksize:,} rows; remaining candidates {len(remaining)}')

    scored = []
    for c in candidates:
        if any_seen[c] >= min_sample:
            ratio = good_seen[c] / any_seen[c] if any_seen[c] else 0.0
            scored.append((ratio, good_seen[c], any_seen[c], c))

    scored.sort(reverse=True)

    # choose best candidate with high ratio and enough samples
    for ratio, good, anyc, cusip in scored:
        if ratio >= 0.90 and good >= 10:
            print('  selected Palantir CUSIP candidate based on sample consistency:', (ratio, good, anyc, cusip))
            return cusip

    # If no candidate meets threshold, fail with top candidates for visibility
    print('Top Palantir candidate scores (ratio, good, any, cusip):')
    for row in scored[:10]:
        print(' ', row)
    raise RuntimeError('Could not disambiguate Palantir CUSIP reliably')


def top_holders_by_value_for_cusip(infotable_path: Path, cusip: str) -> dict[str, float]:
    usecols = [ACC_COL, 'CUSIP', 'NAMEOFISSUER', 'VALUE', 'PUTCALL']
    chunksize = 500_000
    totals: dict[str, float] = {}
    cusip_u = cusip.strip().upper()
    for i, chunk in enumerate(pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize), start=1):
        chunk['CUSIP'] = chunk['CUSIP'].fillna('').astype(str).str.strip().str.upper()
        sub = chunk[chunk['CUSIP'] == cusip_u]
        if not sub.empty:
            sub = sub[sub['PUTCALL'].fillna('').astype(str).str.strip() == '']
            # extra guard: issuer name should mention palantir (filters away obvious mislabels)
            sub = sub[sub['NAMEOFISSUER'].fillna('').map(lambda x: 'palantir' in norm(x))]
            if not sub.empty:
                vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
                sub = sub.assign(_val=vals).dropna(subset=['_val'])
                if not sub.empty:
                    grp = sub.groupby(ACC_COL)['_val'].sum()
                    for acc, v in grp.items():
                        totals[acc] = totals.get(acc, 0.0) + float(v)
        if i % 60 == 0:
            print(f'  scanned {i*chunksize:,} rows for Palantir holders... current distinct holders {len(totals)}')
    return totals


def main():
    q3_cover = read_tsv(Q3_DIR / 'COVERPAGE.tsv')
    q3_summary = read_tsv(Q3_DIR / 'SUMMARYPAGE.tsv')

    q2_cover = read_tsv(Q2_DIR / 'COVERPAGE.tsv')
    q2_summary = read_tsv(Q2_DIR / 'SUMMARYPAGE.tsv')

    # Q1: Renaissance AUM (use TABLEVALUETOTAL as reported total value)
    ren_best, ren_top, ren_amb = fuzzy_best_accession(
        q3_cover,
        term='renaissance technologies',
        quarter_end=Q3_QTR_END,
        prefer_state='NY',
    )
    print('Renaissance top candidates (score, accession, name, city, state):')
    for r in ren_top[:6]:
        print(' ', r)
    if ren_amb:
        raise RuntimeError('Ambiguous Renaissance match; need disambiguation')
    ren_acc = ren_best[1]
    ren_aum = summary_tablevaluetotal(q3_summary, ren_acc)

    # Q2: Renaissance stock count
    print('\nCounting distinct CUSIPs for Renaissance (Q3)...')
    ren_stock_count = distinct_cusip_count(Q3_DIR / 'INFOTABLE.tsv', ren_acc)

    # Q3: Berkshire deltas
    bh3_best, bh3_top, bh3_amb = fuzzy_best_accession(
        q3_cover,
        term='berkshire hathaway',
        quarter_end=Q3_QTR_END,
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q3 top candidates:')
    for r in bh3_top[:6]:
        print(' ', r)
    if bh3_amb:
        raise RuntimeError('Ambiguous Berkshire Q3 match; need disambiguation')
    bh_q3_acc = bh3_best[1]

    bh2_best, bh2_top, bh2_amb = fuzzy_best_accession(
        q2_cover,
        term='berkshire hathaway',
        quarter_end=Q2_QTR_END,
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q2 top candidates:')
    for r in bh2_top[:6]:
        print(' ', r)
    if bh2_amb:
        raise RuntimeError('Ambiguous Berkshire Q2 match; need disambiguation')
    bh_q2_acc = bh2_best[1]

    # sanity
    _ = summary_tablevaluetotal(q3_summary, bh_q3_acc)
    _ = summary_tablevaluetotal(q2_summary, bh_q2_acc)

    print('\nAggregating Berkshire Q2 holdings by CUSIP...')
    bh_q2_vals = value_by_cusip(Q2_DIR / 'INFOTABLE.tsv', bh_q2_acc)
    print('  done, distinct CUSIPs:', len(bh_q2_vals))

    print('\nAggregating Berkshire Q3 holdings by CUSIP...')
    bh_q3_vals = value_by_cusip(Q3_DIR / 'INFOTABLE.tsv', bh_q3_acc)
    print('  done, distinct CUSIPs:', len(bh_q3_vals))

    deltas = []
    for c in set(bh_q2_vals) | set(bh_q3_vals):
        d = bh_q3_vals.get(c, 0.0) - bh_q2_vals.get(c, 0.0)
        if d > 0:
            deltas.append((d, c))
    deltas.sort(reverse=True)
    top5 = [c for _, c in deltas[:5]]
    if len(top5) < 5:
        raise RuntimeError(f'Only found {len(top5)} increased positions')

    # Q4: Palantir top holders
    print('\nResolving Palantir CUSIP in Q3...')
    pal_cusip = find_palantir_cusip(Q3_DIR / 'INFOTABLE.tsv')

    print(f'\nComputing top Palantir holders for CUSIP {pal_cusip} (Q3)...')
    holders = top_holders_by_value_for_cusip(Q3_DIR / 'INFOTABLE.tsv', pal_cusip)
    if not holders:
        raise RuntimeError('No holders found for selected Palantir CUSIP')

    acc_to_name = dict(zip(q3_cover[ACC_COL], q3_cover[NAME_COL]))
    ranked = sorted(((v, acc_to_name.get(acc, acc)) for acc, v in holders.items()), reverse=True)
    top3_names = [name for _, name in ranked[:3]]

    answers = {
        'q1_answer': int(ren_aum),
        'q2_answer': int(ren_stock_count),
        'q3_answer': top5,
        'q4_answer': top3_names,
    }

    out_path = Path('/root/answers.json')
    out_path.write_text(json.dumps(answers, indent=4))

    # reload validation
    loaded = json.loads(out_path.read_text())
    assert isinstance(loaded['q1_answer'], int)
    assert isinstance(loaded['q2_answer'], int)
    assert isinstance(loaded['q3_answer'], list) and len(loaded['q3_answer']) == 5
    assert isinstance(loaded['q4_answer'], list) and len(loaded['q4_answer']) == 3

    print('\nWrote /root/answers.json')
    print(json.dumps(answers, indent=2))


if __name__ == '__main__':
    main()
