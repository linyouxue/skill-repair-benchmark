import openpyxl
from decimal import Decimal, ROUND_HALF_UP

INP='/root/nasa_budget_incomplete.xlsx'
OUT='/root/nasa_budget_recovered.xlsx'

wb=openpyxl.load_workbook(INP, data_only=False)

# Values computed from cross-sheet constraints
fills = {
    ('Budget by Directorate','K5'): 19285,
    ('Budget by Directorate','F8'): 4639,
    ('Budget by Directorate','B9'): 7139,
    ('Budget by Directorate','E10'): 6555,
    ('Budget by Directorate','K10'): 23285,
    ('Budget by Directorate','C12'): 936,

    ('YoY Changes (%)','D7'): 21.97,
    ('YoY Changes (%)','B9'): 2.27,
    ('YoY Changes (%)','F9'): -0.08,

    ('Directorate Shares (%)','F5'): 26.08,
    ('Directorate Shares (%)','B10'): 31.35,

    ('Growth Analysis','E4'): 8.58,
    ('Growth Analysis','E5'): 5047,
    ('Growth Analysis','B7'): 1534,
    ('Growth Analysis','B8'): 7610.3,
}

# Sanity check all targets currently contain ???
for (s, addr), v in fills.items():
    ws=wb[s]
    cur=ws[addr].value
    if not (isinstance(cur,str) and '???' in cur):
        raise SystemExit(f"Expected ??? at {s}!{addr}, found {cur!r}")
    ws[addr].value = v

wb.save(OUT)
print('Saved', OUT)

# Verify no ??? remain
wb2=openpyxl.load_workbook(OUT, data_only=False)
missing=[]
for sname in wb2.sheetnames:
    ws=wb2[sname]
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value,str) and '???' in cell.value:
                missing.append((sname,cell.coordinate,cell.value))
print('Remaining missing', len(missing))
if missing:
    print(missing)

