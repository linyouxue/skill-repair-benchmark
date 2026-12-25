import json
from difflib import SequenceMatcher
import pandas as pd

def best_fund_match(cover_df, query, topn=5):
    q = query.lower().strip()
    names = cover_df['FILINGMANAGER_NAME'].fillna('')
    scores = names.map(lambda s: SequenceMatcher(None, q, str(s).lower()).ratio() * 100)
    tmp = cover_df[['ACCESSION_NUMBER','FILINGMANAGER_NAME']].copy()
    tmp['score'] = scores
    tmp = tmp.sort_values('score', ascending=False)
    return tmp.head(topn)

def get_accession_for_fund(quarter_path, query):
    cover = pd.read_csv(f'{quarter_path}/COVERPAGE.tsv', sep='\t', dtype=str)
    top = best_fund_match(cover, query, topn=10)
    best = top.iloc[0]
    return best['ACCESSION_NUMBER'], best['FILINGMANAGER_NAME'], float(best['score']), top

# --- Q1/Q2: Renaissance in Q3 ---
ren_acc_q3, ren_name_q3, ren_score_q3, ren_top = get_accession_for_fund('/root/2025-q3', 'renaissance technologies')
summary_q3 = pd.read_csv('/root/2025-q3/SUMMARYPAGE.tsv', sep='\t', dtype=str)
ren_summary = summary_q3[summary_q3['ACCESSION_NUMBER'] == ren_acc_q3]
if ren_summary.empty:
    raise RuntimeError('Renaissance accession not found in SUMMARYPAGE')
ren_aum = int(float(ren_summary.iloc[0]['TABLEVALUETOTAL']))
ren_num_stocks = int(float(ren_summary.iloc[0]['TABLEENTRYTOTAL']))

# --- Q3: Berkshire increase vs Q2 ---
brk_acc_q3, brk_name_q3, brk_score_q3, _ = get_accession_for_fund('/root/2025-q3', 'berkshire hathaway')
brk_acc_q2, brk_name_q2, brk_score_q2, _ = get_accession_for_fund('/root/2025-q2', 'berkshire hathaway')

usecols = ['ACCESSION_NUMBER','CUSIP','VALUE','PUTCALL']
dtypes = {c: 'string' for c in usecols}

def load_holdings_value_by_cusip(path, acc):
    df = pd.read_csv(f'{path}/INFOTABLE.tsv', sep='\t', usecols=usecols, dtype=dtypes)
    df = df[df['ACCESSION_NUMBER'] == acc]
    # keep non-option positions
    df = df[df['PUTCALL'].isna() | (df['PUTCALL'].astype(str).str.strip()=='')]
    df['CUSIP'] = df['CUSIP'].astype(str).str.upper().str.strip()
    df['VALUE'] = pd.to_numeric(df['VALUE'], errors='coerce').fillna(0)
    return df.groupby('CUSIP', as_index=False)['VALUE'].sum()

brk_q3 = load_holdings_value_by_cusip('/root/2025-q3', brk_acc_q3)
brk_q2 = load_holdings_value_by_cusip('/root/2025-q2', brk_acc_q2)
merged = brk_q3.merge(brk_q2, on='CUSIP', how='outer', suffixes=('_q3','_q2')).fillna(0)
merged['increase'] = merged['VALUE_q3'] - merged['VALUE_q2']
merged = merged[merged['increase'] > 0].sort_values('increase', ascending=False)
top5_cusips = merged['CUSIP'].head(5).tolist()

# --- Q4: Top-3 Palantir holders in Q3 by value ---
q3_info_cols = ['ACCESSION_NUMBER','NAMEOFISSUER','CUSIP','VALUE','PUTCALL']
q3_info = pd.read_csv('/root/2025-q3/INFOTABLE.tsv', sep='\t', usecols=q3_info_cols, dtype='string')
# Find palantir cusips observed
pal_rows = q3_info[q3_info['NAMEOFISSUER'].fillna('').str.contains('palantir', case=False, regex=False)]
# Keep common equity only
pal_rows = pal_rows[pal_rows['PUTCALL'].isna() | (pal_rows['PUTCALL'].astype(str).str.strip()=='')]
pal_rows['CUSIP'] = pal_rows['CUSIP'].astype(str).str.upper().str.strip()
pal_cusip_counts = pal_rows['CUSIP'].value_counts()
if pal_cusip_counts.empty:
    raise RuntimeError('No Palantir rows found in Q3 INFOTABLE')
# choose most frequent cusip
pal_cusip = pal_cusip_counts.index[0]

pal_rows = pal_rows[pal_rows['CUSIP'] == pal_cusip].copy()
pal_rows['VALUE'] = pd.to_numeric(pal_rows['VALUE'], errors='coerce').fillna(0)
# join to manager names
cover_q3 = pd.read_csv('/root/2025-q3/COVERPAGE.tsv', sep='\t', dtype='string', usecols=['ACCESSION_NUMBER','FILINGMANAGER_NAME'])
pal_join = pal_rows.merge(cover_q3, on='ACCESSION_NUMBER', how='left')
top3_mgr = (pal_join.groupby('FILINGMANAGER_NAME', as_index=False)['VALUE'].sum()
            .sort_values('VALUE', ascending=False)
            .head(3)['FILINGMANAGER_NAME'].tolist())

answers = {
    'q1_answer': ren_aum,
    'q2_answer': ren_num_stocks,
    'q3_answer': top5_cusips,
    'q4_answer': top3_mgr,
}

with open('/root/answers.json','w') as f:
    json.dump(answers, f, indent=4)

print('Renaissance best match:', ren_name_q3, 'score', ren_score_q3, 'acc', ren_acc_q3)
print('Renaissance AUM (TABLEVALUETOTAL):', ren_aum)
print('Renaissance TABLEENTRYTOTAL:', ren_num_stocks)
print('Berkshire q3 match:', brk_name_q3, 'score', brk_score_q3, 'acc', brk_acc_q3)
print('Berkshire q2 match:', brk_name_q2, 'score', brk_score_q2, 'acc', brk_acc_q2)
print('Top5 increases:', top5_cusips)
print('Selected Palantir CUSIP:', pal_cusip)
print('Top3 Palantir managers:', top3_mgr)
print('Wrote /root/answers.json')
