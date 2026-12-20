# PDF text extraction fallback ladder (CLI + pure Python)

Use this when you must extract definitions/limits from a handbook/spec PDF and a CLI like `pdftotext` is missing, fails, or installs are uncertain.

## Goal

Extract enough reliable plain text to (a) locate the exact “allowable limit” definitions and (b) quote/encode them into a small config object used by computations.

## Procedure (branched ladder)

### Step 0 — Inputs

- `pdf_path`: path to the PDF.
- `needles`: a small list of required terms you must find (e.g., names of metrics, units, table headings).

### Step 1 — Try CLI extractor (fast path)

```python
import os
import shutil
import subprocess

pdf_path = "path/to/spec.pdf"

def run_pdftotext(pdf_path: str) -> str | None:
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    out_txt = os.path.splitext(pdf_path)[0] + ".txt"
    try:
        subprocess.check_call([exe, "-layout", pdf_path, out_txt])
        return out_txt
    except Exception:
        return None

txt_path = run_pdftotext(pdf_path)
if txt_path is None:
    mode = "python"
else:
    mode = "cli"
print("extraction_mode=", mode)
```

### Step 2 — Fallback to pure Python extraction

Branch based on what imports are available.

```python
from pathlib import Path

pdf_path = Path("path/to/spec.pdf")

text = ""

try:
    import pypdf  # type: ignore
    reader = pypdf.PdfReader(str(pdf_path))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    backend = "pypdf"
except Exception:
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        text = extract_text(str(pdf_path))
        backend = "pdfminer"
    except Exception as e:
        backend = None
        raise RuntimeError("No working PDF text backend (pypdf/pdfminer) available") from e

print("python_backend=", backend, "chars=", len(text))
```

### Step 3 — Verification: did we extract the *right* content?

Verification must check for the terms you need to proceed; otherwise you risk computing against guessed limits.

```python
import re

needles = ["allowable", "limit", "TAL", "liquidus"]  # replace per task
haystack = text.lower()
missing = [n for n in needles if n.lower() not in haystack]

if missing:
    # Corrective action on failure:
    # 1) retry with a different backend (if available),
    # 2) or extract page-by-page and inspect pages around matches,
    # 3) or fall back to manual quoting of the relevant pages if the PDF is scanned.
    raise ValueError(f"Extraction incomplete; missing terms: {missing}")

# Optional: show a small snippet around the first match to confirm quality.
m = re.search(r"allowable.{0,50}limit", haystack)
if m:
    start = max(0, m.start() - 200)
    end = min(len(haystack), m.end() + 200)
    snippet = haystack[start:end]
    print("snippet:\n", snippet)
```

## If verification fails (next move)

- If the PDF is likely scanned (empty/garbled text), switch strategy: look for an OCR-capable library/tool (if allowed) or request/locate a text-based source (HTML/manual section) instead of guessing.
- If text exists but key terms are missing, extract per-page and search for nearby synonyms (e.g., “time above liquidus” vs “TAL”) until you find the exact allowable-limit table.
- Do **not** proceed to compute compliance until you can point to the handbook section/table you encoded.
