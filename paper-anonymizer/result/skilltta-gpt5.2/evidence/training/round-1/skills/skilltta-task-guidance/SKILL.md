---
name: skilltta-task-guidance
---

## Robust PDF anonymization/redaction workflow (terminal + Python)

### 0) Principles (avoid “fake” redaction)
- **Overlaying black rectangles is not sufficient** if the underlying text remains extractable.
- Use **true redaction** (remove content streams) via a redaction engine (e.g., PyMuPDF’s `add_redact_annot` + `apply_redactions`) and **sanitize metadata**.
- After redaction, **verify** by re-extracting text and metadata using **more than one extractor**.

---

### 1) Validate inputs + prepare outputs (pattern: fail fast)
**Transferable pattern:** explicitly validate file existence/types and create output directories before processing.

- Check each input PDF exists and is readable.
- Create output directory.
- Process files one-by-one; on error, raise or record which file failed.

---

### 2) Quick inspection to locate identity leaks (pattern: extract → detect)
Use terminal tools to spot likely leaks before coding the redaction rules.

**Metadata inspection**
```bash
pdfinfo input.pdf | sed -n '1,80p'
exiftool -a -G1 -s input.pdf | sed -n '1,160p'
strings -n 8 input.pdf | grep -Ei 'arxiv|orcid|@|university|accepted|proceedings|camera-?ready|author' | head
```

**Text extraction for searching**
```bash
pdftotext input.pdf - | sed -n '1,160p'
pdftotext input.pdf - | grep -Ein 'arxiv|orcid|@|https?://|accepted|university|institute|department|lab(oratory)?'
```

**Common leak patterns to detect**
- Emails: `\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b`
- arXiv identifiers/URLs:
  - `\barXiv:\s*\d{4}\.\d{4,5}(v\d+)?\b`
  - `arxiv\.org/(abs|pdf)/\d{4}\.\d{4,5}(v\d+)?`
- ORCID: `\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b`
- Venue banners: “Accepted at …”, “To appear in …”, “Proceedings of …”, “Camera-ready …”.
- First page author block (names, affiliations), acknowledgments/funding.

---

### 2.5) Important pitfall: PDF text isn’t “plain text” (avoid under-redaction)
Many under-redaction failures happen because the visible text **does not match** the ASCII string you search for.

**Common causes**
- **Ligatures**: `ﬁ` `ﬂ` `ﬀ` `ﬃ` `ﬄ` (may not match `fi`, `fl`, `ff`, ...)
- **Unicode dashes**: `‐` `‑` `–` `—` `−` (may not match `-`)
- **Non-breaking spaces**: `\u00A0` (may not match regular spaces)
- **Curly quotes**: `’` `“”` (may not match `'` `"`)
- **Line-break hyphenation** (a URL/identifier broken across lines)

**Practical implication**
- Do **not** rely on a single literal `page.search_for("...")` call.
- Normalize and try **variants**, and/or use **word/line reconstruction** (with coordinates) to match across tokenization and punctuation differences.

---

### 3) Redaction strategy (pattern: combine rules + verification)
Use a layered approach:

1. **Targeted phrase redaction (high precision)**
   - Specific strings discovered from inspection (author names, institutions, lab names, project URLs, arXiv links/IDs, venue banners).
   - Use **variant/normalized search** so text encoding differences don’t cause misses.

2. **Pattern-based redaction (high confidence patterns)**
   - Emails, ORCID, arXiv URLs/IDs.
   - Prefer **word/line-based regex mapping** (extract words with coordinates, reconstruct a normalized line, regex-match, then redact the matched word boxes).
   - This is more robust than literal `search_for` and can catch patterns split across words.

3. **Structural redaction for high-risk zones (blind review)**
   - If author/affiliation block isn’t reliably searchable, redact a **region** on page 1 where it appears.
   - Redact “Acknowledgments” section region if it includes grants/institutions.

4. **Do not blanket-skip the References**
   - A common mistake is: “stop redacting after the References page.” This can miss leaks in appendices, footers, or headers.
   - Instead:
     - Apply **high-confidence global rules** (emails / ORCID / arXiv IDs / explicit submission IDs / personal URLs) **to all pages**.
     - Avoid **low-confidence** rules like single surnames or partial-name matching, especially in References.

---

### 4) Python implementation template (PyMuPDF for content + pikepdf for metadata)
**Transferable patterns**
- Guardrails (`os.path.isfile`, `try/except`, clear errors).
- Deterministic outputs (explicit save options, cleanup).
- **Robust matching** (Unicode normalization + dash/ligature variants + word/line regex).

```python
import os
import re
import unicodedata
import subprocess
from pathlib import Path

import fitz  # PyMuPDF
import pikepdf

# -----------------------------
# High-confidence leak regexes
# -----------------------------
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")

# Allow optional whitespace around separators so tokenization/line-wrapping still matches.
ARXIV_RE = re.compile(
    r"(arxiv\.org\s*/\s*(abs|pdf)\s*/\s*\d{4}\.\d{4,5}(v\d+)?)"
    r"|(\barxiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?\b)",
    re.I,
)

# Optional: submission/identifier-like patterns you might encounter.
# Keep these narrow to avoid over-redaction.
SUBMISSION_ID_HINT_RE = re.compile(r"\b(id|paper|submission)\s*[:#]\s*\w{3,}\b", re.I)


# -----------------------------
# Normalization utilities
# -----------------------------
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2212\uFE58\uFE63\uFF0D"
_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


def norm_text(s: str) -> str:
    """Normalize text for matching (dashes, spaces, ligatures, Unicode form).

    Important: normalization is for *detection/matching*; redaction is done by
    redacting the corresponding word rectangles.
    """
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u00a0", " ")  # NBSP -> space
    s = s.replace("\u200b", "")   # zero-width space
    for d in _DASHES:
        s = s.replace(d, "-")
    for lig, exp in _LIGATURES.items():
        s = s.replace(lig, exp)
    return s


def make_search_variants(s: str):
    """Generate common variants so literal search doesn't miss due to encoding."""
    base = norm_text(s)
    variants = {s, base, s.strip(), base.strip()}

    # Case variants (search may be case-sensitive depending on extractor)
    variants |= {base.lower(), base.upper()}

    # Common dash variants
    for d in ["-", "‐", "‑", "–", "—", "−"]:
        variants.add(base.replace("-", d))

    # Space vs NBSP
    variants.add(base.replace(" ", "\u00a0"))

    # Curly quotes variants
    variants.add(base.replace("'", "’"))
    variants.add(base.replace('"', "“").replace('"', "”"))

    # Try re-ligaturing common sequences (helps when extractor preserves ligatures)
    variants.add(base.replace("fi", "ﬁ").replace("fl", "ﬂ"))

    return [v for v in variants if v]


def _sanitize_metadata(in_pdf: str, out_pdf: str):
    with pikepdf.open(in_pdf) as pdf:
        # Clear classic docinfo
        pdf.docinfo.clear()
        # Clear XMP metadata if present
        try:
            xmp = pdf.open_metadata(set_pikepdf_as_editor=False)
            xmp.clear()
        except Exception:
            pass
        # Remove attachments (embedded files) if any
        try:
            if "/Names" in pdf.Root and "/EmbeddedFiles" in pdf.Root["/Names"]:
                del pdf.Root["/Names"]["/EmbeddedFiles"]
        except Exception:
            pass
        pdf.save(out_pdf)


def _search_flags_variants():
    """Try multiple flag sets to mitigate dehyphenation/spacing issues."""
    dehy = getattr(fitz, "TEXT_DEHYPHENATE", 0)
    inhibit_spaces = getattr(fitz, "TEXT_INHIBIT_SPACES", 0)
    # Use a small set of variants to avoid excessive work.
    return [
        (0, lambda s: s),
        (dehy, lambda s: s),
        (dehy | inhibit_spaces, lambda s: s.replace(" ", "")),
    ]


def _redact_by_literal_search(doc: fitz.Document, literals):
    """Literal redaction with normalization/variants to reduce missed matches."""
    flag_sets = _search_flags_variants()
    for page in doc:
        for s in literals:
            if not s:
                continue
            for q in make_search_variants(s):
                for flags, transform in flag_sets:
                    qq = transform(q)
                    if not qq:
                        continue
                    for rect in page.search_for(qq, quads=False, flags=flags):
                        page.add_redact_annot(rect, fill=(0, 0, 0))


def _iter_lines_as_words(page: fitz.Page):
    """Yield lines as ordered word records.

    Each word record: (rect, raw_word, norm_word)
    """
    words = page.get_text("words")  # x0, y0, x1, y1, word, block, line, wordno
    # Sort by block, line, then x coordinate for reading order.
    words.sort(key=lambda w: (w[5], w[6], w[0]))

    cur_key = None
    cur = []
    for x0, y0, x1, y1, w, block, line, _wordno in words:
        key = (block, line)
        if cur_key is None:
            cur_key = key
        if key != cur_key:
            yield cur
            cur = []
            cur_key = key
        rect = fitz.Rect(x0, y0, x1, y1)
        cur.append((rect, w, norm_text(w)))
    if cur:
        yield cur


def _build_index(line_words):
    """Build a normalized line string and map each word to char spans."""
    parts = []
    spans = []
    pos = 0
    for i, (rect, raw, nw) in enumerate(line_words):
        if i:
            parts.append(" ")
            pos += 1
        start = pos
        parts.append(nw)
        pos += len(nw)
        end = pos
        spans.append((start, end, rect))
    return "".join(parts), spans


def _rect_union(rects):
    r = None
    for rr in rects:
        r = rr if r is None else (r | rr)
    return r


def _redact_by_line_regex(doc: fitz.Document, regexes):
    """Regex redaction by reconstructing lines from words.

    This catches patterns that are split across tokens (e.g., "arXiv:" + "2401.01234")
    and is resilient to Unicode dash/ligature variations via `norm_text`.
    """
    for page in doc:
        lines = list(_iter_lines_as_words(page))

        # (A) Single-line matches
        for line_words in lines:
            line_s, spans = _build_index(line_words)
            for rx in regexes:
                for m in rx.finditer(line_s):
                    hit_rects = [
                        rect for (a, b, rect) in spans
                        if not (b <= m.start() or a >= m.end())
                    ]
                    if hit_rects:
                        page.add_redact_annot(_rect_union(hit_rects), fill=(0, 0, 0))

        # (B) Two-line window (helps when URLs/IDs wrap to the next line)
        for i in range(len(lines) - 1):
            combined = lines[i] + lines[i + 1]
            comb_s, spans = _build_index(combined)
            for rx in regexes:
                for m in rx.finditer(comb_s):
                    hit_rects = [
                        rect for (a, b, rect) in spans
                        if not (b <= m.start() or a >= m.end())
                    ]
                    if hit_rects:
                        page.add_redact_annot(_rect_union(hit_rects), fill=(0, 0, 0))


def redact_pdf(in_path: str, out_path: str, extra_literals=None):
    extra_literals = extra_literals or []

    if not isinstance(in_path, str) or not os.path.isfile(in_path):
        raise ValueError(f"Missing input PDF: {in_path}")

    Path(os.path.dirname(out_path)).mkdir(parents=True, exist_ok=True)

    # 1) Work on a temp sanitized-metadata copy first
    tmp_meta = out_path + ".tmp_meta.pdf"
    _sanitize_metadata(in_path, tmp_meta)

    # 2) Content redaction
    doc = fitz.open(tmp_meta)

    # (A) High-precision literals found during inspection (names, affiliations, banners)
    _redact_by_literal_search(doc, extra_literals)

    # (B) High-confidence regexes (run across ALL pages; don't skip References)
    _redact_by_line_regex(doc, [EMAIL_RE, ORCID_RE, ARXIV_RE, SUBMISSION_ID_HINT_RE])

    # Apply all redactions irreversibly
    for page in doc:
        page.apply_redactions(images=getattr(fitz, "PDF_REDACT_IMAGE_REMOVE", 2))

    # Save with garbage collection to drop orphaned objects
    doc.save(out_path, garbage=4, deflate=True, clean=True)
    doc.close()

    # Cleanup
    try:
        os.remove(tmp_meta)
    except OSError:
        pass


def _extract_text_pymupdf(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    try:
        return "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


def _extract_text_pdftotext(pdf_path: str) -> str:
    """Second extractor: catches cases where different engines normalize text differently."""
    try:
        p = subprocess.run(
            ["pdftotext", pdf_path, "-"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return p.stdout or ""
    except FileNotFoundError:
        return ""  # pdftotext not available


def verify_redaction(pdf_path: str):
    """Post-check using multiple text extraction engines.

    Return a list of leak labels found. Treat any non-empty list as failure.
    """
    texts = [
        _extract_text_pymupdf(pdf_path),
        _extract_text_pdftotext(pdf_path),
    ]
    combined = "\n".join(t for t in texts if t)
    combined = norm_text(combined)

    checks = [
        ("email", EMAIL_RE),
        ("orcid", ORCID_RE),
        ("arxiv", ARXIV_RE),
    ]

    leaks = [name for (name, rx) in checks if rx.search(combined)]
    return leaks
```

**Notes you can adapt per paper**
- If the first page author block isn’t reliably searchable, add a **region redaction** on page 1 (e.g., top section) using `page.add_redact_annot(Rect(...))`.
- If a leak is visible but `search_for` returns 0:
  - copy the extracted string from **both** `pdftotext` and PyMuPDF extraction and add as literals,
  - try normalized/variant literal search,
  - or use the line/word regex mapping shown above.
- If the PDF contains link annotations with identifying URLs, inspect `page.get_links()` and consider removing or redacting those link regions.
- If the PDF is scanned (images only), you must redact image regions; PyMuPDF redaction supports image removal, but you may need manual region boxes.

---

### 5) Verification checklist (pattern: re-run detectors on outputs)
After creating outputs:

**Text verification (two engines)**
```bash
pdftotext redacted.pdf - | grep -Ein 'arxiv|@|orcid|accepted|university|institute|department' && echo "LEAK" || echo "OK"
python - <<'PY'
import sys
from pathlib import Path
import fitz
p=sys.argv[1]
d=fitz.open(p)
print(('arxiv' in ('\n'.join([pg.get_text('text') for pg in d])).lower()))
d.close()
PY redacted.pdf
```

**Metadata verification**
```bash
exiftool -a -G1 -s redacted.pdf | grep -Ei 'Author|Creator|Producer|Title|Subject'
```

If leaks remain:
- Add the exact strings (and close variants) to the **literal** redaction list.
- Or add a narrow **regex** / **region redaction** for the specific page area.
- Re-run verification until clean.

---

### 6) Operational tips
- Prefer producing outputs in a new directory and keep originals untouched.
- Keep a small log: what patterns were found and what was redacted.
- Run verification as an automated step and fail if leaks are detected.
