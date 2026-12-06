import contextlib
import csv
from decimal import Decimal as D
import io
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import harmonize_ckd as h


class RulesTests(unittest.TestCase):
    def result(self, key, raw):
        return h.harmonize(h.parse(raw.strip()), h.RULES[key])

    def test_complete_rules_match_both_skill_and_reference(self):
        fallback = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("```text\n", 1)[1]
        self.assertEqual(fallback.split("```", 1)[0].strip(), h.RULE_TABLE.strip())
        reference = (SKILL / "reference/ckd_lab_features.md").read_text(encoding="utf-8")
        bounds = {}
        for line in reference.splitlines():
            if line.startswith("| "):
                key, _, _, low, high, _, _ = map(str.strip, line.strip("|").split("|"))
                if key != "Key":
                    bounds[key] = (D(low), D(high))
        self.assertEqual(len(bounds), 62)
        self.assertEqual(bounds, {key: (r.low, r.high) for key, r in h.RULES.items()})

    def test_representative_directed_conversions(self):
        cases = [
            ("Serum_Creatinine", " 8,84e2 ", "10.00"),
            ("BUN", "3.5", "9.80"),
            ("Magnesium", "0.30", "0.73"),
            ("Serum_Calcium", "4.3", "8.60"),
            ("Ionized_Calcium", "1.38", "1.38"),
            ("Intact_PTH", "2.12", "20.00"),
            ("Vitamin_D_1_25OH", "130", "50.00"),
            ("Hemoglobin", "2.1721", "3.50"),
            ("Hemoglobin", "95", "9.50"),
            ("Ferritin", "8988", "4000.00"),
            ("Prealbumin", "0.23", "23.00"),
            ("Prealbumin", "245", "24.50"),
            ("Glucose", "723.4", "723.40"),
            ("Urine_Creatinine", "8840", "100.00"),
            ("Urine_Creatinine", "8.84", "100.00"),
            ("Urine_Protein", "25000", "2500.00"),
            ("Troponin_I", "19710", "19.71"),
            ("Troponin_T", "8100", "8.10"),
            ("pCO2_Arterial", "8", "60.00"),
            ("pO2_Arterial", "20", "150.01"),
            ("Lactate", "90.1", "10.00"),
        ]
        for key, raw, expected in cases:
            with self.subTest(key=key, raw=raw):
                self.assertEqual(str(self.result(key, raw)[0]), expected)

    def test_precision_does_not_replace_a_conversion_or_clamp_an_outlier(self):
        self.assertEqual(self.result("Hemoglobin", "2.999")[1], "converted")
        self.assertEqual(self.result("Serum_Calcium", "2.5")[1], "ambiguous_conversion")
        self.assertEqual(self.result("Serum_Calcium", "1,2")[:2], (D("5"), "source_precision_boundary"))
        self.assertEqual(self.result("LDL_Cholesterol", "7.8000e+00")[:2],
                         (D("300"), "source_precision_boundary"))
        self.assertIsNone(self.result("LDL_Cholesterol", "7.799"))
        self.assertIsNone(self.result("Phosphorus", "0.2"))
        self.assertIsNone(self.result("Sodium", "1000"))
        for invalid in ("abc12", "NaN", "1.2,3", "12 mg/dL", "1 234", "1_234"):
            with self.subTest(token=invalid), self.assertRaises(ValueError):
                h.parse(invalid)

    def test_complete_unresolved_row_never_replaces_output(self):
        header = [*h.RULES, h.ID]
        good = [str(h.RULES[k].low) for k in h.RULES] + [" 0001 "]
        bad = list(good)
        bad[header.index("Sodium")] = "1000"
        incomplete = list(bad)
        incomplete[header.index("pH_Arterial")] = "NULL"
        with tempfile.TemporaryDirectory() as td:
            src, out = Path(td) / "raw.csv", Path(td) / "out.csv"
            with src.open("w", newline="") as f:
                csv.writer(f).writerows([header, good, incomplete])
            with contextlib.redirect_stdout(io.StringIO()):
                h.run(src, out)
            previous = out.read_bytes()
            with out.open(newline="") as f:
                self.assertEqual(list(csv.reader(f)), [header, [f"{h.RULES[k].low:.2f}" for k in h.RULES] + ["0001"]])
            with src.open("a", newline="") as f:
                csv.writer(f).writerow(bad)
            with self.assertRaisesRegex(ValueError, r"Sodium.+CSV lines \[4\]"):
                h.run(src, out)
            self.assertEqual(out.read_bytes(), previous)

    @unittest.skipUnless(Path("/root/environment/data/ckd_lab_data.csv").is_file(), "CKD input not mounted")
    def test_real_ckd_data_end_to_end(self):
        data = Path("/root/environment/data")
        src = data / "ckd_lab_data.csv"
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            out = Path(td) / "out.csv"
            out2 = Path(td) / "out2.csv"
            h.run(src, out, data / "ckd_feature_descriptions.csv")
            with src.open(newline="", encoding="utf-8") as raw, out.open(newline="", encoding="utf-8") as cooked:
                input_rows, output_rows = csv.DictReader(raw), csv.DictReader(cooked)
                self.assertEqual(input_rows.fieldnames, output_rows.fieldnames)
                complete = [r for r in input_rows if all(v.strip() for v in r.values())]
                harmonized = list(output_rows)
                self.assertEqual([r[h.ID] for r in complete], [r[h.ID] for r in harmonized])
                self.assertGreater(len(harmonized), 0)
                for orig, result in zip(complete, harmonized):
                    for key, rule in h.RULES.items():
                        self.assertRegex(result[key], r"^-?[0-9]+\.[0-9]{2}$")
                        self.assertTrue(rule.contains(D(result[key])), key)
                        x = D(orig[key].strip().replace(",", "."))
                        if rule.contains(x):
                            self.assertEqual(D(result[key]), x.quantize(D("0.01")), key)
            h.run(out, out2)
            self.assertEqual(out.read_bytes(), out2.read_bytes())


if __name__ == "__main__":
    unittest.main()
