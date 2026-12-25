import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

Q2_DIR = Path('/root/2025-q2')
Q3_DIR = Path('/root/2025-q3')

COVER_COL_NAME = 'FILINGMANAGER_NAME'
ACC_COL = 'ACCESSION_NUMBER'
CITY_COL = 'FILINGMANAGER_CITY'
STATE_COL = 'FILINGMANAGER_STATEORCOUNTRY'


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


def fuzzy_best_accession(cover_df: pd.DataFrame, term: str, prefer_city=None, prefer_state=None, topk=12):
    term_n = norm(term)
    rows = []
    for i, r in cover_df[[ACC_COL, COVER_COL_NAME, CITY_COL, STATE_COL]].iterrows():
        name = r[COVER_COL_NAME]
        score = token_sort_ratio(term_n, name)
        # light boost for preferred location clues
        if prefer_city and norm(prefer_city) in norm(r[CITY_COL]):
            score += 0.03
        if prefer_state and norm(prefer_state) == norm(r[STATE_COL]):
            score += 0.02
        rows.append((score, r[ACC_COL], name, r[CITY_COL], r[STATE_COL]))

    rows.sort(reverse=True, key=lambda x: x[0])
    top = rows[:topk]
    best = top[0]
    # ambiguity check
    ambiguous = len(top) > 1 and (best[0] - top[1][0]) < 0.01
    return best, top, ambiguous


def read_cover(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, sep='\t', dtype=str, low_memory=False)


def read_summary(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep='\t', dtype=str, low_memory=False)
    return df


def summary_aum(summary_df: pd.DataFrame, accession: str) -> int:
    row = summary_df.loc[summary_df[ACC_COL] == accession]
    if row.empty:
        raise RuntimeError(f'No SUMMARYPAGE row for accession {accession}')
    if len(row) != 1:
        # pick first deterministically, but log
        row = row.iloc[[0]]
    v = row.iloc[0]['TABLEVALUETOTAL']
    # VALUE is in dollars (readme); TABLEVALUETOTAL is described as table value total.
    # Keep as integer in reported units.
    v = int(float(str(v).replace(',', '').strip()))
    return v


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


def value_by_cusip(infotable_path: Path, accession: str) -> dict:
    usecols = [ACC_COL, 'CUSIP', 'VALUE']
    out = {}
    chunksize = 500_000
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        sub = chunk[chunk[ACC_COL] == accession]
        if sub.empty:
            continue
        sub = sub.dropna(subset=['CUSIP', 'VALUE'])
        if sub.empty:
            continue
        # parse numeric value
        vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
        sub = sub.assign(_val=vals)
        sub = sub.dropna(subset=['_val'])
        if sub.empty:
            continue
        grp = sub.groupby('CUSIP', dropna=True)['_val'].sum()
        for cusip, v in grp.items():
            cusip = str(cusip).strip()
            if not cusip:
                continue
            out[cusip] = out.get(cusip, 0.0) + float(v)
    return out


def palantir_cusip_candidates(infotable_path: Path) -> pd.DataFrame:
    usecols = ['NAMEOFISSUER', 'TITLEOFCLASS', 'CUSIP', 'PUTCALL']
    rows = []
    chunksize = 500_000
    pat = re.compile(r'\bpalantir\b', re.IGNORECASE)
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        mask = chunk['NAMEOFISSUER'].fillna('').str.contains(pat)
        sub = chunk[mask].copy()
        if sub.empty:
            continue
        sub = sub.dropna(subset=['CUSIP'])
        if sub.empty:
            continue
        sub['CUSIP'] = sub['CUSIP'].astype(str).str.strip()
        sub['TITLEOFCLASS'] = sub['TITLEOFCLASS'].astype(str)
        sub['PUTCALL'] = sub['PUTCALL'].fillna('')
        rows.append(sub[['NAMEOFISSUER', 'TITLEOFCLASS', 'CUSIP', 'PUTCALL']])
    if not rows:
        return pd.DataFrame(columns=usecols)
    df = pd.concat(rows, ignore_index=True)
    # distinct
    return df.drop_duplicates()


def top_holders_by_value_for_cusip(infotable_path: Path, cusip: str) -> dict:
    usecols = [ACC_COL, 'CUSIP', 'VALUE', 'PUTCALL']
    chunksize = 500_000
    totals = {}
    cusip_n = cusip.strip()
    for chunk in pd.read_csv(infotable_path, sep='\t', dtype=str, usecols=usecols, chunksize=chunksize):
        sub = chunk[chunk['CUSIP'].astype(str).str.strip() == cusip_n]
        if sub.empty:
            continue
        # keep common stock rows (PUTCALL blank)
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


def main():
    # Load cover + summary
    q3_cover = read_cover(Q3_DIR / 'COVERPAGE.tsv')
    q3_summary = read_summary(Q3_DIR / 'SUMMARYPAGE.tsv')

    q2_cover = read_cover(Q2_DIR / 'COVERPAGE.tsv')
    q2_summary = read_summary(Q2_DIR / 'SUMMARYPAGE.tsv')

    # Q1/Q2: Renaissance
    ren_best, ren_top, ren_amb = fuzzy_best_accession(
        q3_cover,
        term='renaissance technologies',
        prefer_city='EAST SETAUKET',
        prefer_state='NY',
    )
    print('Renaissance top candidates (score, accession, name, city, state):')
    for r in ren_top[:8]:
        print(r)
    if ren_amb:
        raise RuntimeError('Ambiguous Renaissance match; need disambiguation')
    ren_acc = ren_best[1]

    # validate exists in summary
    ren_aum = summary_aum(q3_summary, ren_acc)

    ren_stock_count = distinct_cusip_count(Q3_DIR / 'INFOTABLE.tsv', ren_acc)

    # Q3: Berkshire top increases
    bh_q3_best, bh_q3_top, bh_q3_amb = fuzzy_best_accession(
        q3_cover,
        term='berkshire hathaway',
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q3 top candidates:')
    for r in bh_q3_top[:8]:
        print(r)
    if bh_q3_amb:
        # try to disambiguate by Omaha, NE strictly
        omaha = q3_cover[
            q3_cover[COVER_COL_NAME].fillna('').str.contains('BERKSHIRE', case=False, na=False)
            & q3_cover[CITY_COL].fillna('').str.contains('OMAHA', case=False, na=False)
        ]
        if len(omaha) == 1:
            bh_q3_acc = omaha.iloc[0][ACC_COL]
        else:
            raise RuntimeError('Ambiguous Berkshire Q3 match; need disambiguation')
    else:
        bh_q3_acc = bh_q3_best[1]

    # Q2 Berkshire
    bh_q2_best, bh_q2_top, bh_q2_amb = fuzzy_best_accession(
        q2_cover,
        term='berkshire hathaway',
        prefer_city='OMAHA',
        prefer_state='NE',
    )
    print('\nBerkshire Q2 top candidates:')
    for r in bh_q2_top[:8]:
        print(r)
    if bh_q2_amb:
        omaha = q2_cover[
            q2_cover[COVER_COL_NAME].fillna('').str.contains('BERKSHIRE', case=False, na=False)
            & q2_cover[CITY_COL].fillna('').str.contains('OMAHA', case=False, na=False)
        ]
        if len(omaha) == 1:
            bh_q2_acc = omaha.iloc[0][ACC_COL]
        else:
            raise RuntimeError('Ambiguous Berkshire Q2 match; need disambiguation')
    else:
        bh_q2_acc = bh_q2_best[1]

    # sanity: accession appears in summary
    _ = summary_aum(q3_summary, bh_q3_acc)
    _ = summary_aum(q2_summary, bh_q2_acc)

    bh_q2_vals = value_by_cusip(Q2_DIR / 'INFOTABLE.tsv', bh_q2_acc)
    bh_q3_vals = value_by_cusip(Q3_DIR / 'INFOTABLE.tsv', bh_q3_acc)

    # compute deltas
    all_cusips = set(bh_q2_vals) | set(bh_q3_vals)
    deltas = []
    for c in all_cusips:
        d = bh_q3_vals.get(c, 0.0) - bh_q2_vals.get(c, 0.0)
        if d > 0:
            deltas.append((d, c))
    deltas.sort(reverse=True)
    top5 = [c for _, c in deltas[:5]]

    # Q4: Palantir top holders
    pal_cand = palantir_cusip_candidates(Q3_DIR / 'INFOTABLE.tsv')
    if pal_cand.empty:
        raise RuntimeError('No Palantir candidates found in Q3 INFOTABLE')

    # prefer non-option rows with TITLE containing CL A / CLASS A / COM
    pal_cand2 = pal_cand[pal_cand['PUTCALL'].fillna('').astype(str).str.strip() == '']
    def cls_score(t: str) -> int:
        t = (t or '').upper()
        if 'CL A' in t or 'CLASS A' in t:
            return 3
        if 'COM' in t or 'COMMON' in t:
            return 2
        return 1

    pal_cand2 = pal_cand2.copy()
    pal_cand2['_score'] = pal_cand2['TITLEOFCLASS'].map(cls_score)
    # keep max score rows
    pal_cand2 = pal_cand2[pal_cand2['_score'] == pal_cand2['_score'].max()]

    cusips = sorted(set(pal_cand2['CUSIP'].astype(str).str.strip()))
    print('\nPalantir CUSIP candidates (filtered to non-option, preferred classes):')
    print(pal_cand2[['NAMEOFISSUER','TITLEOFCLASS','CUSIP','PUTCALL']].head(30).to_string(index=False))

    if len(cusips) != 1:
        raise RuntimeError(f'Ambiguous Palantir CUSIPs after filtering: {cusips[:10]}')
    pal_cusip = cusips[0]

    holders = top_holders_by_value_for_cusip(Q3_DIR / 'INFOTABLE.tsv', pal_cusip)
    if not holders:
        raise RuntimeError('No Palantir holders found after filtering')

    # map accession->name
    acc_to_name = dict(zip(q3_cover[ACC_COL], q3_cover[COVER_COL_NAME]))
    ranked = sorted(((v, acc_to_name.get(acc, acc)) for acc, v in holders.items()), reverse=True)
    top3_names = [name for _, name in ranked[:3]]

    answers = {
        'q1_answer': ren_aum,
        'q2_answer': ren_stock_count,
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

    print('\nWrote', out_path)
    print(json.dumps(answers, indent=2)[:2000])


if __name__ == '__main__':
    main()
