from openpyxl import load_workbook

orig = load_workbook('nasa_budget_incomplete.xlsx')
wb = load_workbook('nasa_budget_recovered.xlsx')

placeholders = [
    ('Budget by Directorate', 'K5'),  ('Budget by Directorate', 'F8'),
    ('Budget by Directorate', 'B9'),  ('Budget by Directorate', 'E10'),
    ('Budget by Directorate', 'K10'), ('Budget by Directorate', 'C12'),
    ('YoY Changes (%)', 'D7'), ('YoY Changes (%)', 'B9'), ('YoY Changes (%)', 'F9'),
    ('Directorate Shares (%)', 'F5'), ('Directorate Shares (%)', 'B10'),
    ('Growth Analysis', 'E4'), ('Growth Analysis', 'E5'),
    ('Growth Analysis', 'B7'), ('Growth Analysis', 'B8'),
]

leftover = []
for sn in wb.sheetnames:
    for row in wb[sn].iter_rows():
        for c in row:
            if c.value == '???':
                leftover.append(f"{sn}!{c.coordinate}")
print(f"Remaining '???' cells: {leftover}")

s1o = orig['Budget by Directorate']
s2o = orig['YoY Changes (%)']

exp = {}
exp[('Budget by Directorate','K5')]  = sum(s1o.cell(5,c).value for c in range(2,11))
exp[('Budget by Directorate','F8')]  = s1o['K8'].value - sum(s1o.cell(8,c).value for c in range(2,11) if c!=6)
exp[('Budget by Directorate','B9')]  = s1o['K9'].value - sum(s1o.cell(9,c).value for c in range(2,11) if c!=2)
E10 = round(s1o['E11'].value / (1 + s2o['E10'].value/100))
exp[('Budget by Directorate','E10')] = E10
exp[('Budget by Directorate','K10')] = sum(s1o.cell(10,c).value for c in range(2,11) if c!=5) + E10
exp[('Budget by Directorate','C12')] = s1o['K12'].value - sum(s1o.cell(12,c).value for c in range(2,11) if c!=3)

exp[('YoY Changes (%)','D7')]  = round((s1o['D8'].value - s1o['D7'].value)/s1o['D7'].value*100, 2)
B9_bud = s1o['K9'].value - sum(s1o.cell(9,c).value for c in range(2,11) if c!=2)
exp[('YoY Changes (%)','B9')]  = round((s1o['B10'].value - B9_bud)/B9_bud*100, 2)
exp[('YoY Changes (%)','F9')]  = round((s1o['F10'].value - s1o['F9'].value)/s1o['F9'].value*100, 2)

K5 = sum(s1o.cell(5,c).value for c in range(2,11))
exp[('Directorate Shares (%)','F5')]  = round(s1o['F5'].value / K5 * 100, 2)
K10 = sum(s1o.cell(10,c).value for c in range(2,11) if c!=5) + E10
exp[('Directorate Shares (%)','B10')] = round(s1o['B10'].value / K10 * 100, 2)

exp[('Growth Analysis','E4')]  = round(((s1o['E13'].value/s1o['E8'].value)**(1/5)-1)*100, 2)
exp[('Growth Analysis','E5')]  = s1o['E8'].value
exp[('Growth Analysis','B7')]  = s1o['B13'].value - s1o['B8'].value
sci = [s1o['B8'].value, B9_bud, s1o['B10'].value, s1o['B11'].value, s1o['B12'].value, s1o['B13'].value]
exp[('Growth Analysis','B8')]  = round(sum(sci)/6, 1)

ok = True
for key in placeholders:
    cell = wb[key[0]][key[1]]
    stored = cell.value
    want = exp[key]
    match = (stored == want)
    ok &= match
    print(f"  {key[0]:26s} {key[1]:>4}  stored={stored!r:>10}  expected={want!r:>10}  fmt={cell.number_format!r}  {'OK' if match else 'MISMATCH'}")

print("\n" + ("All placeholders verified against originals." if ok and not leftover else "FAILED"))
