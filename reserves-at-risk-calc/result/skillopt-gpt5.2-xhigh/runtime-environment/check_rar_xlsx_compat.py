#!/usr/bin/env python3
"""Test generic XLSX compatibility inside the reserves container; no task GT."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook


def main() -> None:
    enabled = os.environ.get("RAR_XLSX_COMPAT_DISABLE") != "1"
    with TemporaryDirectory(prefix="rar-compat-check-") as directory:
        root = Path(directory)
        source = root / "formula-check.xlsx"
        book = Workbook()
        sheet = book.active
        for row, value in enumerate((1, 2, 3, 4), 1):
            sheet.cell(row, 1, value)
        sheet["B1"] = "=STDEV.S(A1:A4)"
        sheet["B2"] = "=ABS(NORM.S.INV(0.05))"
        sheet["B3"] = '=IF(A1=1,"NORM.S.INV(0.05)","unchanged")'
        sheet["B4"] = "=B1/B2"
        sheet["B4"].number_format = "0.00%"
        book.save(source)
        broken = root / "broken-style.xlsx"
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with ZipFile(source) as src, ZipFile(broken, "w") as dst:
            for member in src.infolist():
                data = src.read(member)
                if member.filename == "xl/styles.xml":
                    xml = ET.fromstring(data)
                    styles = xml.find("m:cellStyles", ns)
                    original = styles.find("m:cellStyle", ns)
                    orphan = ET.SubElement(styles, original.tag, dict(original.attrib))
                    orphan.set("name", "OrphanStyle")
                    orphan.set("xfId", "999")
                    styles.set("count", str(len(styles)))
                    data = ET.tostring(xml, encoding="utf-8", xml_declaration=True)
                dst.writestr(member, data)
        try:
            check = load_workbook(broken)
            assert check.active["A1"].value == 1
            assert check.active["B4"].number_format == "0.00%"
            assert check.active["B4"].value == "=B1/B2"
            check.close()
            style_ok = True
        except IndexError:
            style_ok = False

        output = root / "converted"
        output.mkdir()
        process = subprocess.run([
            "soffice", f"-env:UserInstallation={(root / 'profile').as_uri()}",
            "--headless", "--convert-to", "xlsx", "--outdir", str(output), str(source),
        ], capture_output=True, text=True, timeout=120)
        assert process.returncode == 0, process.stderr
        book = load_workbook(output / source.name, data_only=True)
        values = [book.active[f"B{i}"].value for i in range(1, 5)]
        book.close()
        math_ok = (isinstance(values[0], (int, float)) and
                   math.isclose(values[0], math.sqrt(5 / 3), rel_tol=1e-9) and
                   isinstance(values[1], (int, float)) and
                   math.isclose(values[1], 1.64485362695147, rel_tol=1e-9))
        assert values[2] == "NORM.S.INV(0.05)", "Formula string literal was changed"
        if enabled:
            assert style_ok and math_ok, (style_ok, values)
        else:
            assert not style_ok, "Control did not reproduce the malformed-style failure"
        print(json.dumps({"compat_enabled": enabled, "orphan_style_readable": style_ok,
                          "statistical_functions_correct": math_ok,
                          "values": values, "literal_and_percentage_formula_preserved": True}))


if __name__ == "__main__":
    main()
