import json
from collections import defaultdict

import pandas as pd
from rapidfuzz import process, fuzz

Q2_DIR='/root/2025-q2'
Q3_DIR='/root/2025-q3'

EQUITY_TITLES={
    'COM','COM NEW','COMMON STOCK','ORD SHS','ORD','ORDINARY SHARES',
    'SHS','SHS NEW','CL A','CL B','CL C','CL A NEW','CAP STK CL A',
    'COM CL A','COM CL C','COM SHS','CLASS A COM','CL A COM','SHS CL A',
    'SPONSORED ADR','SPONSORED ADR NEW','SPONSORED ADS','SPON ADS','SPON ADR',
    'ADS','ADR','SPONSORED ADS NEW','STOCK'
}


def best_fund_match(quarter_dir, search_term, topk=10):
    cp=pd.read_csv(f'{quarter_dir}/COVERPAGE.tsv', sep='\t', dtype=str)
    names=cp['FILINGMANAGER_NAME'].fillna('')
    results=process.extract(
        search_term,
        names.tolist(),
        scorer=fuzz.token_set_ratio,
        processor=lambda s: str(s).lower(),
        limit=topk,
    )
    out=[]
    for match, score, idx in results:
        row=cp.iloc[idx]
        out.append({
            'score': float(score),
            'accession_number': row['ACCESSION_NUMBER'],
            'filingmanager_name': row['FILINGMANAGER_NAME'],
            'is_amendment': row.get('ISAMENDMENT'),
        })
    return out


def pick_accession_for_manager(matches, manager_exact_substr):
    # Prefer exact manager name match, then prefer non-amendment.
    manager_exact_substr = manager_exact_substr.lower()
    preferred=[m for m in matches if manager_exact_substr in str(m['filingmanager_name']).lower()]
    if not preferred:
        preferred = matches
    for m in preferred:
        if str(m.get('is_amendment')).upper() == 'N':
            return m['accession_number']
    return preferred[0]['accession_number']


def fund_aum_and_stock_rows(info_path, accession):
    aum=0.0
    stock_rows=0
    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        usecols=['ACCESSION_NUMBER','VALUE','TITLEOFCLASS','PUTCALL'],
        dtype={'ACCESSION_NUMBER':str,'TITLEOFCLASS':str,'PUTCALL':str},
        chunksize=500_000,
    ):
        sub=chunk[chunk['ACCESSION_NUMBER']==accession]
        if sub.empty:
            continue
        aum += float(pd.to_numeric(sub['VALUE'], errors='coerce').fillna(0).sum())
        sub_noopt=sub[sub['PUTCALL'].isna()]
        stock_rows += int(sub_noopt['TITLEOFCLASS'].fillna('').isin(EQUITY_TITLES).sum())
    return int(round(aum)), int(stock_rows)


def fund_value_by_cusip(info_path, accession):
    agg=defaultdict(float)
    for chunk in pd.read_csv(
        info_path,
        sep='\t',
        usecols=['ACCESSION_NUMBER','CUSIP','VALUE','TITLEOFCLASS','PUTCALL'],
        dtype={'ACCESSION_NUMBER':str,'CUSIP':str,'TITLEOFCLASS':str,'PUTCALL':str},
        chunksize=500_000,
    ):
        sub=chunk[chunk['ACCESSION_NUMBER']==accession]
        if sub.empty:
            continue
        sub=sub[sub['PUTCALL'].isna()]
        sub=sub[sub['TITLEOFCLASS'].fillna('').isin(EQUITY_TITLES)]
        if sub.empty:
            continue
        vals=pd.to_numeric(sub['VALUE'], errors='coerce').fillna(0)
        for cusip,val in zip(sub['CUSIP'].fillna('').astype(str), vals):
            if cusip:
                agg[cusip]+=float(val)
    return agg

# Q1/Q2: Renaissance in Q3
ren_matches=best_fund_match(Q3_DIR, 'renaissance technologies', topk=10)
ren_acc=pick_accession_for_manager(ren_matches, 'Renaissance Technologies')
ren_aum, ren_stock_rows = fund_aum_and_stock_rows(f'{Q3_DIR}/INFOTABLE.tsv', ren_acc)

# Q3: Berkshire Hathaway Inc (Buffett)
brk_q2_matches=best_fund_match(Q2_DIR, 'berkshire hathaway', topk=10)
brk_q3_matches=best_fund_match(Q3_DIR, 'berkshire hathaway', topk=10)
brk_acc_q2=pick_accession_for_manager(brk_q2_matches, 'Berkshire Hathaway Inc')
brk_acc_q3=pick_accession_for_manager(brk_q3_matches, 'Berkshire Hathaway Inc')

brk_q2=fund_value_by_cusip(f'{Q2_DIR}/INFOTABLE.tsv', brk_acc_q2)
brk_q3=fund_value_by_cusip(f'{Q3_DIR}/INFOTABLE.tsv', brk_acc_q3)

changes=[]
for c in set(brk_q2)|set(brk_q3):
    ch=brk_q3.get(c,0.0) - brk_q2.get(c,0.0)
    if ch>0:
        changes.append((c,ch))
changes.sort(key=lambda x: x[1], reverse=True)
q3_top5=[c for c,_ in changes[:5]]

# Q4: Palantir holders in Q3
pal_cusips=set()
for chunk in pd.read_csv(
    f'{Q3_DIR}/INFOTABLE.tsv',
    sep='\t',
    usecols=['NAMEOFISSUER','CUSIP','PUTCALL'],
    dtype=str,
    chunksize=500_000,
):
    sub=chunk[chunk['NAMEOFISSUER'].fillna('').str.contains('palantir', case=False, na=False)]
    if sub.empty:
        continue
    sub=sub[sub['PUTCALL'].isna()]
    pal_cusips.update([c.upper() for c in sub['CUSIP'].dropna().astype(str)])

pal_cusip = '69608A108' if '69608A108' in pal_cusips else (sorted(pal_cusips)[0] if pal_cusips else None)

val_by_acc=defaultdict(float)
for chunk in pd.read_csv(
    f'{Q3_DIR}/INFOTABLE.tsv',
    sep='\t',
    usecols=['ACCESSION_NUMBER','CUSIP','VALUE','PUTCALL'],
    dtype={'ACCESSION_NUMBER':str,'CUSIP':str,'PUTCALL':str},
    chunksize=500_000,
):
    sub=chunk[(chunk['CUSIP'].fillna('').str.upper()==pal_cusip) & (chunk['PUTCALL'].isna())]
    if sub.empty:
        continue
    vals=pd.to_numeric(sub['VALUE'], errors='coerce').fillna(0)
    for acc,val in zip(sub['ACCESSION_NUMBER'].astype(str), vals):
        val_by_acc[acc]+=float(val)

cp=pd.read_csv(f'{Q3_DIR}/COVERPAGE.tsv', sep='\t', dtype=str, usecols=['ACCESSION_NUMBER','FILINGMANAGER_NAME'])
acc_to_name=dict(zip(cp['ACCESSION_NUMBER'], cp['FILINGMANAGER_NAME']))
ranked=sorted(val_by_acc.items(), key=lambda x: x[1], reverse=True)
q4_top3=[acc_to_name.get(acc, acc) for acc,_ in ranked[:3]]

answers={
    'q1_answer': ren_aum,
    'q2_answer': ren_stock_rows,
    'q3_answer': q3_top5,
    'q4_answer': q4_top3,
}

with open('/root/answers.json','w') as f:
    json.dump(answers, f, indent=4)

print('Selected Renaissance accession:', ren_acc)
print('Selected Berkshire accession Q2:', brk_acc_q2)
print('Selected Berkshire accession Q3:', brk_acc_q3)
print('Palantir CUSIP:', pal_cusip)
print('answers:', json.dumps(answers, indent=2))
