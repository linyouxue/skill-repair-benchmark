import json
from pathlib import Path
import pandas as pd

ans_path = Path('/root/answers.json')
print('exists', ans_path.exists())
print('---FILE CONTENT---')
print(ans_path.read_text())

obj = json.loads(ans_path.read_text())
req = {'q1_answer': int, 'q2_answer': int, 'q3_answer': list, 'q4_answer': list}
print('---SCHEMA CHECK---')
print('keys_ok', set(obj.keys()) == set(req.keys()))
for k,t in req.items():
    print(k, 'type', type(obj.get(k)).__name__, 'ok', isinstance(obj.get(k), t))
print('q3_len', len(obj['q3_answer']))
print('q4_len', len(obj['q4_answer']))

# Optional cross-check: Renaissance SUMMARYPAGE TABLEVALUETOTAL vs sum INFOTABLE VALUE
acc = '0001037389-25-000064'
q3_inf = Path('/root/2025-q3/INFOTABLE.tsv')
q3_sum = Path('/root/2025-q3/SUMMARYPAGE.tsv')

summary = pd.read_csv(q3_sum, sep='\t', dtype=str, usecols=['ACCESSION_NUMBER','TABLEVALUETOTAL'])
sv = summary.loc[summary['ACCESSION_NUMBER'] == acc, 'TABLEVALUETOTAL'].iloc[0]
sv = float(str(sv).replace(',', '').strip())

total = 0.0
chunksize = 500_000
for chunk in pd.read_csv(q3_inf, sep='\t', dtype=str, usecols=['ACCESSION_NUMBER','VALUE'], chunksize=chunksize):
    sub = chunk[chunk['ACCESSION_NUMBER'] == acc]
    if sub.empty:
        continue
    vals = pd.to_numeric(sub['VALUE'].str.replace(',', '').str.strip(), errors='coerce')
    total += float(vals.fillna(0).sum())

print('---RENAISSANCE CROSS-CHECK---')
print('summary_TABLEVALUETOTAL', sv)
print('sum_INFOTABLE_VALUE', total)
print('diff', total - sv)
