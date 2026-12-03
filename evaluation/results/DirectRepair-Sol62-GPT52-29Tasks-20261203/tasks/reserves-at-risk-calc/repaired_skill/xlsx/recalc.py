#!/usr/bin/env python3
"""Recalculate and check an Excel workbook in an isolated LibreOffice profile."""

import json
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from time import monotonic

from openpyxl import load_workbook


MACRO = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE script:module PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "module.dtd">
<script:module xmlns:script="http://openoffice.org/2000/script" script:name="Module1" script:language="StarBasic">
    Sub RecalculateAndSave()
      ThisComponent.calculateAll()
      ThisComponent.setModified(True)
      ThisComponent.store()
      ThisComponent.close(True)
    End Sub
</script:module>"""


def recalc(filename, timeout=30):
    """Recalculate in place and report cached cell errors and formula count."""
    path = Path(filename).absolute()
    if not path.is_file():
        return {"error": f"File {filename} does not exist"}
    if timeout <= 0:
        return {"error": "Timeout must be positive"}
    soffice = shutil.which("soffice")
    if soffice is None:
        return {"error": "LibreOffice (soffice) was not found on PATH"}
    if platform.system() == "Linux":
        # Avoid the splash wrapper hanging after its headless child has exited.
        binary = Path(soffice).resolve().with_name("soffice.bin")
        if binary.is_file():
            soffice = str(binary)

    deadline = monotonic() + timeout
    try:
        original = path.stat()
        with tempfile.TemporaryDirectory(prefix="xlsx-lo-") as temp_dir:
            profile = Path(temp_dir).resolve() / "profile"
            cmd = [soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore"]

            def run(*args):
                result = subprocess.run(
                    [*cmd, *args], capture_output=True, text=True,
                    timeout=max(0.01, deadline - monotonic()),
                )
                if result.returncode == 81:  # Profile initialization requests a restart.
                    result = subprocess.run(
                        [*cmd, *args], capture_output=True, text=True,
                        timeout=max(0.01, deadline - monotonic()),
                    )
                if result.returncode:
                    detail = result.stderr.strip() or result.stdout.strip()
                    raise RuntimeError(f"LibreOffice exited with {result.returncode}: {detail}")

            run("--terminate_after_init")
            macro_dir = profile / "user" / "basic" / "Standard"
            (macro_dir / "Module1.xba").write_text(MACRO, encoding="utf-8")
            run(
                "vnd.sun.star.script:Standard.Module1.RecalculateAndSave?language=Basic&location=application",
                str(path),
            )
        updated = path.stat()
        if (original.st_mtime_ns, original.st_size, original.st_ino) == (
            updated.st_mtime_ns, updated.st_size, updated.st_ino
        ):
            return {"error": "LibreOffice did not save the recalculated workbook"}

        errors = defaultdict(list)
        wb = load_workbook(path, data_only=True, read_only=True)
        try:
            for ws in wb:
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.data_type == "e":
                            errors[cell.value].append(f"{ws.title}!{cell.coordinate}")
        finally:
            wb.close()

        wb = load_workbook(path, read_only=True)
        try:
            formula_count = sum(
                cell.data_type == "f" for ws in wb for row in ws.iter_rows() for cell in row
            )
        finally:
            wb.close()
        return {
            "status": "errors_found" if errors else "success",
            "total_errors": sum(map(len, errors.values())),
            "error_summary": {
                error: {"count": len(locations), "locations": locations[:20]}
                for error, locations in errors.items()
            },
            "total_formulas": formula_count,
        }
    except subprocess.TimeoutExpired:
        return {"error": f"LibreOffice recalculation timed out after {timeout} seconds"}
    except Exception as exc:
        return {"error": str(exc)}


def main():
    if len(sys.argv) not in (2, 3):
        print("Usage: python3 recalc.py <excel_file> [timeout_seconds]", file=sys.stderr)
        sys.exit(1)
    try:
        timeout = int(sys.argv[2]) if len(sys.argv) == 3 else 30
    except ValueError:
        print(json.dumps({"error": "Timeout must be an integer number of seconds"}))
        sys.exit(1)
    result = recalc(sys.argv[1], timeout)
    print(json.dumps(result, indent=2))
    if "error" in result:
        sys.exit(1)


if __name__ == "__main__":
    main()
