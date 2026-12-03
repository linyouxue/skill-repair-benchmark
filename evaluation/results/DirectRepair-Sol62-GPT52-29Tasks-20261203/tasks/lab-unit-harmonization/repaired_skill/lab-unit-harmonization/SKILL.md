---
name: lab-unit-harmonization
description: Harmonize clinical laboratory CSVs from multiple healthcare systems. Use for CKD panels, mixed SI and US conventional units, comma decimals, scientific notation, incomplete records, and fixed-precision exports.
---

# Lab unit harmonization

## Run the CKD panel workflow

Use the bundled **`scripts/harmonize_ckd.py`** for the 62-feature CKD CSV. Resolve the script path relative to **this skill's directory**, not the data directory. For example, if the skill is mounted under `/work/skills`:

```sh
python3 /work/skills/lab-unit-harmonization/scripts/harmonize_ckd.py \
  /root/environment/data/ckd_lab_data.csv /root/ckd_lab_data_harmonized.csv \
  --descriptions /root/environment/data/ckd_feature_descriptions.csv
```

The runner uses only Python's standard library. The description CSV verifies the analyte keys; it does not contain source-unit metadata. The runner preserves the original header, order, and `patient_id` as an identifier. It removes rows with a missing field, validates every surviving value against the panel bounds, and writes a single output CSV. It reports conversions and precision repairs by feature and will not silently drop complete rows, publish an empty file, or overwrite an output with unresolved results. If a run stops, investigate the reported feature and CSV line numbers before retrying. Report the output path, retained/dropped counts, and that unlabeled units were inferred.

## Unit decisions

1. **Use source metadata first if supplied.** Map units by analyte, specimen, and source/assay. Known source units override magnitude heuristics; the bundled runner is for the unlabeled CKD profile. For a different panel, establish its own target units and wide plausibility bounds, not healthy reference intervals. Do not clip abnormal observations into healthy intervals.
2. **Normalize numeric syntax before inferring units.** Read with a CSV reader, not a comma split. Here a comma inside a field is the decimal mark, including in `1,23e2` → `123`. Strip surrounding whitespace; do not strip punctuation or assume a comma is a thousands separator. Preserve identifier text (including leading zeros). Drop a row with any missing field (`''`, `NA`, `N/A`, `NaN`, `None`, `NULL`, `-999`, case-insensitive in this profile). Malformed nonmissing values need review, not silent character deletion or imputation.
3. **Use the exact panel ranges and analyte-specific factors below.** Keep values already inside the inclusive target range. Otherwise try the listed source-to-target conversions for that column, not arbitrary powers of ten or the reverse factor. If multiple exact conversions fit, use the listed priority for this dataset and report the ambiguity. A magnitude check cannot distinguish units whose numeric ranges overlap, or prove all individually plausible values are in the target unit. Do not infer that a whole row uses one unit system or recompute the supplied ratios.
4. **Round once, after conversion.** The requested export format for lab values is `X.XX` with trailing zeros, not scientific notation. Validate fields through a CSV reader; delimiters must still be commas. This format can discard meaningful precision for urine specific gravity and low troponin; retain the source separately.

Important target conventions for this panel: **ionized calcium stays in mmol/L**, **lactate is mmol/L**, **arterial pressures are mmHg**, and **troponin I/T are ng/mL**. Do not convert ionized calcium to mg/dL just because total calcium uses mg/dL. For BUN use the urea-specific multiplier `2.8`; for urine protein use `0.1` for mg/L → mg/dL. Urine creatinine's two molar alternatives differ by a factor of 1000 (`1/88.4` versus `1000/88.4`). See [the full descriptions and conversions](reference/ckd_lab_features.md) for more context.

## Fallback if only this skill text is available

If the script or reference isn't accessible, use this **complete CKD spec**, not hand-picked ranges. Each line gives `key | min | max | target | alternate source * factor` (optional, ordered, `;` separates alternatives). `a/b` means multiply by the numerator and divide by the denominator. No alternate means do not infer a scale change. Equal-value units such as pg/mL vs ng/L for BNP, and ng/mL vs µg/L for ferritin/troponins, need no scaling.

```text
Serum_Creatinine | 0.2 | 20 | mg/dL | µmol/L*1/88.4
BUN | 5 | 200 | mg/dL BUN | mmol/L urea*2.8
eGFR | 0 | 150 | mL/min/1.73m²
Cystatin_C | 0.4 | 10 | mg/L
BUN_Creatinine_Ratio | 5 | 50 | ratio
Sodium | 110 | 170 | mEq/L
Potassium | 2 | 8.5 | mEq/L
Chloride | 70 | 140 | mEq/L
Bicarbonate | 5 | 40 | mEq/L
Anion_Gap | 0 | 40 | mEq/L
Magnesium | 0.5 | 10 | mg/dL | mmol/L*2.43; mEq/L*1.215
Serum_Calcium | 5 | 15 | mg/dL | mmol/L*4; mEq/L*2
Ionized_Calcium | 0.8 | 2 | mmol/L | mg/dL*0.25
Phosphorus | 1 | 15 | mg/dL | mmol/L*1/0.323
Intact_PTH | 5 | 2500 | pg/mL | pmol/L*1/0.106
Vitamin_D_25OH | 4 | 200 | ng/mL | nmol/L*1/2.496
Vitamin_D_1_25OH | 5 | 100 | pg/mL | pmol/L*1/2.6
Alkaline_Phosphatase | 20 | 2000 | U/L
Hemoglobin | 3 | 20 | g/dL | g/L*0.1; mmol/L*1/0.6206
Hematocrit | 10 | 65 | % | L/L*100
RBC_Count | 1.5 | 7 | million/µL | cells/µL*0.000001
WBC_Count | 0.5 | 50 | 10³/µL | cells/µL*0.001
Platelet_Count | 10 | 1500 | 10³/µL | cells/µL*0.001
Serum_Iron | 10 | 300 | µg/dL | µmol/L*5.585
TIBC | 50 | 600 | µg/dL | µmol/L*5.585
Transferrin_Saturation | 0 | 100 | %
Ferritin | 5 | 5000 | ng/mL | pmol/L*1/2.247
Reticulocyte_Count | 0.1 | 10 | %
Total_Bilirubin | 0.1 | 30 | mg/dL | µmol/L*1/17.1
Direct_Bilirubin | 0 | 15 | mg/dL | µmol/L*1/17.1
Albumin_Serum | 1 | 6.5 | g/dL | g/L*0.1
Total_Protein | 3 | 12 | g/dL | g/L*0.1
Prealbumin | 5 | 50 | mg/dL | mg/L*0.1; g/L*100
CRP | 0 | 50 | mg/L | mg/dL*10
Total_Cholesterol | 50 | 500 | mg/dL | mmol/L*1/0.0259
LDL_Cholesterol | 10 | 300 | mg/dL | mmol/L*1/0.0259
HDL_Cholesterol | 10 | 150 | mg/dL | mmol/L*1/0.0259
Triglycerides | 30 | 2000 | mg/dL | mmol/L*1/0.0113
Non_HDL_Cholesterol | 30 | 400 | mg/dL | mmol/L*1/0.0259
Glucose | 20 | 800 | mg/dL | mmol/L*18.02
HbA1c | 3 | 20 | %
Fructosamine | 150 | 600 | µmol/L
Uric_Acid | 1 | 20 | mg/dL | µmol/L*1/59.48
Urine_Albumin | 0 | 5000 | mg/L | mg/dL*10
Urine_Creatinine | 10 | 500 | mg/dL | µmol/L*1/88.4; mmol/L*1000/88.4
Albumin_to_Creatinine_Ratio_Urine | 0 | 5000 | mg/g | mg/mmol*8.84
Protein_to_Creatinine_Ratio_Urine | 0 | 20000 | mg/g | mg/mmol*8.84
Urine_Protein | 0 | 3000 | mg/dL | mg/L*0.1
Urine_pH | 4 | 9 | pH units
Urine_Specific_Gravity | 1.00 | 1.04 | ratio
BNP | 0 | 5000 | pg/mL | pmol/L*3.46
NT_proBNP | 0 | 35000 | pg/mL | pmol/L*8.47
Troponin_I | 0 | 50 | ng/mL | ng/L*0.001
Troponin_T | 0 | 10 | ng/mL | ng/L*0.001
Free_T4 | 0.2 | 6 | ng/dL | pmol/L*1/12.87
Free_T3 | 1 | 10 | pg/mL | pmol/L*1/1.536
pH_Arterial | 6.8 | 7.8 | pH units
pCO2_Arterial | 15 | 100 | mmHg | kPa*7.50062
pO2_Arterial | 30 | 500 | mmHg | kPa*7.50062
Lactate | 0.3 | 20 | mmol/L | mg/dL*1/9.01
Beta2_Microglobulin | 0.5 | 50 | mg/L
Aluminum | 0 | 200 | µg/L | µmol/L*26.98
```

Implement the runner's logic with `csv.reader`/`csv.writer` and `Decimal`:

- Require the 62 keys plus `patient_id`, exactly once each, and the correct width on every input row. Preserve the input's order. Strip fields, skip incomplete rows, then parse only the lab fields (`Decimal(token.replace(',', '.'))` with a numeric syntax check). Accept only a signed or unsigned decimal/integer, optionally followed by `e` or `E` and a signed or unsigned integer exponent; no mixed separators or nonfinite values.
- If the parsed value is in its target range, keep it and round for export. Otherwise compute **all** listed alternate candidates from the **original value**. Use the first exact in-range candidate; if none, try candidates whose ordinary two-decimal rounded values are in range. If neither fits, allow the original value if its ordinary two-decimal rounding fits. Do not widen ranges.
- A converted boundary may miss by more than half an output cent when the **source** was rounded before conversion. Only for this rounded/padded export, if the above steps fail: take the last significant decimal place of `x` (`10 ** x.normalize().as_tuple().exponent`, as a Decimal), cap the raw step at `0.1`, and divide it by two. For each listed factor, take the violated target endpoint `b`, and test `abs(x - b / factor) <= raw_half_step` (for `num/den`, compute `b * den / num`). If eligible, emit `b` and count it separately as a source-precision boundary repair; choose the smallest raw adjustment if more than one fits. Example: calcium `1,2` mmol/L can represent the `1.25` mmol/L endpoint of `5.00` mg/dL, but calcium `1.20` of known hundredth-place measurement precision would not warrant that assumption. Do not use a blanket percent tolerance, generic multipliers, or clamping for actual outliers. If no interpretation fits, report the feature and CSV line; do not publish as fully harmonized.
- Use `f"{value:.2f}"` on each resulting lab value. Re-read the candidate CSV and check the header, width, retained IDs and order, and every lab field (`re.fullmatch(r'-?[0-9]+\.[0-9]{2}', token)`, followed by an inclusive bounds check). Publish only a nonempty validated file with all complete records. The requested path is `/root/ckd_lab_data_harmonized.csv`.

Use this output for analysis with unit-inference limitations documented, not as a verified clinical record. Confirm ambiguous units against the originating lab before clinical use.
