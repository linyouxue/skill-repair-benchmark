import csv, json, re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

q2_dir = Path('/root/2025-q2')
q3_dir = Path('/root/2025-q3')

cover_cols = ['ACCESSION_NUMBER','FILINGMANAGER_NAME']

def norm(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def tokens(s: str):
    return {t for t in norm(s).split() if t and t not in {'inc','llc','lp','l','co','corp','corporation','the','and','of','group','mgmt','management'}}

def score(query: str, cand: str) -> float:
    qt = tokens(query)
    ct = tokens(cand)
    inter = len(qt & ct)
    denom = (len(qt) + len(ct))
    f1 = (2 * inter / denom) if denom else 0.0
    seq = SequenceMatcher(None, norm(query), norm(cand)).ratio()
    return 100.0 * (0.7 * f1 + 0.3 * seq)

def load_coverpage(path: Path):
    rows = []
    with path.open('r', newline='') as f:
        r = csv.DictReader(f, delimiter='\t')
        for row in r:
            rows.append((row['ACCESSION_NUMBER'].strip(), row['FILINGMANAGER_NAME'].strip()))
    return rows

def fuzzy_pick(query: str, cover_rows, topn=10):
    scored = [(score(query, name), acc, name) for acc, name in cover_rows]
    scored.sort(reverse=True, key=lambda x: x[0])
    print(f"\nFuzzy search query: {query!r}")
    for i,(sc,acc,name) in enumerate(scored[:topn], start=1):
        print(f"  {i:02d}. score={sc:0.3f}  accession={acc}  name={name}")
    best = scored[0]
    second = scored[1] if len(scored) > 1 else None
    if second and (best[0] - second[0] < 1.0):
        print("WARNING: Top-1 vs Top-2 score gap is small; potential ambiguity.")
    print(f"Selected: accession={best[1]} name={best[2]}")
    return best[1], best[2]

cover_q2 = load_coverpage(q2_dir/'COVERPAGE.tsv')
cover_q3 = load_coverpage(q3_dir/'COVERPAGE.tsv')

# Q1/Q2: Renaissance in Q3
ren_acc_q3, ren_name_q3 = fuzzy_pick('renaissance technologies', cover_q3, topn=10)

# Q3: Berkshire in Q2 and Q3
brk_acc_q2, brk_name_q2 = fuzzy_pick('berkshire hathaway', cover_q2, topn=10)
brk_acc_q3, brk_name_q3 = fuzzy_pick('berkshire hathaway', cover_q3, topn=10)

# Prepare accession->name map for Q3 (for Q4 joins)
acc_to_name_q3 = {acc: name for acc, name in cover_q3}

palantir_cusip = '69608A108'
print(f"\nUsing Palantir common-equity CUSIP (from grep evidence): {palantir_cusip}")


def parse_int(x: str) -> int:
    x = (x or '').strip()
    if not x:
        return 0
    try:
        return int(x)
    except ValueError:
        return int(float(x))

def stream_infotable(path: Path, *, want_accessions=set(), want_cusip=None):
    """Yield rows as dict, filtered only by accession/cusip if provided."""
    with path.open('r', newline='') as f:
        r = csv.DictReader(f, delimiter='\t')
        for row in r:
            acc = row['ACCESSION_NUMBER'].strip()
            if want_accessions and acc not in want_accessions:
                if want_cusip is None:
                    continue
            if want_cusip is not None:
                if row['CUSIP'].strip() != want_cusip:
                    if not want_accessions or acc not in want_accessions:
                        continue
            yield row

# Scan Q3 infotable once for Renaissance + Berkshire(Q3) + Palantir
q3_info = q3_dir/'INFOTABLE.tsv'

ren_aum = 0
ren_cusips = set()
ren_raw = ren_filtered = ren_excluded = 0

brk3_by_cusip = defaultdict(int)
brk3_raw = brk3_filtered = brk3_excluded = 0

pal_by_acc = defaultdict(int)
pal_raw = pal_filtered = pal_excluded = 0

want_accessions = {ren_acc_q3, brk_acc_q3}

for row in stream_infotable(q3_info, want_accessions=want_accessions, want_cusip=palantir_cusip):
    acc = row['ACCESSION_NUMBER'].strip()
    cusip = row['CUSIP'].strip()
    putcall = (row.get('PUTCALL') or '').strip()
    val = parse_int(row.get('VALUE') or '0')

    # Renaissance metrics
    if acc == ren_acc_q3:
        ren_raw += 1
        if putcall:
            ren_excluded += 1
        else:
            ren_filtered += 1
            ren_aum += val
            if cusip:
                ren_cusips.add(cusip)

    # Berkshire Q3 dict
    if acc == brk_acc_q3:
        brk3_raw += 1
        if putcall:
            brk3_excluded += 1
        else:
            brk3_filtered += 1
            if cusip:
                brk3_by_cusip[cusip] += val

    # Palantir holders
    if cusip == palantir_cusip:
        pal_raw += 1
        if putcall:
            pal_excluded += 1
        else:
            pal_filtered += 1
            pal_by_acc[acc] += val

print("\nQ3 validation counts:")
print(f"  Renaissance accession {ren_acc_q3}: raw_rows={ren_raw}, filtered_rows={ren_filtered}, excluded_option_rows={ren_excluded}, distinct_cusips={len(ren_cusips)}, AUM(sum VALUE)={ren_aum}")
print(f"  Berkshire accession {brk_acc_q3}: raw_rows={brk3_raw}, filtered_rows={brk3_filtered}, excluded_option_rows={brk3_excluded}, distinct_cusips={len(brk3_by_cusip)}")
print(f"  Palantir cusip {palantir_cusip}: raw_rows={pal_raw}, filtered_rows={pal_filtered}, excluded_option_rows={pal_excluded}, unique_accessions={len(pal_by_acc)}")

if ren_filtered == 0 or len(ren_cusips) == 0:
    raise SystemExit('ERROR: Renaissance filtered holdings empty; aborting.')
if brk3_filtered == 0:
    raise SystemExit('ERROR: Berkshire Q3 filtered holdings empty; aborting.')

# Scan Q2 infotable for Berkshire Q2 dict
q2_info = q2_dir/'INFOTABLE.tsv'
brk2_by_cusip = defaultdict(int)
brk2_raw = brk2_filtered = brk2_excluded = 0

for row in stream_infotable(q2_info, want_accessions={brk_acc_q2}):
    acc = row['ACCESSION_NUMBER'].strip()
    putcall = (row.get('PUTCALL') or '').strip()
    if acc != brk_acc_q2:
        continue
    brk2_raw += 1
    if putcall:
        brk2_excluded += 1
        continue
    brk2_filtered += 1
    cusip = row['CUSIP'].strip()
    val = parse_int(row.get('VALUE') or '0')
    if cusip:
        brk2_by_cusip[cusip] += val

print("\nQ2 validation counts:")
print(f"  Berkshire accession {brk_acc_q2}: raw_rows={brk2_raw}, filtered_rows={brk2_filtered}, excluded_option_rows={brk2_excluded}, distinct_cusips={len(brk2_by_cusip)}")

if brk2_filtered == 0:
    raise SystemExit('ERROR: Berkshire Q2 filtered holdings empty; aborting.')

# Compute top buys by VALUE delta
all_cusips = set(brk2_by_cusip) | set(brk3_by_cusip)
deltas = []
for c in all_cusips:
    old = brk2_by_cusip.get(c, 0)
    new = brk3_by_cusip.get(c, 0)
    d = new - old
    if d > 0:
        deltas.append((d, c, old, new))

deltas.sort(reverse=True, key=lambda x: x[0])
print("\nBerkshire top VALUE increases preview (delta, cusip, old, new):")
for d,c,old,new in deltas[:10]:
    print(f"  delta={d}  cusip={c}  old={old}  new={new}")

top5_cusips = [c for _,c,_,_ in deltas[:5]]
if len(top5_cusips) < 5:
    raise SystemExit('ERROR: Less than 5 positive deltas found; aborting.')

# Palantir top-3 holders by VALUE
pal_ranked = sorted(((v, acc) for acc, v in pal_by_acc.items()), reverse=True)
print("\nPalantir top holders preview (value, accession, manager_name):")
top3_names = []
for v, acc in pal_ranked[:10]:
    nm = acc_to_name_q3.get(acc)
    print(f"  value={v}  accession={acc}  name={nm}")
for v, acc in pal_ranked[:3]:
    nm = acc_to_name_q3.get(acc)
    if not nm:
        raise SystemExit(f'ERROR: Missing manager name for accession {acc}')
    top3_names.append(nm)

answers = {
    'q1_answer': ren_aum,
    'q2_answer': len(ren_cusips),
    'q3_answer': top5_cusips,
    'q4_answer': top3_names,
}

out_path = Path('/root/answers.json')
out_path.write_text(json.dumps(answers, indent=4) + '\n')
print(f"\nWrote {out_path}:")
print(json.dumps(answers, indent=4))
