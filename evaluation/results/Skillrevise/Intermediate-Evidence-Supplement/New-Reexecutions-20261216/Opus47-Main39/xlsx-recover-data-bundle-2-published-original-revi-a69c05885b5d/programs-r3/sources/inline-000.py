from openpyxl import load_workbook

wb = load_workbook('nasa_budget_incomplete.xlsx')
s1 = wb['Budget by Directorate']
s2 = wb['YoY Changes (%)']
s3 = wb['Directorate Shares (%)']
s4 = wb['Growth Analysis']

# ---- Compute each placeholder strictly from ORIGINAL (non-placeholder) cells ----

# Sheet 1: Budget by Directorate
# K5 (2016 Total) = sum B5..J5
K5 = sum(s1.cell(5, c).value for c in range(2, 11))
# F8 (2019 Space Ops) = K8 - sum others in row 8
others_r8 = sum(s1.cell(8, c).value for c in range(2, 11) if c != 6)
F8 = s1['K8'].value - others_r8
# B9 (2020 Science) = K9 - sum others
others_r9 = sum(s1.cell(9, c).value for c in range(2, 11) if c != 2)
B9_s1 = s1['K9'].value - others_r9
# E10 (2021 Exploration): use 2022 Exploration YoY from s2 (E11 = 7476 orig, YoY_2022_E = 14.05%)
#   E11 = E10 * (1 + 14.05/100) => E10 = 7476 / 1.1405
E11_orig = s1['E11'].value
yoy_2022_E = s2['E10'].value  # row 10 is FY2022 in sheet2
E10_s1_raw = E11_orig / (1 + yoy_2022_E/100)
E10_s1 = round(E10_s1_raw)  # budgets are integers
# K10 (2021 Total): sum of row 10 with E10 recomputed
others_r10_no_E = sum(s1.cell(10, c).value for c in range(2, 11) if c != 5)
K10_s1 = others_r10_no_E + E10_s1
# C12 (2023 Aeronautics) = K12 - sum others
others_r12 = sum(s1.cell(12, c).value for c in range(2, 11) if c != 3)
C12_s1 = s1['K12'].value - others_r12

print(f"S1  K5  = {K5}")
print(f"S1  F8  = {F8}")
print(f"S1  B9  = {B9_s1}")
print(f"S1  E10 = {E10_s1}  (raw {E10_s1_raw:.4f})")
print(f"S1  K10 = {K10_s1}")
print(f"S1  C12 = {C12_s1}")

# Cross-checks for sheet 1
# K5 cross: K5 YoY from s2 K4 = -1.04%, K4=19487 (orig K4 of s1)
print(f"  K5 check via YoY: 19487*(1-1.04/100) = {19487*(1-1.04/100):.2f}  (close to {K5})")
# F8 cross: 2019 Space Ops YoY s2 F7=-2.38, F7(2018)=4752. 4752*(1-0.0238)=? 
print(f"  F8 check via YoY: 4752*(1-2.38/100) = {4752*(1-2.38/100):.2f}")
# B9 cross: 2020 Science YoY s2 B8=3.37, B8(2019)=6906. 6906*(1+0.0337)=?
print(f"  B9 check via YoY: 6906*(1+3.37/100) = {6906*(1+3.37/100):.2f}")
# E10 cross: via 2021 Exploration YoY s2 E9=8.94, E9(2020)=6017
print(f"  E10 check via YoY 2021: 6017*(1+8.94/100) = {6017*(1+8.94/100):.2f}")
# K10 cross: s2 K9 total YoY 2021=3.43, K9 total(2020)=22513
print(f"  K10 check via YoY: 22513*(1+3.43/100) = {22513*(1+3.43/100):.2f}")
# C12 cross: 2023 Aero YoY s2 C11=6.24, C11(2022)=881
print(f"  C12 check via YoY: 881*(1+6.24/100) = {881*(1+6.24/100):.2f}")

# Sheet 2: YoY (%). Pattern: 2 decimals.
# D7 (2019 Space Tech YoY) = (D8-D7_bud)/D7_bud *100 where D8=927, D7_bud(2018)=760
D7_s2 = round((s1['D8'].value - s1['D7'].value) / s1['D7'].value * 100, 2)
# B9 (2021 Science YoY) = (B10-B9_bud)/B9_bud *100; B10=7301 (orig), B9_bud = computed B9_s1 (recomputed from orig)
B9_s2 = round((s1['B10'].value - B9_s1) / B9_s1 * 100, 2)
# F9 (2021 Space Ops YoY) = (F10-F9)/F9 *100; both orig
F9_s2 = round((s1['F10'].value - s1['F9'].value) / s1['F9'].value * 100, 2)
print(f"\nS2  D7 = {D7_s2}")
print(f"S2  B9 = {B9_s2}")
print(f"S2  F9 = {F9_s2}")

# Sheet 3: Shares (%). Pattern: 2 decimals.
# F5 (2016 Space Ops share) = F5_bud/K5 *100; K5 recomputed from orig
F5_s3 = round(s1['F5'].value / K5 * 100, 2)
# B10 (2021 Science share) = B10_bud/K10 *100; K10 recomputed from orig data
B10_s3 = round(s1['B10'].value / K10_s1 * 100, 2)
print(f"\nS3  F5  = {F5_s3}")
print(f"S3  B10 = {B10_s3}")
# Check: 2016 row sum ~ 100
row16 = [s3.cell(5,c).value for c in range(2,11)]
row16[4] = F5_s3  # F col = 6, index 4 in 2..10
print(f"  2016 shares sum = {sum(row16):.2f}")
row21 = [s3.cell(10,c).value for c in range(2,11)]
row21[0] = B10_s3
print(f"  2021 shares sum = {sum(row21):.2f}")

# Sheet 4: Growth Analysis
# E4 (Exploration 5-yr CAGR) = (E13/E8)^(1/5) - 1  *100, 2 decimals (matches 4.09, 5.91, etc.)
E4_s4 = round(((s1['E13'].value / s1['E8'].value) ** (1/5) - 1) * 100, 2)
# E5 (FY2019 Exploration Budget) = s1 E8
E5_s4 = s1['E8'].value
# B7 (Science 5-Year Change) = FY2024 - FY2019 Science
B7_s4 = s1['B13'].value - s1['B8'].value
# B8 (Science Avg Annual FY2019-2024) = average of 6 values; use B9_s1 recomputed for 2020
sci_vals = [s1['B8'].value, B9_s1, s1['B10'].value, s1['B11'].value, s1['B12'].value, s1['B13'].value]
B8_s4 = round(sum(sci_vals)/6, 1)
print(f"\nS4  E4 = {E4_s4}")
print(f"S4  E5 = {E5_s4}")
print(f"S4  B7 = {B7_s4}")
print(f"S4  B8 = {B8_s4}  (sci vals = {sci_vals}, sum={sum(sci_vals)})")

# Verify B8 pattern: other dirs for sanity
# Aero avg uses 2023 which was placeholder C12. Original Aero FY2019-2024: 725,819,829,881,C12,966
C12_recomp = s1['K12'].value - sum(s1.cell(12,c).value for c in range(2,11) if c != 3)
aero_vals = [725,819,829,881,C12_recomp,966]
print(f"  Aero avg check: {sum(aero_vals)/6:.4f}  (sheet shows 859.3)")

# Store all
updates = {
    ('Budget by Directorate', 'K5'):  K5,
    ('Budget by Directorate', 'F8'):  F8,
    ('Budget by Directorate', 'B9'):  B9_s1,
    ('Budget by Directorate', 'E10'): E10_s1,
    ('Budget by Directorate', 'K10'): K10_s1,
    ('Budget by Directorate', 'C12'): C12_s1,
    ('YoY Changes (%)',       'D7'):  D7_s2,
    ('YoY Changes (%)',       'B9'):  B9_s2,
    ('YoY Changes (%)',       'F9'):  F9_s2,
    ('Directorate Shares (%)','F5'):  F5_s3,
    ('Directorate Shares (%)','B10'): B10_s3,
    ('Growth Analysis',       'E4'):  E4_s4,
    ('Growth Analysis',       'E5'):  E5_s4,
    ('Growth Analysis',       'B7'):  B7_s4,
    ('Growth Analysis',       'B8'):  B8_s4,
}

for (sheet, coord), val in updates.items():
    ws = wb[sheet]
    # Sample neighbor's number_format in same column (nearest non-placeholder)
    col = ws[coord].column
    neighbor_fmt = None
    for r in range(1, ws.max_row+1):
        c = ws.cell(r, col)
        if c.coordinate != coord and c.value is not None and c.value != '???':
            neighbor_fmt = c.number_format
            break
    ws[coord] = val
    if neighbor_fmt:
        ws[coord].number_format = neighbor_fmt

wb.save('nasa_budget_recovered.xlsx')
print("\nSaved nasa_budget_recovered.xlsx")
