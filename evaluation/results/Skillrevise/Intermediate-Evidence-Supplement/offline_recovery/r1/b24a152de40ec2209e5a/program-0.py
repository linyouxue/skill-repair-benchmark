import pandas as pd
import numpy as np

def load_cover(q):
    return pd.read_csv(f'/root/{q}/COVERPAGE.tsv', sep='\t', dtype=str)

def load_info(q, usecols=None):
    if usecols is None:
        usecols=['ACCESSION_NUMBER','NAMEOFISSUER','TITLEOFCLASS','CUSIP','VALUE','SSHPRNAMT','PUTCALL']
    return pd.read_csv(f'/root/{q}/INFOTABLE.tsv', sep='\t', dtype=str, usecols=usecols)

def non_option(df):
    if 'PUTCALL' not in df.columns:
        return df
    pc = df['PUTCALL']
    mask = pc.isna() | (pc.astype(str).str.strip()=='')
    return df[mask]

def to_num(s):
    return pd.to_numeric(s, errors='coerce').fillna(0)

# Accessions (from fuzzy match + holdings validation)
rena_q3_acc='0001037389-25-000064'
berk_q2_acc='0000950123-25-008343'
berk_q3_acc='0001193125-25-282901'

# Q1/Q2: Renaissance Q3 AUM and number of stocks
info_q3 = load_info('2025-q3', usecols=['ACCESSION_NUMBER','CUSIP','VALUE','PUTCALL'])
raw_rena = info_q3[info_q3['ACCESSION_NUMBER']==rena_q3_acc]
flt_rena = non_option(raw_rena)
rena_aum = int(to_num(flt_rena['VALUE']).sum())
rena_stock_count = int(flt_rena['CUSIP'].dropna().astype(str).str.strip().replace('', np.nan).dropna().nunique())
print('Renaissance Q3 raw rows:', len(raw_rena), 'filtered:', len(flt_rena), 'distinct cusip:', rena_stock_count, 'aum:', rena_aum)

# Q3: Berkshire top buys by VALUE delta
info_q2 = load_info('2025-q2', usecols=['ACCESSION_NUMBER','CUSIP','VALUE','PUTCALL'])
raw_b2 = non_option(info_q2[info_q2['ACCESSION_NUMBER']==berk_q2_acc]).copy()
raw_b3 = non_option(info_q3[info_q3['ACCESSION_NUMBER']==berk_q3_acc]).copy()
raw_b2['VALUE']=to_num(raw_b2['VALUE'])
raw_b3['VALUE']=to_num(raw_b3['VALUE'])
agg2 = raw_b2.groupby('CUSIP', dropna=True)['VALUE'].sum()
agg3 = raw_b3.groupby('CUSIP', dropna=True)['VALUE'].sum()
joined = pd.DataFrame({'value_old': agg2, 'value_new': agg3}).fillna(0)
joined['delta']=joined['value_new']-joined['value_old']
top_buys = joined[joined['delta']>0].sort_values('delta', ascending=False).head(5)
print('\nBerkshire old cusips:', len(agg2), 'new cusips:', len(agg3), 'joined:', len(joined), 'positive:', int((joined['delta']>0).sum()))
print(top_buys)
q3_cusips = [str(c).upper() for c in top_buys.index.tolist()]

# Q4: Palantir top holders in Q3
info_q3_full = load_info('2025-q3', usecols=['ACCESSION_NUMBER','NAMEOFISSUER','CUSIP','VALUE','PUTCALL'])
info_q3_full = non_option(info_q3_full)
# search palantir in issuer name
mask = info_q3_full['NAMEOFISSUER'].fillna('').str.contains('palantir', case=False, regex=False)
pal = info_q3_full[mask].copy()
print('\nPalantir matched rows (non-option):', len(pal))
if len(pal)==0:
    raise SystemExit('No Palantir rows found in Q3 INFOTABLE.')
# identify cusip(s)
pal_cusips = pal['CUSIP'].dropna().astype(str).str.strip().unique().tolist()
print('Palantir CUSIP candidates:', pal_cusips[:20], 'count', len(pal_cusips))
# choose the most frequent cusip
cusip_counts = pal['CUSIP'].value_counts(dropna=True)
chosen_cusip = cusip_counts.index[0].strip().upper()
print('Chosen Palantir CUSIP:', chosen_cusip, 'rows:', int(cusip_counts.iloc[0]))

pal = pal[pal['CUSIP'].astype(str).str.strip().str.upper()==chosen_cusip].copy()
pal['VALUE']=to_num(pal['VALUE'])
holders = pal.groupby('ACCESSION_NUMBER', dropna=True)['VALUE'].sum().sort_values(ascending=False)

top3_acc = holders.head(3)
cover_q3 = load_cover('2025-q3')[['ACCESSION_NUMBER','FILINGMANAGER_NAME']]
acc_to_name = dict(zip(cover_q3['ACCESSION_NUMBER'], cover_q3['FILINGMANAGER_NAME']))
top3_names = [acc_to_name.get(acc, acc) for acc in top3_acc.index.tolist()]
print('\nTop3 Palantir holders (by value):')
for acc,val in top3_acc.items():
    print(acc, acc_to_name.get(acc,'<missing name>'), val)

# write answers.json
import json
out = {
    'q1_answer': rena_aum,
    'q2_answer': rena_stock_count,
    'q3_answer': q3_cusips,
    'q4_answer': top3_names,
}
with open('/root/answers.json','w') as f:
    json.dump(out,f,indent=4)
print('\nWrote /root/answers.json')
print(json.dumps(out, indent=4))
