import json
from collections import defaultdict
import pandas as pd

Q2_DIR = '/root/2025-q2'
Q3_DIR = '/root/2025-q3'

REN_Q3_ACC = '0001037389-25-000064'  # RENAISSANCE TECHNOLOGIES LLC
BRK_Q2_ACC = '0000950123-25-008343'  # Berkshire Hathaway Inc (non-amendment)
BRK_Q3_ACC = '0001193125-25-282901'  # Berkshire Hathaway Inc
PAL_CUSIP = '69608A108'

USECOLS = ['ACCESSION_NUMBER','CUSIP','VALUE','SSHPRNAMTTYPE','PUTCALL']
DTYPE = {
    'ACCESSION_NUMBER': 'string',
    'CUSIP': 'string',
    'SSHPRNAMTTYPE': 'string',
    'PUTCALL': 'string',
    'VALUE': 'int64',
}

STOCK_FILTER = lambda df: (df['SSHPRNAMTTYPE'] == 'SH') & (df['PUTCALL'] == '')


def process_q3_infotable(path):
    ren_aum = 0
    ren_stock_cusips = set()
    brk_by_cusip = defaultdict(int)
    pal_by_acc = defaultdict(int)

    for chunk in pd.read_csv(
        path,
        sep='\t',
        usecols=USECOLS,
        dtype=DTYPE,
        chunksize=1_000_000,
        na_filter=False,
        low_memory=True,
    ):
        acc = chunk['ACCESSION_NUMBER']

        mask_ren = acc.eq(REN_Q3_ACC)
        if mask_ren.any():
            ren_aum += int(chunk.loc[mask_ren, 'VALUE'].sum())
            mask_ren_stock = mask_ren & STOCK_FILTER(chunk)
            if mask_ren_stock.any():
                ren_stock_cusips.update(chunk.loc[mask_ren_stock, 'CUSIP'].astype(str).tolist())

        mask_brk_stock = acc.eq(BRK_Q3_ACC) & STOCK_FILTER(chunk)
        if mask_brk_stock.any():
            g = chunk.loc[mask_brk_stock].groupby('CUSIP', sort=False)['VALUE'].sum()
            for cusip, val in g.items():
                brk_by_cusip[str(cusip)] += int(val)

        mask_pal = chunk['CUSIP'].eq(PAL_CUSIP) & STOCK_FILTER(chunk)
        if mask_pal.any():
            g = chunk.loc[mask_pal].groupby('ACCESSION_NUMBER', sort=False)['VALUE'].sum()
            for a, val in g.items():
                pal_by_acc[str(a)] += int(val)

    ren_stock_cusips.discard('<NA>')
    ren_stock_cusips.discard('nan')
    ren_stock_cusips.discard('')

    return ren_aum, ren_stock_cusips, brk_by_cusip, pal_by_acc


def process_berkshire_q2(path):
    brk_by_cusip = defaultdict(int)
    for chunk in pd.read_csv(
        path,
        sep='\t',
        usecols=USECOLS,
        dtype=DTYPE,
        chunksize=1_000_000,
        na_filter=False,
        low_memory=True,
    ):
        mask = chunk['ACCESSION_NUMBER'].eq(BRK_Q2_ACC) & STOCK_FILTER(chunk)
        if not mask.any():
            continue
        g = chunk.loc[mask].groupby('CUSIP', sort=False)['VALUE'].sum()
        for cusip, val in g.items():
            brk_by_cusip[str(cusip)] += int(val)
    return brk_by_cusip


print('Scanning Q3 INFOTABLE...')
ren_aum, ren_stock_cusips, brk_q3, pal_by_acc = process_q3_infotable(f'{Q3_DIR}/INFOTABLE.tsv')
print('Scanning Q2 INFOTABLE for Berkshire...')
brk_q2 = process_berkshire_q2(f'{Q2_DIR}/INFOTABLE.tsv')

# Q3: top 5 increased investment by Berkshire (value increase)
diffs = []
for cusip in set(brk_q3) | set(brk_q2):
    change = brk_q3.get(cusip, 0) - brk_q2.get(cusip, 0)
    if change > 0:
        diffs.append((change, cusip))
diffs.sort(reverse=True)
q3_top5 = [cusip for _, cusip in diffs[:5]]

# Q4: top 3 fund manager names holding Palantir by value
cp_q3 = pd.read_csv(f'{Q3_DIR}/COVERPAGE.tsv', sep='\t', dtype=str)
acc_to_name = dict(zip(cp_q3['ACCESSION_NUMBER'], cp_q3['FILINGMANAGER_NAME']))

pal_ranked = sorted(pal_by_acc.items(), key=lambda kv: kv[1], reverse=True)
q4_top3_names = []
for acc, _val in pal_ranked:
    name = acc_to_name.get(acc)
    if name and name not in q4_top3_names:
        q4_top3_names.append(name)
    if len(q4_top3_names) == 3:
        break

answers = {
    'q1_answer': int(ren_aum),
    'q2_answer': int(len(ren_stock_cusips)),
    'q3_answer': q3_top5,
    'q4_answer': q4_top3_names,
}

out_path = '/root/answers.json'
with open(out_path, 'w') as f:
    json.dump(answers, f, indent=4)

# verify
with open(out_path, 'r') as f:
    loaded = json.load(f)
assert set(loaded.keys()) == {'q1_answer','q2_answer','q3_answer','q4_answer'}
print('Wrote', out_path)
print(json.dumps(loaded, indent=2)[:2000])
