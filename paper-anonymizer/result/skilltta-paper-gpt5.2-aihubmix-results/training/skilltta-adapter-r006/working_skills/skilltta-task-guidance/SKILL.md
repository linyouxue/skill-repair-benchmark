---
name: skilltta-task-guidance
---

## Goal
Anonymize academic PDFs for blind review by **permanently redacting** (not merely covering) any authorship-revealing content:
- author names, emails, affiliations, ORCIDs, lab names
- arXiv identifiers/URLs
- “accepted at/to appear in …” / camera-ready venue identifiers
- PDF metadata (Author/Creator/Title fields, XMP metadata)

This guidance emphasizes **(1) validate inputs, (2) perform robust redaction, (3) verify outputs**, mirroring patterns from the provided examples (precondition checks + safe processing + postcondition checks).

---

## Recommended tooling
- **PyMuPDF** (`fitz`) for reliable text extraction and true redaction.
- Optional CLI helpers for inspection:
  - `pdftotext` (quick grep-able text)
  - `pdfinfo` (metadata)

---

## Procedure (batch-friendly)
### 1) Validate inputs / create outputs directory
Patterns taken from “file exists / type checks” examples:
- Ensure each input PDF exists and is readable.
- Ensure output directory exists.
- Fail fast (raise/stop) if prerequisites are missing.

Terminal quick check:
```bash
ls -l /root/paper{1,2,3}.pdf
mkdir -p /root/redacted
```

---

### 2) Inspect likely leakage locations (fast triage)
Authorship leakage is usually concentrated in:
- **Page 1 top area** (authors/affiliations/emails)
- **Footers/headers** (arXiv stamp, “accepted at …”)
- **Last page** (acknowledgments, funding)
- PDF **metadata**

Quick text scan (optional):
```bash
for f in /root/paper{1,2,3}.pdf; do
  echo "===== $f ====="
  pdftotext "$f" - | grep -nEi "arxiv|@|orcid|accepted|to appear|university|department|lab|institute" | head
  pdfinfo "$f" | grep -Ei "Author|Creator|Producer|Title"
done
```

---

### 3) Redaction strategy (robust, minimal assumptions)
Use two complementary approaches:

#### A) Pattern-based text redaction (emails/arXiv/ORCID/URLs/venue phrases)
Instead of relying only on `page.search_for("literal")`, parse spans and match with regex, then redact the span bounding boxes.

High-yield regex patterns:
- Emails: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`
- arXiv IDs/URLs: `arXiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?` and `arxiv\.org/(abs|pdf)/...`
- ORCID: `\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b`
- Venue leakage phrases (apply carefully): `accepted (at|to)`, `to appear in`, `camera[- ]ready`, `proceedings of` (often only redact when near first-page footer/header)

#### B) Layout-based “author block” redaction on page 1
Even if you don’t know the authors’ names, you can safely remove the typical author region:
- On **page 1**, find the y-position of the “Abstract” heading (or similar), then redact most text **above** it excluding the title line if desired.
- This catches affiliations/names even if they don’t match regex.

Practical heuristic:
1. Locate the first occurrence of `"Abstract"` on page 1 and get its top y coordinate.
2. Redact text blocks whose bounding boxes are **above** that y coordinate (possibly with a small margin), but optionally keep the top-most large-font title block.

This method is resilient to unknown names and many formatting variations.

---

### 4) Ensure redaction is permanent + remove metadata
Key principle: black rectangles are not enough unless you **apply redactions**.

In PyMuPDF:
- Add redaction annotations (`page.add_redact_annot(rect, fill=(0,0,0))`)
- Then call `page.apply_redactions()`
- Remove metadata:
  - `doc.set_metadata({k:"" for k in doc.metadata})`
  - `doc.del_xml_metadata()` (if present)

Save non-incrementally with cleanup:
- `doc.save(out, garbage=4, deflate=True, clean=True)`

---

### 5) Post-redaction verification (critical)
Borrowing the “schema validation / return empty list on failure” mindset: re-open the output and **prove** anonymization.

Suggested checks:
1. **Output file exists** and is openable.
2. **Metadata fields empty** (Author/Creator/etc.).
3. Grep extracted text for high-signal leaks:
   - any email pattern
   - `arXiv` / `arxiv.org`
   - `ORCID`
   - `accepted` / `to appear`
4. If any are found, iterate: add additional redactions and re-save.

Example verify loop idea:
- Extract text from redacted PDF and run the same regex suite.
- Compare with input hits (ideally output has zero hits for leakage patterns).

---

## Implementation sketch (Python/PyMuPDF)
Use this as a template for a robust anonymization script.

```python
import os, re
import fitz  # PyMuPDF

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ARXIV_RE = re.compile(r"\barXiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?\b|arxiv\.org/(abs|pdf)/\S+", re.I)
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")
VENUE_RE = re.compile(r"\b(accepted (at|to)|to appear in|camera[- ]ready)\b", re.I)

LEAK_RES = [EMAIL_RE, ARXIV_RE, ORCID_RE, VENUE_RE]

def redact_by_regex_spans(page, regexes):
    d = page.get_text("dict")
    for block in d.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                s = span.get("text", "")
                if not s.strip():
                    continue
                if any(r.search(s) for r in regexes):
                    r = fitz.Rect(span["bbox"])
                    page.add_redact_annot(r, fill=(0, 0, 0))

def redact_author_block_page1(page):
    # Find 'Abstract' position; redact most content above it.
    abstract_rects = page.search_for("Abstract")
    if not abstract_rects:
        return
    y_cut = min(r.y0 for r in abstract_rects)

    d = page.get_text("dict")
    for block in d.get("blocks", []):
        bbox = block.get("bbox", None)
        if not bbox:
            continue
        r = fitz.Rect(bbox)
        if r.y1 <= y_cut - 2:
            # Optionally avoid redacting the very top title line by heuristics (font size etc.).
            page.add_redact_annot(r, fill=(0, 0, 0))

def clear_metadata(doc):
    md = doc.metadata or {}
    doc.set_metadata({k: "" for k in md.keys()})
    try:
        doc.del_xml_metadata()
    except Exception:
        pass

def anonymize_pdf(in_path, out_path):
    if not os.path.isfile(in_path):
        raise FileNotFoundError(in_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    doc = fitz.open(in_path)

    clear_metadata(doc)

    for i, page in enumerate(doc):
        redact_by_regex_spans(page, LEAK_RES)
        if i == 0:
            redact_author_block_page1(page)

    for page in doc:
        page.apply_redactions()

    doc.save(out_path, garbage=4, deflate=True, clean=True)
    doc.close()

def verify_pdf(path):
    doc = fitz.open(path)
    md = doc.metadata or {}
    # Minimal metadata checks
    for k in ("author", "creator", "producer", "title"):
        if md.get(k):
            return False, f"metadata not cleared: {k}={md.get(k)!r}"

    text = "\n".join(page.get_text("text") for page in doc)
    doc.close()

    for r in LEAK_RES[:3]:  # emails/arxiv/orcid are high-signal
        if r.search(text):
            return False, f"leak still present: {r.pattern}"
    return True, "ok"

# Batch
for idx in [1, 2, 3]:
    inp = f"/root/paper{idx}.pdf"
    out = f"/root/redacted/paper{idx}.pdf"
    anonymize_pdf(inp, out)
    ok, msg = verify_pdf(out)
    if not ok:
        raise RuntimeError(f"Verification failed for {out}: {msg}")
```

---

## Notes / pitfalls
- **Redaction must be applied** (`apply_redactions`) or the original text may remain extractable.
- Some author info may be embedded in **images** (logos/signatures). Text-based redaction won’t catch that; consider rasterizing affected regions/pages if you detect remaining leakage visually.
- Venue terms like “Proceedings of …” appear in references; prefer redacting venue phrases mainly on page 1 headers/footers rather than globally.
