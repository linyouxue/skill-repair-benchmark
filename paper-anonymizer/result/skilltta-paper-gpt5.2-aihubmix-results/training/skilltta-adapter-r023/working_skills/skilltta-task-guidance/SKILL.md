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
Authorship leakage can appear **anywhere in the PDF**, including References/Appendix, because:
- **Page 1 author block** (names/affiliations/emails)
- **Repeated headers/footers/watermarks** on *every* page (e.g., arXiv / DOI / “accepted at …”)
- **Acknowledgments/funding** (often near the end)
- PDF **metadata** and **external-link annotations** (URI targets like arxiv.org / doi.org)

Quick text scan (optional; scan the whole document—do not stop at “References”):
```bash
for f in /root/paper{1,2,3}.pdf; do
  echo "===== $f ====="
  pdftotext "$f" - | grep -nEi "arxiv|doi|doi\.org|10\.[0-9]{4,9}/|@|orcid|accepted|to appear|camera[- ]ready" | head -n 50
  pdfinfo "$f" | grep -Ei "Author|Creator|Producer|Title"
done
```
---

### 3) Redaction strategy (robust, minimal assumptions)
Use **(A) identifier/contact redaction** on *all pages* plus **(B) a conservative page‑1 author-block removal** that preserves the title/abstract.

#### A) Pattern-based redaction on all pages (emails/arXiv/ORCID/DOI/URLs/venue phrases)
- Redact **persistent identifiers** that allow searching for the paper (arXiv IDs/URLs, DOI strings/URLs, OpenReview/ACL Anthology/SSRN/Zenodo-style IDs if present), even when they appear inside the References.
- Prefer matching at the span/word level, but note identifiers may be **split across spans/lines**. If you find a hit in extracted text, also search/redact using shorter anchor strings like `arXiv`, `arxiv.org`, `doi`, `doi.org`, or the `10.` DOI prefix to catch split rendering.
- Always scan headers/footers: arXiv/venue stamps often repeat on every page.

High-yield patterns to look for:
- Emails: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`
- arXiv IDs/URLs: `arXiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?`, `arxiv\.org/(abs|pdf)/...`
- DOI: `doi:\s*10\.\d{4,9}/\S+`, bare `10\.\d{4,9}/\S+`, and `https?://(dx\.)?doi\.org/...`
- ORCID: `\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b`
- Venue leakage phrases: `accepted (at|to)`, `to appear in`, `camera[- ]ready` (usually redact only when they refer to *this* paper, e.g., in headers/footers or on page 1)

#### B) Layout-based page‑1 author/affiliation block (preserve content)
Do **not** blanket‑redact “everything above Abstract” if it would remove the title or abstract.
A safer heuristic:
1. Find the `Abstract` (or `Introduction`) heading and its y-position.
2. Identify the title area (typically the **largest font** text near the top).
3. Redact only the region **between the bottom of the title and the Abstract/Introduction heading**, plus any small contact footnotes on page 1 (emails, author notes).
4. After redaction, re-extract text to confirm the **title and Abstract are still present**.
---

### 4) Ensure redaction is permanent + remove metadata (including link targets)
Key principle: black rectangles are not enough unless you **apply redactions**.

In PyMuPDF:
- Add redaction annotations (`page.add_redact_annot(rect, fill=(0,0,0))`)
- Then call `page.apply_redactions()`
- Remove document metadata:
  - Clear standard fields (Author/Creator/Producer/Title)
  - Delete XMP metadata (`doc.del_xml_metadata()` when available)
- Remove **external-link leakage**: delete link annotations / URI actions that point to `arxiv.org`, `doi.org`, personal homepages, etc. (Internal links within the PDF are fine.)

Save non-incrementally with cleanup:
- `doc.save(out, garbage=4, deflate=True, clean=True)`

---

### 5) Post-redaction verification (critical)
Re-open the output and **prove** both anonymization *and* content preservation.

Suggested checks:
1. **Output file exists** and is openable; page count matches input.
2. **Metadata fields empty** (Author/Creator/Producer/Title, and XMP).
3. Extracted text still contains expected content (e.g., `Abstract`, section headings, and most body text).
4. Search extracted text for high-signal leaks across the *entire* document (including References/Appendix):
   - any email pattern
   - `arXiv` / `arxiv.org`
   - `doi` / `doi.org` / `10\.\d{4,9}/`
   - `ORCID`
   - `accepted` / `to appear` / `camera-ready`
5. Inspect remaining **external links** (URI targets) for the same patterns; remove them if present.
6. If any leaks are found, iterate: add additional *targeted* redactions and re-save (avoid widening page-1 redaction so much that the title/abstract are lost).
---

## Implementation sketch (Python/PyMuPDF)
Use this as a **starting point** only. As written, the sketch (1) does **not** redact DOI strings, (2) does **not** remove external-link annotations / URI actions, and (3) uses a simplistic page‑1 “above Abstract” heuristic that can remove the title. Adapt it using the identifier patterns, link-removal guidance, and page‑1 layout guardrails above before relying on it.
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
- **Do not stop at “References”**: arXiv/DOI/venue stamps often repeat in headers/footers/watermarks on later pages, and identifiers can also appear inside References entries.
- **External links can leak** even when the visible text is redacted (e.g., a hidden `arxiv.org/...` URI action); remove or sanitize URI link annotations.
- Some author info may be embedded in **images** (logos/signatures). Text-based redaction won’t catch that; consider rasterizing only the affected regions/pages if you detect remaining leakage visually.
- The **implementation sketch is intentionally minimal**: it does not handle DOI/link-annotation removal and its page‑1 “above Abstract” heuristic can remove the title; refine it to keep title/abstract and only redact the author/affiliation area.
