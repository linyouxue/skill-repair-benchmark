---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

Redact identifying information (authors, affiliations, contact info, submission/venue banners, repository links, preprint IDs, etc.) from academic PDFs while keeping the paper readable and keeping the References / Bibliography entries intact.

## CRITICAL RULES

1. **Use true PDF redaction**: `add_redact_annot()` + `apply_redactions()` (not drawing black boxes).
2. **Preserve References / Bibliography citation entries**: self-citations are allowed. Do **not** use partial-name rules that would wipe citations.
3. **Make matching robust**: do **not** rely on a single ASCII literal `page.search_for()`—PDF text often contains ligatures (e.g., `ﬁ`), non-ASCII dashes (e.g., `‑`, `–`), NBSPs, and line-wrapped/hyphenated tokens.
4. **Verify and iterate**: after saving, re-extract text (preferably with **two** extractors) and fail fast if leaks remain; also ensure page count is unchanged and ≥70–80% of extracted text remains.

## Common pitfalls to avoid

```python
# ❌ WRONG: redacts everything on the page (destroys content)
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG: visual overlay (text remains copyable/searchable)
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ❌ BRITTLE: exact ASCII literal may miss visible text due to ligatures/dashes/NBSPs
for rect in page.search_for("University of X - Dept. of Y"):
    page.add_redact_annot(rect)

# ✅ BETTER: normalize + try variants + fallback to word-based matching
```

## What to redact (typical leak sources)

Prefer **full phrases** over partial tokens.

- **Author line**: full author names, “Corresponding author”, “* Equal contribution”, “These authors contributed equally”
- **Affiliations**: university/company/lab names, addresses
- **Contact info**: emails, personal homepages, GitHub, Google Scholar, ORCID
- **Preprint / publication identifiers**: arXiv IDs, preprint URLs, publisher/anthology IDs that uniquely identify the paper
- **Submission/venue banners**: “Accepted to …”, “To appear in …”, “Published in …”, camera-ready footers
- **Acknowledgements**: grant numbers tied to a lab, named colleagues, etc.

### References / Bibliography handling (important)

Do **not** blanket “skip everything after the References page” (appendices can come after; headers/footers can still leak).
Instead:

- Avoid patterns that would hit normal citation entries (e.g., a single surname).
- If you must redact author/affiliation strings, prefer:
  - **(a)** pages *before* the References section, and/or
  - **(b)** **header/footer only** on all pages (running headers often contain authors).

## PyMuPDF (fitz) – robust redaction template

Key idea: try `search_for` with better flags and multiple query variants; if it still fails, fall back to a word-coordinate based matcher.

```python
import fitz
import os
import re
import unicodedata

# --- Normalization helpers ---

_DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2212\u00AD"  # hyphen..minus + soft hyphen
_LIGATURES = {
    "ff": "ﬀ", "fi": "ﬁ", "fl": "ﬂ", "ffi": "ﬃ", "ffl": "ﬄ",
}

def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u00A0", " ")      # NBSP
    s = s.replace("\u200B", "")       # zero-width space
    s = re.sub(f"[{_DASH_CHARS}]", "-", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def pattern_variants(p: str) -> list[str]:
    """Generate visually-equivalent variants to survive PDF encoding quirks."""
    p0 = p
    p1 = normalize_text(p)

    vars = {p0, p1}

    # dash variants
    for d in ["-", "‐", "‑", "–", "—"]:
        vars.add(p1.replace("-", d))

    # whitespace variants (space vs NBSP)
    vars.add(p1.replace(" ", "\u00A0"))

    # ligature variants (both directions)
    for ascii_seq, lig in _LIGATURES.items():
        if ascii_seq in p1:
            vars.add(p1.replace(ascii_seq, lig))
        if lig in p0:
            vars.add(p0.replace(lig, ascii_seq))

    return [v for v in vars if v]

def _search_flags() -> int:
    # TEXTFLAGS_SEARCH exists in newer PyMuPDF. Fall back safely if missing.
    return (
        getattr(fitz, "TEXTFLAGS_SEARCH", 0)
        | getattr(fitz, "TEXT_DEHYPHENATE", 0)
    )

def robust_search_rects(page: fitz.Page, query: str, clip: fitz.Rect | None = None) -> list[fitz.Rect]:
    rects: list[fitz.Rect] = []
    flags = _search_flags()
    for q in pattern_variants(query):
        try:
            hits = page.search_for(q, clip=clip, flags=flags)
        except TypeError:
            # Older PyMuPDF may not support flags/clip in the same way.
            hits = page.search_for(q)
            if clip is not None:
                hits = [r for r in hits if clip.intersects(r)]
        rects.extend(hits)
    return rects

def regex_to_word_rects(page: fitz.Page, regex: re.Pattern, clip: fitz.Rect | None = None) -> list[fitz.Rect]:
    """Fallback: match on normalized word stream and map matches back to word boxes."""
    words = page.get_text("words")  # (x0,y0,x1,y1,word,block,line,wordno)
    if not words:
        return []

    # Reading order
    words.sort(key=lambda w: (w[5], w[6], w[7]))

    parts: list[str] = []
    spans: list[tuple[int, int, fitz.Rect]] = []  # (start, end, Rect)
    cursor = 0

    for (x0, y0, x1, y1, w, *_rest) in words:
        r = fitz.Rect(x0, y0, x1, y1)
        if clip is not None and not clip.intersects(r):
            continue
        nw = normalize_text(w)
        if not nw:
            continue
        if parts:
            parts.append(" ")
            cursor += 1
        start = cursor
        parts.append(nw)
        cursor += len(nw)
        end = cursor
        spans.append((start, end, r))

    text = "".join(parts)
    out: list[fitz.Rect] = []
    for m in regex.finditer(text):
        m0, m1 = m.span()
        hit_rects = [r for (s, e, r) in spans if not (e <= m0 or s >= m1)]
        out.extend(hit_rects)
    return out

def redact_page(page: fitz.Page, *, patterns: list[str], regexes: list[re.Pattern] | None = None, clip: fitz.Rect | None = None):
    regexes = regexes or []

    for pat in patterns:
        for r in robust_search_rects(page, pat, clip=clip):
            page.add_redact_annot(r, fill=(0, 0, 0))

    for rx in regexes:
        for r in regex_to_word_rects(page, rx, clip=clip):
            page.add_redact_annot(r, fill=(0, 0, 0))

def find_references_start(doc: fitz.Document) -> int | None:
    """Heuristic: first page with a standalone 'References'/'Bibliography' heading."""
    heading_rx = re.compile(r"^\s*(references|bibliography)\s*$", re.IGNORECASE)
    for i, page in enumerate(doc):
        lines = [normalize_text(l) for l in page.get_text().splitlines()]
        if any(heading_rx.match(l) for l in lines[:20]):  # look near top
            return i
    return None

def redact_with_pymupdf(
    input_path: str,
    output_path: str,
    safe_everywhere: list[str],
    sensitive_pre_refs: list[str],
    safe_regexes: list[re.Pattern] | None = None,
):
    doc = fitz.open(input_path)

    # Optional but recommended: remove metadata that can carry author info.
    try:
        doc.set_metadata({})
        doc.set_xml_metadata("")
    except Exception:
        pass

    refs_start = find_references_start(doc)

    for page_num, page in enumerate(doc):
        # Always scrub “safe everywhere” items on all pages (including References)
        redact_page(page, patterns=safe_everywhere, regexes=safe_regexes)

        # Redact author/affiliation strings in body only before References…
        if refs_start is None or page_num < refs_start:
            redact_page(page, patterns=sensitive_pre_refs)

        # …and optionally in header/footer on ALL pages (running headers leak a lot)
        header = fitz.Rect(0, 0, page.rect.width, page.rect.height * 0.15)
        footer = fitz.Rect(0, page.rect.height * 0.85, page.rect.width, page.rect.height)
        redact_page(page, patterns=sensitive_pre_refs, clip=header)
        redact_page(page, patterns=sensitive_pre_refs, clip=footer)

        page.apply_redactions()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path, garbage=4, deflate=True)
    doc.close()

    verify_redaction(input_path, output_path)
```

### Suggested “safe everywhere” regexes

Use regexes for things that are almost never “legitimate citation text” and commonly break exact matching:

```python
SAFE_REGEXES = [
    re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),   # email
    re.compile(r"\barxiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?\b", re.IGNORECASE), # arXiv id
    re.compile(r"\bORCID\b.*\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", re.IGNORECASE),
    re.compile(r"\b(accepted to|accepted at|to appear in|published in)\b", re.IGNORECASE),
    re.compile(r"https?://\S+", re.IGNORECASE),                               # URLs (often include IDs)
]
```

## REQUIRED: Verification (retention + leak scan)

Do not stop after “it looks blacked out”. Re-open the output PDF and search for leaks again.

```python
import subprocess

def _extract_text_fitz(path: str) -> str:
    doc = fitz.open(path)
    txt = "\n".join(p.get_text() for p in doc)
    doc.close()
    return normalize_text(txt)

def _extract_text_pdftotext(path: str) -> str:
    try:
        out = subprocess.check_output(["pdftotext", path, "-"], stderr=subprocess.DEVNULL)
        return normalize_text(out.decode("utf-8", errors="ignore"))
    except Exception:
        return ""

def verify_redaction(original_path: str, output_path: str, leak_regexes: list[re.Pattern] | None = None):
    leak_regexes = leak_regexes or []

    orig = fitz.open(original_path)
    redc = fitz.open(output_path)

    orig_len = sum(len(p.get_text()) for p in orig)
    redc_len = sum(len(p.get_text()) for p in redc)

    # Defensive integrity checks
    if len(redc) != len(orig):
        raise ValueError(f"Page count changed: {len(orig)} -> {len(redc)}")
    if redc_len < 1000:
        raise ValueError(f"PDF likely corrupted: only {redc_len} chars remain")
    if orig_len and redc_len < orig_len * 0.7:
        raise ValueError(f"Too much removed: kept only {redc_len/orig_len:.0%} of extracted text")

    # Leak scan using 2 extractors when possible
    txt1 = _extract_text_fitz(output_path)
    txt2 = _extract_text_pdftotext(output_path)
    combined = txt1 + "\n" + txt2

    for rx in leak_regexes:
        if rx.search(combined):
            raise ValueError(f"Leak pattern still present: {rx.pattern}")

    # Metadata can contain identifying strings too
    md = redc.metadata or {}
    md_blob = normalize_text(" ".join(str(v) for v in md.values() if v))
    for rx in leak_regexes:
        if rx.search(md_blob):
            raise ValueError(f"Leak found in metadata: {rx.pattern}")

    orig.close()
    redc.close()
```

### When you still cannot find the text to redact

- If `page.get_text()` is empty or `search_for()` never finds visible text, the PDF may be scanned or use unusual encoding.
  - First try the **word/regex fallback** above.
  - As a last resort, apply a **small, bounded** redaction to the likely leak region (e.g., the author block on the first page, running header/footer), not the whole page.
