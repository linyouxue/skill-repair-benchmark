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
exiftool -a -G1 -s input.pdf | sed -n '1,200p'
```

**Lightweight string scan (catches some embedded identifiers even when text extraction is weird)**
```bash
strings -n 8 input.pdf | grep -Ei 'arxiv|orcid|openreview|easychair|cmt|doi|10\.|aclanthology|@|university|institute|department|accepted|to appear|camera-?ready|manuscript|submission|paper id|copyright' | head
```

**Text extraction for searching**
```bash
pdftotext input.pdf - | sed -n '1,200p'
pdftotext input.pdf - | grep -Ein 'arxiv|orcid|openreview|doi:|\b10\.[0-9]{4,9}/|aclanthology|@|https?://|accepted\s+(at|to)|to\s+appear\s+in|camera-?ready|manuscript|submission|paper\s*(id|#)' | head -n 50
```

**Common leak patterns to detect**
- Emails: `\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b`
- arXiv identifiers/URLs:
  - `\barXiv:\s*\d{4}\.\d{4,5}(v\d+)?\b`
  - `arxiv\.org/(abs|pdf)/\d{4}\.\d{4,5}(v\d+)?`
  - (older arXiv IDs) `arXiv:\s*[a-z-]+(\.[A-Za-z-]+)?/\d{7}(v\d+)?`
- ORCID: `\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b` or `orcid.org/0000-...`
- Venue/publication banners (often in header/footer): “Accepted at …”, “To appear in …”, “Camera-ready …”, DOI lines.
- First page author block (names, affiliations, contact), acknowledgments/funding.

---

### 2.5) Important pitfall: PDF text isn’t “plain text” (avoid under-redaction)
Many under-redaction failures happen because the visible text **does not match** the ASCII string you search for.

**Common causes**
- **Ligatures**: `ﬁ` `ﬂ` `ﬀ` `ﬃ` `ﬄ` (may not match `fi`, `fl`, `ff`, ...)
- **Unicode dashes**: `‐` `‑` `–` `—` `−` (may not match `-`)
- **Non-breaking / thin spaces**: `\u00A0`, `\u202F`, `\u2009` (may not match regular spaces)
- **Soft hyphen / discretionary hyphen**: `\u00AD` (can appear inside wrapped URLs/IDs)
- **Line-break hyphenation**: an identifier may be split across lines with hyphens inserted/removed.
- **Line wraps in URLs/DOIs/IDs**: `https://...` or `10.1234/...` broken across 2–4 lines.

**Practical implication**
- Do **not** rely on a single literal `page.search_for("...")` call.
- Prefer:
  1) normalization + variant generation, and
  2) **word/line reconstruction with coordinates** (regex → rectangles), and
  3) a **targeted region/block redaction** for the first-page author/affiliation area when text matching is unreliable.

---

### 3) Redaction strategy (pattern: combine rules + verification)
Use a layered approach:

1. **Front-matter author/affiliation removal (high impact, low brittleness)**
   - For blind review, you almost always need to anonymize the first page author block.
   - Robust approach: redact *blocks* in the top portion of page 1 that contain emails / ORCID / affiliation keywords.
   - Fallback: a carefully chosen **region redaction** band (preview and tune so you keep the title/abstract).

2. **Pattern-based redaction (high confidence)**
   - Emails, ORCID, arXiv IDs/URLs are high-confidence identity leaks.
   - Use **word/line-based regex mapping** so patterns split across tokens/line breaks are still found.
   - Use a **multi-line window** (e.g., up to 4 lines) for wrapped URLs.

3. **Header/footer / publication-banner cleanup (scoped rules)**
   - DOIs, “Accepted at …”, camera-ready statements, manuscript IDs are often confined to margins.
   - Apply these regexes in **header/footer clips** (top/bottom bands) to avoid destroying normal citation content.

4. **Do not blanket-skip the References**
   - Skipping References can miss leaks in appendices, running headers/footers, or post-References sections.
   - Instead:
     - Apply **high-confidence global rules** (emails / ORCID / arXiv IDs / explicit review-management IDs) to *all pages*.
     - Avoid low-confidence rules like single surnames or partial-name matching, especially in References.

5. **Always verify (and iterate)**
   - After saving, re-extract text using **two different extractors**.
   - If anything remains, add a narrow rule (literal/regex/region) and repeat.

---

### 4) Python implementation template (PyMuPDF for content + pikepdf for metadata)
**Transferable patterns**
- Guardrails (`os.path.isfile`, `try/except`, clear errors).
- Deterministic outputs (explicit save options, cleanup).
- **Robust matching** (Unicode normalization + dash/ligature variants + multi-line regex→bbox mapping).
- Reduce over-redaction: **redact per-word rectangles** (with small padding) instead of unioning a huge bounding box.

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

# ORCID can appear as plain ID or as a URL.
ORCID_RE = re.compile(
    r"(?:orcid\.org\s*/\s*)?\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b",
    re.I,
)

# arXiv: new style (YYYY.NNNNN) and old style (cs.CL/0601001)
_ARXIV_ID = r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Za-z-]+)?/\d{7})"
ARXIV_RE = re.compile(
    rf"(?:arxiv\.org\s*/\s*(?:abs|pdf)\s*/\s*{_ARXIV_ID}(?:v\d+)?)"
    rf"|(?:\barxiv\s*:\s*{_ARXIV_ID}(?:v\d+)?\b)",
    re.I,
)

# -----------------------------
# Scoped (margin/front-matter) patterns
# Apply in header/footer clips or only on early pages to avoid harming References.
# -----------------------------
DOI_RE = re.compile(r"\b10\.\d{4,9}\s*/\s*[-._;()/:A-Z0-9]+\b", re.I)
OPENREVIEW_RE = re.compile(
    r"openreview\.net\s*/\s*(?:forum|pdf)\s*\?\s*id\s*=\s*[A-Za-z0-9_-]+",
    re.I,
)

# Venue/banner leakage: keep narrow (avoid generic 'proceedings of' which appears in citations).
VENUE_BANNER_RE = re.compile(
    r"\b(accepted\s+(?:at|to)\b|to\s+appear\s+in\b|camera[- ]ready\b)\b",
    re.I,
)

# Review-management / manuscript IDs (formats vary); apply only in margins.
MANUSCRIPT_ID_RE = re.compile(
    r"\b(?:manuscript|submission|paper)\s*(?:id|#)?\s*[:#]?\s*[A-Za-z]?\s*[-‑–—]?\s*\d{4,}\b",
    re.I,
)

# Helpful for finding author blocks (page 1 top region). Keep conservative.
AFFIL_HINT_RE = re.compile(
    r"\b(university|institute|department|laboratory|lab\b|school|college|centre|center)\b",
    re.I,
)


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
    """Normalize text for matching.

    Use for detection/matching; actual redaction is performed on rectangles.
    """
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)

    # Remove soft hyphen / zero-width artifacts
    s = s.replace("\u00ad", "")  # soft hyphen
    s = s.replace("\u200b", "")  # zero-width space
    s = s.replace("\ufeff", "")  # BOM

    # Normalize common space variants
    for sp in ("\u00a0", "\u202f", "\u2007", "\u2009", "\u200a"):
        s = s.replace(sp, " ")

    # Normalize dashes
    for d in _DASHES:
        s = s.replace(d, "-")

    # Expand ligatures
    for lig, exp in _LIGATURES.items():
        s = s.replace(lig, exp)

    return s


def make_search_variants(s: str):
    """Generate common variants so literal search doesn't miss due to encoding."""
    base = norm_text(s)
    variants = {s, base, s.strip(), base.strip()}

    # Case variants
    variants |= {base.lower(), base.upper()}

    # Dash variants
    for d in ["-", "‐", "‑", "–", "—", "−"]:
        variants.add(base.replace("-", d))

    # Space vs NBSP
    variants.add(base.replace(" ", "\u00a0"))

    # Curly quotes
    variants.add(base.replace("'", "’"))
    variants.add(base.replace('"', "“"))
    variants.add(base.replace('"', "”"))

    # Re-ligature common sequences (order matters: longer first)
    lig_back = [("ffl", "ﬄ"), ("ffi", "ﬃ"), ("ff", "ﬀ"), ("fi", "ﬁ"), ("fl", "ﬂ")]
    tmp = base
    for seq, lig in lig_back:
        tmp = tmp.replace(seq, lig)
    variants.add(tmp)

    return [v for v in variants if v]


def fuzzy_phrase_regex(phrase: str) -> re.Pattern:
    """Turn a literal phrase into a whitespace-tolerant regex (use full phrases only).

    Good for affiliations / long banners; avoid using for short surnames.
    """
    s = norm_text(phrase).strip()
    s = re.escape(s)
    s = s.replace(r"\ ", r"\s+")
    return re.compile(s, re.I)


# -----------------------------
# Metadata sanitization
# -----------------------------
def _sanitize_metadata(in_pdf: str, out_pdf: str):
    with pikepdf.open(in_pdf) as pdf:
        pdf.docinfo.clear()
        try:
            xmp = pdf.open_metadata(set_pikepdf_as_editor=False)
            xmp.clear()
        except Exception:
            pass

        # Remove embedded files if present
        try:
            if "/Names" in pdf.Root and "/EmbeddedFiles" in pdf.Root["/Names"]:
                del pdf.Root["/Names"]["/EmbeddedFiles"]
        except Exception:
            pass

        pdf.save(out_pdf)


# -----------------------------
# Content redaction helpers
# -----------------------------
def _search_flags_variants():
    """Try multiple flag sets to mitigate dehyphenation/spacing/ligature issues."""
    dehy = getattr(fitz, "TEXT_DEHYPHENATE", 0)
    inhibit_spaces = getattr(fitz, "TEXT_INHIBIT_SPACES", 0)
    preserve_lig = getattr(fitz, "TEXT_PRESERVE_LIGATURES", 0)

    return [
        (dehy, lambda s: s),
        (dehy | preserve_lig, lambda s: s),
        (dehy | inhibit_spaces, lambda s: s.replace(" ", "")),
        (dehy | inhibit_spaces | preserve_lig, lambda s: s.replace(" ", "")),
    ]


def _redact_by_literal_search(doc: fitz.Document, literals):
    """Literal redaction with normalization/variants.

    NOTE: literal search can still miss if the PDF splits the text oddly; use
    regex→bbox mapping as the robust fallback.
    """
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
                    rects = page.search_for(qq, quads=False, flags=flags, hit_max=0)
                    for rect in rects:
                        page.add_redact_annot(rect, fill=(0, 0, 0))


def _iter_lines_as_words(page: fitz.Page, clip=None):
    """Yield (block_id, line_id, line_words).

    Each word record: (rect, raw_word, norm_word)
    """
    flags = getattr(fitz, "TEXT_DEHYPHENATE", 0)
    words = page.get_text("words", flags=flags, clip=clip)

    # words: x0, y0, x1, y1, word, block, line, wordno
    words.sort(key=lambda w: (w[5], w[6], w[0]))

    cur_key = None
    cur = []
    for x0, y0, x1, y1, w, block, line, _wordno in words:
        key = (block, line)
        if cur_key is None:
            cur_key = key
        if key != cur_key:
            yield cur_key[0], cur_key[1], cur
            cur = []
            cur_key = key
        rect = fitz.Rect(x0, y0, x1, y1)
        cur.append((rect, w, norm_text(w)))
    if cur_key is not None and cur:
        yield cur_key[0], cur_key[1], cur


def _build_index(line_words):
    """Build a normalized line string and map each word to char spans."""
    parts = []
    spans = []
    pos = 0
    for i, (rect, _raw, nw) in enumerate(line_words):
        if i:
            parts.append(" ")
            pos += 1
        start = pos
        parts.append(nw)
        pos += len(nw)
        end = pos
        spans.append((start, end, rect))
    return "".join(parts), spans


def _pad_rect(r: fitz.Rect, padx: float = 0.8, pady: float = 0.4) -> fitz.Rect:
    return fitz.Rect(r.x0 - padx, r.y0 - pady, r.x1 + padx, r.y1 + pady)


def _redact_page_by_line_regex(page: fitz.Page, regexes, clip=None, window_lines: int = 4):
    """Regex redaction by reconstructing text from word boxes.

    Key robustness improvements:
    - Uses dehyphenated word extraction.
    - Can match across multiple wrapped lines (window).
    - Redacts per-word rectangles (with small padding) to avoid huge union boxes.
    """
    seen = set()

    def add_rect(rect: fitz.Rect):
        rr = _pad_rect(rect)
        key = (round(rr.x0, 1), round(rr.y0, 1), round(rr.x1, 1), round(rr.y1, 1))
        if key in seen:
            return
        seen.add(key)
        page.add_redact_annot(rr, fill=(0, 0, 0))

    # Group lines by block to reduce cross-column accidental concatenation.
    lines = list(_iter_lines_as_words(page, clip=clip))
    by_block = {}
    for block, line_no, lw in lines:
        by_block.setdefault(block, []).append((line_no, lw))
    for block in by_block:
        by_block[block].sort(key=lambda t: t[0])

    # (A) Single-line matches
    for _block, line_list in by_block.items():
        for _line_no, line_words in line_list:
            line_s, spans = _build_index(line_words)
            for rx in regexes:
                for m in rx.finditer(line_s):
                    for a, b, rect in spans:
                        if b <= m.start() or a >= m.end():
                            continue
                        add_rect(rect)

    # (B) Multi-line window (handles wrapped URLs/IDs)
    if window_lines and window_lines > 1:
        for _block, line_list in by_block.items():
            n = len(line_list)
            for i in range(n):
                combined_words = []
                for j in range(i, min(i + window_lines, n)):
                    combined_words.extend(line_list[j][1])
                comb_s, spans = _build_index(combined_words)
                for rx in regexes:
                    for m in rx.finditer(comb_s):
                        for a, b, rect in spans:
                            if b <= m.start() or a >= m.end():
                                continue
                            add_rect(rect)


def _redact_page1_author_blocks(doc: fitz.Document, top_ratio: float = 0.40):
    """Redact likely author/affiliation blocks on page 1.

    This is a robust default for blind review because it does not depend on
    exact author-name strings.
    """
    if doc.page_count < 1:
        return

    page = doc[0]
    flags = getattr(fitz, "TEXT_DEHYPHENATE", 0)
    top_cut = page.rect.y0 + page.rect.height * top_ratio

    blocks = page.get_text("blocks", flags=flags)
    for b in blocks:
        # tuple: x0, y0, x1, y1, text, block_no, block_type
        x0, y0, x1, y1, text = b[0], b[1], b[2], b[3], b[4]
        if y0 > top_cut:
            continue
        t = norm_text(text)
        if EMAIL_RE.search(t) or ORCID_RE.search(t) or ARXIV_RE.search(t) or AFFIL_HINT_RE.search(t):
            page.add_redact_annot(fitz.Rect(x0, y0, x1, y1), fill=(0, 0, 0))


def _redact_margins(page: fitz.Page, regexes, top_ratio=0.08, bottom_ratio=0.08):
    """Apply regex redaction in header/footer clips."""
    r = page.rect
    header = fitz.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * top_ratio)
    footer = fitz.Rect(r.x0, r.y1 - r.height * bottom_ratio, r.x1, r.y1)
    _redact_page_by_line_regex(page, regexes, clip=header, window_lines=4)
    _redact_page_by_line_regex(page, regexes, clip=footer, window_lines=4)


def _remove_external_links(doc: fitz.Document):
    """Remove link annotations with URIs/files.

    Even if visible text is redacted, a leftover link target may leak information.
    """
    for page in doc:
        for lnk in page.get_links():
            if lnk.get("uri") or lnk.get("file"):
                try:
                    page.delete_link(lnk)
                except Exception:
                    pass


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

    # (A) Robust page-1 anonymization (author/affiliation/contact blocks)
    _redact_page1_author_blocks(doc)

    # (B) High-precision literals discovered during inspection (project URLs, lab names, etc.)
    _redact_by_literal_search(doc, extra_literals)

    # Optional: if a long banner/affiliation string is visible but literal search fails,
    # convert it to a whitespace-tolerant regex and apply via bbox mapping.
    # WARNING: avoid short names/surnames to preserve References.
    extra_rx = [fuzzy_phrase_regex(s) for s in extra_literals if len(norm_text(s)) >= 12 and " " in norm_text(s)]

    for page in doc:
        # (C) Global high-confidence patterns across ALL pages
        _redact_page_by_line_regex(page, [EMAIL_RE, ORCID_RE, ARXIV_RE] + extra_rx, window_lines=4)

        # (D) Margin-only patterns (publication banners, DOI, manuscript IDs)
        _redact_margins(page, [DOI_RE, OPENREVIEW_RE, MANUSCRIPT_ID_RE, VENUE_BANNER_RE])

    # Remove external links (URI targets) as an extra leak-prevention measure
    _remove_external_links(doc)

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


# -----------------------------
# Verification
# -----------------------------
def _extract_text_pymupdf(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    try:
        flags = getattr(fitz, "TEXT_DEHYPHENATE", 0)
        return "\n".join(page.get_text("text", flags=flags) for page in doc)
    finally:
        doc.close()


def _extract_text_pdftotext(pdf_path: str) -> str:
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
        return ""


def verify_redaction(pdf_path: str, must_remove_literals=None):
    """Return a list of leak labels found. Treat any non-empty list as failure."""
    must_remove_literals = must_remove_literals or []

    texts = [
        _extract_text_pymupdf(pdf_path),
        _extract_text_pdftotext(pdf_path),
    ]
    combined = "\n".join(t for t in texts if t)
    combined = norm_text(combined)
    combined = re.sub(r"\s+", " ", combined)

    checks = [
        ("email", EMAIL_RE),
        ("orcid", ORCID_RE),
        ("arxiv", ARXIV_RE),
        ("doi(margins)", DOI_RE),
        ("openreview(margins)", OPENREVIEW_RE),
    ]

    leaks = [name for (name, rx) in checks if rx.search(combined)]

    # Also ensure any hand-identified strings are gone (with variants)
    for lit in must_remove_literals:
        hit = False
        for v in make_search_variants(lit):
            vv = norm_text(v)
            if vv and vv in combined:
                hit = True
                break
        if hit:
            leaks.append(f"literal:{lit}")

    # Link URI check (some leaks only exist as link targets)
    try:
        doc = fitz.open(pdf_path)
        for page in doc:
            for lnk in page.get_links():
                uri = lnk.get("uri") or ""
                uri_n = norm_text(uri)
                if uri and (EMAIL_RE.search(uri_n) or ORCID_RE.search(uri_n) or ARXIV_RE.search(uri_n)):
                    leaks.append("link-uri")
                    raise StopIteration
        doc.close()
    except StopIteration:
        try:
            doc.close()
        except Exception:
            pass

    return sorted(set(leaks))
```

**How to adapt per paper (recommended workflow)**
1. Inspect input with `pdftotext`/`strings` and collect **high-confidence** literals to remove (project URLs, lab names, unique dataset links, etc.).
2. Run `redact_pdf(...)`.
3. Run `verify_redaction(...)` and grep output text again.
4. If a leak is visible but isn’t caught:
   - check if it is in a header/footer (use `_redact_margins` or a small band redaction),
   - or if it is on page 1 (adjust `_redact_page1_author_blocks`’s `top_ratio` or add a region redaction),
   - or if it is a wrapped identifier (increase `window_lines`, add a regex for that specific pattern).

---

### 5) Verification checklist (pattern: re-run detectors on outputs)
After creating outputs:

**Text verification (two engines)**
```bash
pdftotext redacted.pdf - | grep -Ein 'arxiv|@|orcid|openreview|\b10\.[0-9]{4,9}/|accepted\s+(at|to)|to\s+appear\s+in|camera-?ready|manuscript|submission|paper\s*(id|#)' && echo "LEAK" || echo "OK"
```

**Link-target verification (URI actions can leak even if text is redacted)**
```bash
python - <<'PY'
import fitz, re
p='redacted.pdf'
rx=re.compile(r'arxiv|orcid|openreview|@|\b10\.[0-9]{4,9}/', re.I)
d=fitz.open(p)
for i,pg in enumerate(d, start=1):
    for l in pg.get_links():
        uri=(l.get('uri') or '')
        if uri and rx.search(uri):
            print('LEAK-LINK', i, uri)
            raise SystemExit(1)
print('OK')
d.close()
PY
```

**Metadata verification**
```bash
exiftool -a -G1 -s redacted.pdf | grep -Ei 'Author|Creator|Producer|Title|Subject'
```

If leaks remain:
- Add the exact strings (and close variants) to the literal list, **or** add a narrow regex.
- If the leak is not reliably searchable (encoding, image-only, vector text), use a **small region redaction** (prefer header/footer bands or page-1 author block rectangles rather than large areas).
- Re-run verification until clean.

---

### 6) Operational tips
- Prefer producing outputs in a new directory and keep originals untouched.
- Keep a small log: what patterns were found and what was redacted.
- Avoid broad name/surname rules to preserve References; instead redact page-1 author blocks, acknowledgments, and margins.
- Treat verification as a required automated step and fail if leaks are detected.
