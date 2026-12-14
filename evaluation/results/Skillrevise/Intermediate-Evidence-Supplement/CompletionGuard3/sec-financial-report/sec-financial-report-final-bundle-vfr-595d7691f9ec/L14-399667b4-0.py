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
    quarter_end: str | None = None,
    prefer_city: str | None = None,
    prefer_state: str | None = None,
    topk: int = 12,
):
    df = cover_df
    if quarter_end is not None:
        df = df[df[QTR_COL].fillna('') == quarter_end]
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


def summary_aum(summary_df: pd.DataFrame, accession: str) -> int:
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
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        sub = chunk[chunk[ACC_COL] == accession]
        if sub.empty:
            continue
        for c in sub['CUSIP'].dropna().astype(str):
            c = c.strip()
            if c:
                seen.add(c)
    return len(seen)


def value_by_cusip(infotable_path: Path, accession: str) -> dict[str, float]:
    usecols = [ACC_COL, 'CUSIP', 'VALUE']
    out: dict[str, float] = {}
    chunksize = 500_000
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        sub = chunk[chunk[ACC_COL] == accession]
        if sub.empty:
            continue
        sub = sub.dropna(subset=['CUSIP', 'VALUE'])
        if sub.empty:
            continue
        vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
        sub = sub.assign(_val=vals).dropna(subset=['_val'])
        if sub.empty:
            continue
        grp = sub.groupby('CUSIP', dropna=True)['_val'].sum()
        for cusip, v in grp.items():
            cusip = str(cusip).strip()
            if cusip:
                out[cusip] = out.get(cusip, 0.0) + float(v)
    return out


def palantir_cusip_candidates(infotable_path: Path) -> pd.DataFrame:
    usecols = ['NAMEOFISSUER', 'TITLEOFCLASS', 'CUSIP', 'PUTCALL']
    chunksize = 500_000
    pat = re.compile(r'\bpalantir\b', re.IGNORECASE)
    pieces = []
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        mask = chunk['NAMEOFISSUER'].fillna('').str.contains(pat)
        sub = chunk[mask]
        if sub.empty:
            continue
        sub = sub.dropna(subset=['CUSIP'])
        if sub.empty:
            continue
        sub = sub.copy()
        sub['CUSIP'] = sub['CUSIP'].astype(str).str.strip()
        sub['PUTCALL'] = sub['PUTCALL'].fillna('').astype(str).str.strip()
        pieces.append(sub)
    if not pieces:
        return pd.DataFrame(columns=usecols)
    df = pd.concat(pieces, ignore_index=True)
    return df[usecols].drop_duplicates()


def top_holders_by_value_for_cusip(infotable_path: Path, cusip: str) -> dict[str, float]:
    usecols = [ACC_COL, 'CUSIP', 'VALUE', 'PUTCALL']
    chunksize = 500_000
    totals: dict[str, float] = {}
    cusip_n = cusip.strip()
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        sub = chunk[chunk['CUSIP'].astype(str).str.strip() == cusip_n]
        if sub.empty:
            continue
        sub = sub[sub['PUTCALL'].fillna('').astype(str).str.strip() == '']
        if sub.empty:
            continue
        vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
        sub = sub.assign(_val=vals).dropna(subset=['_val'])
        if sub.empty:
            continue
        grp = sub.groupby(ACC_COL)['_val'].sum()
        for acc, v in grp.items():
            totals[acc] = totals.get(acc, 0.0) + float(v)
    return totals


def cls_score(x) -> int:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        t = ''
    else:
        t = str(x)
    t = t.upper()
    if 'CL A' in t or 'CLASS A' in t:
        return 3
    if 'COM' in t or 'COMMON' in t:
        return 2
    return 1


def main():
    q3_cover = read_tsv(Q3_DIR / 'COVERPAGE.tsv')
    q3_summary = read_tsv(Q3_DIR / 'SUMMARYPAGE.tsv')

    q2_cover = read_tsv(Q2_DIR / 'COVERPAGE.tsv')
    q2_summary = read_tsv(Q2_DIR / 'SUMMARYPAGE.tsv')

    ren_best, ren_top, ren_amb = fuzzy_best_accession(
        q3_cover,
        term='renaissance technologies',
        quarter_end=Q3_QTR_END,
        prefer_city='NEW YORK',
        prefer_state='NY',
    )
    print('Renaissance top candidates (score, accession, name, city, state):')
    for r in ren_top[:6]:
        print(r)
    if ren_amb:
        raise RuntimeError('Ambiguous Renaissance match; need disambiguation')
    ren_acc = ren_best[1]
    ren_aum = summary_aum(q3_summary, ren_acc)
    ren_stock_count = distinct_cusip_count(Q3_DIR / 'INFOTABLE.tsv', ren_acc)

    bh_q3_best, bh_q3_top, bh_q3_amb = fuzzy_best_accession(
        q3_cover,
        term='berkshire hathaway',
        quarter_end=Q3_QTR_END,
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q3 top candidates:')
    for r in bh_q3_top[:6]:
        print(r)
    if bh_q3_amb:
        raise RuntimeError('Ambiguous Berkshire Q3 match; need disambiguation')
    bh_q3_acc = bh_q3_best[1]

    bh_q2_best, bh_q2_top, bh_q2_amb = fuzzy_best_accession(
        q2_cover,
        term='berkshire hathaway',
        quarter_end=Q2_QTR_END,
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q2 top candidates (30-JUN-2025):')
    for r in bh_q2_top[:6]:
        print(r)
    if bh_q2_amb:
        raise RuntimeError('Ambiguous Berkshire Q2 match; need disambiguation')
    bh_q2_acc = bh_q2_best[1]

    _ = summary_aum(q3_summary, bh_q3_acc)
    _ = summary_aum(q2_summary, bh_q2_acc)

    bh_q2_vals = value_by_cusip(Q2_DIR / 'INFOTABLE.tsv', bh_q2_acc)
    bh_q3_vals = value_by_cusip(Q3_DIR / 'INFOTABLE.tsv', bh_q3_acc)

    deltas = []
    for c in set(bh_q2_vals) | set(bh_q3_vals):
        d = bh_q3_vals.get(c, 0.0) - bh_q2_vals.get(c, 0.0)
        if d > 0:
            deltas.append((d, c))
    deltas.sort(reverse=True)
    top5 = [c for _, c in deltas[:5]]
    if len(top5) < 5:
        raise RuntimeError(f'Only found {len(top5)} increased positions')

    pal_cand = palantir_cusip_candidates(Q3_DIR / 'INFOTABLE.tsv')
    if pal_cand.empty:
        raise RuntimeError('No Palantir candidates found in Q3 INFOTABLE')

    pal = pal_cand[pal_cand['PUTCALL'].fillna('').astype(str).str.strip() == ''].copy()
    pal['_score'] = pal['TITLEOFCLASS'].map(cls_score)
    pal = pal[pal['_score'] == pal['_score'].max()]

    cusips = sorted(set(pal['CUSIP'].astype(str).str.strip()))
    print('\nPalantir CUSIP candidates (filtered):')
    print(pal[['NAMEOFISSUER','TITLEOFCLASS','CUSIP','PUTCALL']].head(30).to_string(index=False))
    if len(cusips) != 1:
        raise RuntimeError(f'Ambiguous Palantir CUSIPs after filtering: {cusips}')
    pal_cusip = cusips[0]

    holders = top_holders_by_value_for_cusip(Q3_DIR / 'INFOTABLE.tsv', pal_cusip)
    if not holders:
        raise RuntimeError('No Palantir holders found after filtering')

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

    loaded = json.loads(out_path.read_text())
    assert isinstance(loaded['q1_answer'], int)
    assert isinstance(loaded['q2_answer'], int)
    assert isinstance(loaded['q3_answer'], list) and len(loaded['q3_answer']) == 5
    assert isinstance(loaded['q4_answer'], list) and len(loaded['q4_answer']) == 3

    print('\nWrote', out_path)
    print(json.dumps(answers, indent=2)[:2000])


if __name__ == '__main__':
    main()
