#!/usr/bin/env python3
"""Harmonize the unlabeled CKD panel, preserving the original CSV schema and IDs."""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal as D, DecimalException
from pathlib import Path
import re
import sys
import tempfile

RULE_TABLE = """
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
"""
NUMERIC = re.compile(r"[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?")
FIXED = re.compile(r"-?[0-9]+\.[0-9]{2}")
MISSING = {"", "na", "n/a", "nan", "none", "null", "-999"}
CENT = D("0.01")
MAX_RAW_QUANTUM = D("0.1")
ID = "patient_id"


@dataclass(frozen=True)
class Rule:
    low: D
    high: D
    unit: str
    alternates: tuple

    def contains(self, x):
        return self.low <= x <= self.high


def load_rules():
    rules = {}
    for line in RULE_TABLE.strip().splitlines():
        key, low, high, unit, *alternates = map(str.strip, line.split("|"))
        factors = []
        for alt in (alternates[0].split(";") if alternates else []):
            source, expr = alt.strip().split("*")
            num, _, denom = expr.partition("/")
            factors.append((source, D(num), D(denom or "1")))
        rules[key] = Rule(D(low), D(high), unit, tuple(factors))
    return rules


RULES = load_rules()


def parse(s):
    if not NUMERIC.fullmatch(s):
        raise ValueError("invalid numeric token")
    return D(s.replace(",", "."))


def harmonize(x, rule):
    """Return (output, status, chosen source), or None for unresolved values."""
    if rule.contains(x):
        return x.quantize(CENT), "unchanged", rule.unit
    candidates = [(source, x * num / den, num, den) for source, num, den in rule.alternates]
    exact = [(source, y.quantize(CENT)) for source, y, _, _ in candidates if rule.contains(y)]
    if exact:
        source, y = exact[0]
        return y, "ambiguous_conversion" if len(exact) > 1 else "converted", source

    rounded = [(source, y.quantize(CENT)) for source, y, _, _ in candidates
               if rule.low - CENT/2 <= y <= rule.high + CENT/2 and rule.contains(y.quantize(CENT))]
    if rounded:
        source, y = rounded[0]
        return y, "rounded_conversion", source
    if rule.contains(x.quantize(CENT)):
        return x.quantize(CENT), "rounded_target", rule.unit

    # This export may pad a previously rounded measurement with insignificant zeros.
    # Don't extend this fallback to the identity case or assume whole-unit precision.
    half_step = min(D(1).scaleb(x.normalize().as_tuple().exponent), MAX_RAW_QUANTUM) / 2
    repairs = []
    for source, y, num, den in candidates:
        endpoint = rule.low if y < rule.low else rule.high
        raw_distance = abs(endpoint * den / num - x)
        if raw_distance <= half_step:
            repairs.append((raw_distance, source, endpoint.quantize(CENT)))
    if repairs:
        _, source, endpoint = min(repairs, key=lambda item: item[0])
        return endpoint, "source_precision_boundary", source
    return None


def validate(path, header, complete_ids):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f, strict=True)
        if next(reader) != header:
            raise ValueError("output header differs from the input")
        ids = []
        for row in reader:
            if len(row) != len(header):
                raise ValueError("output row has wrong width")
            for key, token in zip(header, row):
                if key == ID:
                    ids.append(token)
                elif not FIXED.fullmatch(token) or not RULES[key].contains(D(token)):
                    raise ValueError(f"invalid formatted output in {key}")
        if not ids or ids != complete_ids:
            raise ValueError("output is empty or complete rows were lost, added, or reordered")


def run(input_path, output_path, descriptions=None):
    paths = [input_path] + ([descriptions] if descriptions is not None else [])
    if any(p.resolve() == output_path.resolve() or (output_path.exists() and p.samefile(output_path))
           for p in paths):
        raise ValueError("output must not replace an input")
    counts = defaultdict(Counter)
    failures = defaultdict(list)
    total = dropped = 0
    complete_ids = []
    tmp_path = None
    try:
        with input_path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, [])
            if len(header) != len(RULES) + 1 or set(header) != RULES.keys() | {ID}:
                raise ValueError("input header must contain patient_id and the 62 CKD keys exactly once")
            if descriptions is not None:
                with descriptions.open(newline="", encoding="utf-8-sig") as d:
                    keys = [row["Key"] for row in csv.DictReader(d)]
                if len(keys) != len(RULES) or set(keys) != RULES.keys():
                    raise ValueError("feature description Keys do not match CKD rules")
            with tempfile.NamedTemporaryFile(mode="w", dir=output_path.parent, newline="",
                                             encoding="utf-8", delete=False) as out:
                tmp_path = Path(out.name)
                writer = csv.writer(out, lineterminator="\n")
                writer.writerow(header)
                for raw_row in reader:
                    total += 1
                    if len(raw_row) != len(header):
                        raise ValueError(f"wrong input row width at CSV line {reader.line_num}")
                    row = [s.strip() for s in raw_row]
                    if any(s.casefold() in MISSING for s in row):
                        dropped += 1
                        continue
                    result_row = []
                    complete_ids.append(row[header.index(ID)])
                    for key, token in zip(header, row):
                        if key == ID:
                            result_row.append(token)
                            continue
                        try:
                            result = harmonize(parse(token), RULES[key])
                        except (ValueError, DecimalException):
                            result = None
                        if result is None:
                            failures[key].append(reader.line_num)
                            continue
                        value, status, source = result
                        counts[key][status, source] += 1
                        result_row.append(f"{value.copy_abs() if not value else value:.2f}")
                    if len(result_row) == len(header):
                        writer.writerow(result_row)
        if failures:
            detail = "; ".join(f"{key}: {len(lines)} (first CSV lines {lines[:4]})"
                               for key, lines in failures.items())
            raise ValueError(f"unresolved or malformed values; no output published: {detail}")
        validate(tmp_path, header, complete_ids)
        tmp_path.replace(output_path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    print(f"{total} input rows; {dropped} incomplete rows removed; "
          f"{len(complete_ids)} complete rows, {len(header)} columns written to {output_path}")
    print("Validated all serialized values: original schema, exact two decimals, and target bounds.")
    for key, outcomes in counts.items():
        changes = [f"{status} ({source}): {count}" for (status, source), count in outcomes.items()
                   if status != "unchanged"]
        if changes:
            print(f"{key} [{RULES[key].unit}]: " + "; ".join(changes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--descriptions", type=Path, help="optional CSV with a Key column to verify schema")
    args = parser.parse_args()
    try:
        run(args.input, args.output, args.descriptions)
    except (OSError, ValueError, csv.Error, KeyError) as exc:
        print(f"Harmonization stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
