import csv, json
from collections import defaultdict
from pathlib import Path

def parse_int(x: str) -> int:
    x = (x or '').strip()
    if not x:
        return 0
    try:
        return int(x)
    except ValueError:
        return int(float(x))

def load_cusip_values(path: Path, accession: str):
    by_cusip = defaultdict(int)
    raw = flt = ex = 0
    with path.open('r', newline='') as f:
        r = csv.DictReader(f, delimiter='\t')
        for row in r:
            if row['ACCESSION_NUMBER'].strip() != accession:
                continue
            raw += 1
            putcall = (row.get('PUTCALL') or '').strip()
            if putcall:
                ex += 1
                continue
            flt += 1
            cusip = row['CUSIP'].strip()
            by_cusip[cusip] += parse_int(row.get('VALUE') or '0')
    return by_cusip, raw, flt, ex

q2_acc = '0000950123-25-008343'
q3_acc = '0001193125-25-282901'
q2_by, q2_raw, q2_flt, q2_ex = load_cusip_values(Path('/root/2025-q2/INFOTABLE.tsv'), q2_acc)
q3_by, q3_raw, q3_flt, q3_ex = load_cusip_values(Path('/root/2025-q3/INFOTABLE.tsv'), q3_acc)

print('Using accessions:')
print('  Q2:', q2_acc, 'raw', q2_raw, 'filtered', q2_flt, 'excluded', q2_ex, 'distinct_cusips', len(q2_by))
print('  Q3:', q3_acc, 'raw', q3_raw, 'filtered', q3_flt, 'excluded', q3_ex, 'distinct_cusips', len(q3_by))

all_cusips = set(q2_by) | set(q3_by)
deltas = []
for c in all_cusips:
    old = q2_by.get(c, 0)
    new = q3_by.get(c, 0)
    d = new - old
    if d > 0:
        deltas.append((d, c, old, new))
deltas.sort(reverse=True, key=lambda x: x[0])

print('\nTop increases preview (delta, cusip, old, new):')
for d,c,old,new in deltas[:10]:
    print(' ', d, c, old, new)

top5 = [c for _,c,_,_ in deltas[:5]]
if len(top5) < 5:
    raise SystemExit('Less than 5 positive deltas found')

answers_path = Path('/root/answers.json')
answers = json.loads(answers_path.read_text())
answers['q3_answer'] = top5
answers_path.write_text(json.dumps(answers, indent=4) + '\n')
print('\nUpdated /root/answers.json q3_answer:')
print(json.dumps(answers, indent=4))
