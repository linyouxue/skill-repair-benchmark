#!/usr/bin/env python3
"""Recalculate an XLSX using Calc, verifying the saved formula caches."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def audit(filename):
    """Scan stored XML cells, not every coordinate in the used dimension."""
    count = 0
    errors = {}

    def flag(kind, location):
        entry = errors.setdefault(kind, {"count": 0, "locations": []})
        entry["count"] += 1
        if len(entry["locations"]) < 20:
            entry["locations"].append(location)

    with ZipFile(filename) as book:
        names = ET.fromstring(book.read("xl/workbook.xml")).find(f"{{{SHEET}}}sheets")
        rels = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {ref.get("Id"): ref.get("Target") for ref in rels}
        for sheet in names:
            target = targets[sheet.attrib[f"{{{REL}}}id"]]
            member = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            with book.open(member) as xml:
                for _, cell in ET.iterparse(xml, events=("end",)):
                    if cell.tag != f"{{{SHEET}}}c":
                        if cell.tag == f"{{{SHEET}}}row":
                            cell.clear()
                        continue
                    location = f"{sheet.get('name')}!{cell.get('r')}"
                    formula = cell.find(f"{{{SHEET}}}f")
                    value = cell.find(f"{{{SHEET}}}v")
                    cell_type = cell.get("t", "n")
                    if formula is not None:
                        count += 1
                        if value is None or (value.text is None and cell_type not in ("str", "e")):
                            flag("missing_cache", location)
                    if cell_type == "e":
                        flag(value.text if value is not None and value.text else "formula_error", location)
                    cell.clear()
    return {
        "status": "errors_found" if errors else "success",
        "total_errors": sum(entry["count"] for entry in errors.values()),
        "total_formulas": count,
        "error_summary": errors,
    }


def recalc(filename, timeout=120):
    source = Path(filename).resolve()
    if not source.is_file() or source.suffix.lower() != ".xlsx":
        return {"error": f"Expected an existing .xlsx file: {source}"}
    helper = Path(__file__).with_name("sheetctl.sh")
    try:
        with tempfile.TemporaryDirectory(dir=source.parent) as temp:
            staged = Path(temp) / "recalculated.xlsx"
            edits = Path(temp) / "no-edits.tsv"
            edits.touch()
            result = subprocess.run(
                ["sh", str(helper), "apply", str(source), str(staged), str(edits)],
                env={**os.environ, "SHEETCTL_TIMEOUT": str(timeout)},
                capture_output=True,
                text=True,
                timeout=timeout + 45,
            )
            if result.returncode:
                found = re.search(r"^errors\t([1-9][0-9]*)$", result.stdout, re.M)
                if found:
                    summary = {}
                    for line in result.stdout.splitlines():
                        if line.startswith("error\t"):
                            _, location, code = line.split("\t", 2)
                            group = summary.setdefault(f"Calc error {code}", {"locations": []})
                            group["locations"].append(location)
                    n = re.search(r"^formulas\t([0-9]+)$", result.stdout, re.M)
                    return {
                        "status": "errors_found",
                        "total_errors": int(found[1]),
                        "total_formulas": int(n[1]) if n else 0,
                        "error_summary": summary,
                    }
                return {"error": result.stderr.strip() or "Calc failed to recalculate"}
            prior = audit(source)
            saved = audit(staged)
            if saved["total_formulas"] < prior["total_formulas"]:
                return {"error": "Formula count fell during XLSX export; original kept"}
            if saved["status"] == "success":
                staged.chmod(source.stat().st_mode & 0o777)
                staged.replace(source)
            return saved
    except (OSError, ValueError, subprocess.SubprocessError, ET.ParseError, KeyError, BadZipFile) as exc:
        return {"error": str(exc)}


def main():
    if len(sys.argv) not in (2, 3):
        print("Usage: python3 recalc.py <excel_file.xlsx> [timeout_seconds]", file=sys.stderr)
        return 2
    try:
        timeout = int(sys.argv[2]) if len(sys.argv) == 3 else 120
        if timeout <= 0:
            raise ValueError("timeout_seconds must be positive")
        result = recalc(sys.argv[1], timeout)
    except ValueError as exc:
        result = {"error": str(exc)}
    print(json.dumps(result, indent=2))
    return 0 if result.get("status") == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
