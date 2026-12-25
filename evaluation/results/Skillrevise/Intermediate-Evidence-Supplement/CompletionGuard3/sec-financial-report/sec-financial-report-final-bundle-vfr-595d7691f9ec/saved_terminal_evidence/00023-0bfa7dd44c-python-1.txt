import pandas as pd
from pathlib import Path

acc = '0001037389-25-000064'
q3_inf = Path('/root/2025-q3/INFOTABLE.tsv')
q3_sum = Path('/root/2025-q3/SUMMARYPAGE.tsv')

summary = pd.read_csv(q3_sum, sep='\t', dtype=str, usecols=['ACCESSION_NUMBER','TABLEVALUETOTAL'])
sv = summary.loc[summary['ACCESSION_NUMBER'] == acc, 'TABLEVALUETOTAL'].iloc[0]
sv = float(str(sv).replace(',', '').strip())

chunksize = 500_000
total = 0.0
for chunk in pd.read_csv(q3_inf, sep='\t', dtype=str, usecols=['ACCESSION_NUMBER','VALUE'], chunksize=chunksize):
    sub = chunk[chunk['ACCESSION_NUMBER'] == acc]
    if sub.empty:
        continue
    vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
    total += float(vals.fillna(0).sum())

print('summary_TABLEVALUETOTAL', sv)
print('sum_INFOTABLE_VALUE', total)
print('diff', total - sv)
