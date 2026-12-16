"""Harmonize CKD lab data to US conventional units with 2-decimal formatting."""
import re
import math
import pandas as pd

INPUT = "/root/environment/data/ckd_lab_data.csv"
OUTPUT = "/root/ckd_lab_data_harmonized.csv"

# Per-feature (min, max) in canonical US unit, plus ordered candidate multiplicative
# factors applied to raw values to try to bring them into the valid range.
# Ranges are chosen wide enough to accommodate CKD pathology.
HARM = {
    "Serum_Creatinine":                 ((0.3, 20.0),      [1/88.4]),                 # µmol/L -> mg/dL
    "BUN":                              ((5.0, 200.0),     [2.8]),                    # urea mmol/L -> BUN mg/dL
    "eGFR":                             ((1.0, 150.0),     [0.1, 10.0]),              # scaling only
    "Cystatin_C":                       ((0.3, 10.0),      [1/74.9]),                 # nmol/L -> mg/L
    "BUN_Creatinine_Ratio":             ((3.0, 50.0),      [0.1, 10.0]),              # unitless
    "Sodium":                           ((110.0, 170.0),   [0.1, 10.0]),              # mEq/L
    "Potassium":                        ((2.0, 9.0),       [0.1, 10.0]),              # mEq/L
    "Chloride":                         ((75.0, 130.0),    [0.1, 10.0]),              # mEq/L
    "Bicarbonate":                      ((5.0, 45.0),      [0.1, 10.0]),              # mEq/L
    "Anion_Gap":                        ((2.0, 40.0),      [0.1, 10.0]),
    "Magnesium":                        ((0.8, 5.0),       [2.43, 1.215]),            # mmol/L, mEq/L -> mg/dL
    "Serum_Calcium":                    ((5.0, 15.0),      [4.0]),                    # mmol/L -> mg/dL
    "Ionized_Calcium":                  ((3.0, 7.0),       [4.0]),                    # mmol/L -> mg/dL
    "Phosphorus":                       ((1.0, 15.0),      [3.1]),                    # mmol/L -> mg/dL
    "Intact_PTH":                       ((5.0, 3000.0),    [9.43]),                   # pmol/L -> pg/mL
    "Vitamin_D_25OH":                   ((3.0, 150.0),     [0.4]),                    # nmol/L -> ng/mL
    "Vitamin_D_1_25OH":                 ((3.0, 150.0),     [1/2.4]),                  # pmol/L -> pg/mL
    "Alkaline_Phosphatase":             ((20.0, 1500.0),   [60.0, 1/60.0]),           # µkat/L -> U/L
    "Hemoglobin":                       ((4.0, 20.0),      [0.1]),                    # g/L -> g/dL
    "Hematocrit":                       ((10.0, 60.0),     [100.0]),                  # fraction -> %
    "RBC_Count":                        ((1.5, 7.5),       [1e-6, 1.0]),              # /µL -> 10^6/µL
    "WBC_Count":                        ((1.5, 50.0),      [0.001]),                  # /µL -> 10^3/µL
    "Platelet_Count":                   ((20.0, 800.0),    [0.001]),                  # /µL -> 10^3/µL
    "Serum_Iron":                       ((15.0, 350.0),    [5.587]),                  # µmol/L -> µg/dL
    "TIBC":                             ((100.0, 600.0),   [5.587]),                  # µmol/L -> µg/dL
    "Transferrin_Saturation":           ((2.0, 100.0),     [100.0]),                  # fraction -> %
    "Ferritin":                         ((3.0, 5000.0),    [0.445]),                  # pmol/L -> ng/mL
    "Reticulocyte_Count":               ((0.2, 10.0),      [0.001, 0.0001, 0.01]),    # scaling to %
    "Total_Bilirubin":                  ((0.1, 30.0),      [1/17.1]),                 # µmol/L -> mg/dL
    "Direct_Bilirubin":                 ((0.05, 15.0),     [1/17.1]),                 # µmol/L -> mg/dL
    "Albumin_Serum":                    ((1.0, 6.0),       [0.1]),                    # g/L -> g/dL
    "Total_Protein":                    ((3.0, 10.0),      [0.1]),                    # g/L -> g/dL
    "Prealbumin":                       ((5.0, 50.0),      [0.1]),                    # mg/L -> mg/dL
    "CRP":                              ((0.1, 500.0),     [10.0]),                   # mg/dL -> mg/L
    "Total_Cholesterol":                ((50.0, 500.0),    [38.67]),                  # mmol/L -> mg/dL
    "LDL_Cholesterol":                  ((10.0, 400.0),    [38.67]),                  # mmol/L -> mg/dL
    "HDL_Cholesterol":                  ((10.0, 150.0),    [38.67]),                  # mmol/L -> mg/dL
    "Triglycerides":                    ((20.0, 2000.0),   [88.57]),                  # mmol/L -> mg/dL
    "Non_HDL_Cholesterol":              ((20.0, 500.0),    [38.67]),                  # mmol/L -> mg/dL
    "Glucose":                          ((40.0, 800.0),    [18.0]),                   # mmol/L -> mg/dL
    "HbA1c":                            ((4.0, 18.0),      [0.1]),                    # mmol/mol -> %
    "Fructosamine":                     ((150.0, 1000.0),  [1000.0]),                 # mmol/L -> µmol/L
    "Uric_Acid":                        ((1.5, 20.0),      [1/59.48]),                # µmol/L -> mg/dL
    "Urine_Albumin":                    ((0.1, 5000.0),    [10.0, 1000.0]),           # mg/dL, g/L -> mg/L
    "Urine_Creatinine":                 ((5.0, 400.0),     [1/0.0884, 0.1]),          # mmol/L, mg/L -> mg/dL
    "Albumin_to_Creatinine_Ratio_Urine":((0.1, 10000.0),   [8.84]),                   # mg/mmol -> mg/g
    "Protein_to_Creatinine_Ratio_Urine":((0.1, 20000.0),   [8.84]),                   # mg/mmol -> mg/g
    "Urine_Protein":                    ((0.1, 1000.0),    [0.1]),                    # mg/L -> mg/dL
    "Urine_pH":                         ((4.5, 8.5),       [0.1]),
    "Urine_Specific_Gravity":           ((1.000, 1.040),   [0.001]),                  # SG-units -> SG
    "BNP":                              ((1.0, 10000.0),   [3.467]),                  # pmol/L -> pg/mL
    "NT_proBNP":                        ((5.0, 40000.0),   [8.457]),                  # pmol/L -> pg/mL
    "Troponin_I":                       ((0.001, 50.0),    [0.001]),                  # pg/mL, ng/L -> ng/mL
    "Troponin_T":                       ((0.001, 50.0),    [0.001]),                  # pg/mL, ng/L -> ng/mL
    "Free_T4":                          ((0.3, 5.0),       [1/12.87]),                # pmol/L -> ng/dL
    "Free_T3":                          ((1.0, 10.0),      [1/1.536]),                # pmol/L -> pg/mL
    "pH_Arterial":                      ((6.8, 7.8),       [0.1]),
    "pCO2_Arterial":                    ((15.0, 80.0),     [7.5]),                    # kPa -> mmHg
    "pO2_Arterial":                     ((30.0, 200.0),    [7.5]),                    # kPa -> mmHg
    "Lactate":                          ((0.3, 15.0),      [1/9.01]),                 # mg/dL -> mmol/L
    "Beta2_Microglobulin":              ((0.5, 40.0),      [1/85.0]),                 # nmol/L -> mg/L
    "Aluminum":                         ((0.1, 500.0),     [27.0]),                   # µmol/L -> µg/L
}

MISSING = {"", "nan", "none", "null", "na", "n/a"}
NUM_RE = re.compile(r"^-?\d+\.\d{2}$")


def parse_cell(raw):
    """Return float or None if un-parseable / missing."""
    if raw is None:
        return None
    s = str(raw).strip().strip('"').strip()
    if s.lower() in MISSING:
        return None
    # Decide decimal separator convention
    has_dot = "." in s
    has_comma = "," in s
    if has_comma and not has_dot:
        s = s.replace(",", ".")
    elif has_comma and has_dot:
        # Treat commas as thousands separators
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def harmonize_value(val, feature):
    """Return harmonized float or None if out-of-range and no factor fixes it."""
    lo, hi = HARM[feature][0]
    factors = HARM[feature][1]
    if lo <= val <= hi:
        return val
    for f in factors:
        v = val * f
        if lo <= v <= hi:
            return v
    # tiny boundary drift (<1%)
    if val < lo and val > lo * 0.99:
        return lo
    if val > hi and val < hi * 1.01:
        return hi
    return None


def main():
    df = pd.read_csv(INPUT, dtype=str, keep_default_na=False)
    print("Input shape:", df.shape)

    numeric_cols = [c for c in df.columns if c in HARM]
    assert len(numeric_cols) == 62, f"Expected 62 numeric cols, got {len(numeric_cols)}"
    missing_from_harm = set(df.columns) - set(numeric_cols) - {"patient_id"}
    assert not missing_from_harm, f"Unmapped columns: {missing_from_harm}"

    # Step 1: drop rows with any missing value in numeric cols
    def row_has_missing(row):
        for c in numeric_cols:
            s = str(row[c]).strip().strip('"').strip().lower()
            if s in MISSING:
                return True
        return False

    mask_missing = df.apply(row_has_missing, axis=1)
    df = df[~mask_missing].reset_index(drop=True)
    print("After dropping missing-value rows:", df.shape)

    # Step 2+3: parse and unit-harmonize
    drop_rows = set()
    out = df.copy()
    unparseable = 0
    unrecoverable = 0
    for c in numeric_cols:
        parsed_col = []
        for i, raw in enumerate(df[c].tolist()):
            v = parse_cell(raw)
            if v is None or (isinstance(v, float) and math.isnan(v)):
                unparseable += 1
                drop_rows.add(i)
                parsed_col.append(float("nan"))
                continue
            h = harmonize_value(v, c)
            if h is None:
                unrecoverable += 1
                drop_rows.add(i)
                parsed_col.append(float("nan"))
                continue
            parsed_col.append(h)
        out[c] = parsed_col

    print(f"Unparseable cells: {unparseable}; unrecoverable (out-of-range) cells: {unrecoverable}")
    print(f"Rows to drop due to parse/range issues: {len(drop_rows)}")

    keep_mask = [i not in drop_rows for i in range(len(out))]
    out = out[keep_mask].reset_index(drop=True)
    print("Final kept rows:", len(out))

    # Step 4: format to X.XX
    for c in numeric_cols:
        out[c] = out[c].map(lambda x: f"{x:.2f}")

    out.to_csv(OUTPUT, index=False)
    print(f"Wrote {OUTPUT}")

    # Verify
    reload = pd.read_csv(OUTPUT, dtype=str, keep_default_na=False)
    assert list(reload.columns) == list(df.columns), "Column mismatch!"
    assert len(reload) == len(out), "Row count mismatch!"
    fmt_violations = 0
    range_violations = 0
    for c in numeric_cols:
        lo, hi = HARM[c][0]
        for v in reload[c]:
            if not NUM_RE.match(v):
                fmt_violations += 1
                continue
            fv = float(v)
            if fv < lo or fv > hi:
                range_violations += 1
    print(f"Verification -> format violations: {fmt_violations}; range violations: {range_violations}")
    assert fmt_violations == 0 and range_violations == 0


if __name__ == "__main__":
    main()
