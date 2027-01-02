---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

Redact identifying information (authors, affiliations, contact info, submission/venue banners, repository links, preprint IDs, publisher/anthology identifiers, etc.) from academic PDFs while keeping the paper readable and keeping the References / Bibliography entries intact.

## CRITICAL RULES

1. **Use true PDF redaction**: `add_redact_annot()` + `apply_redactions()` (not drawing black boxes).
2. **Preserve References / Bibliography citation entries**: self-citations are allowed. Do **not** use partial-name / single-surname rules that would wipe citations.
3. **Make matching robust**: do **not** rely on one ASCII literal `page.search_for()`.
   - PDFs often contain **ligatures** (`ﬁ`), **curly quotes** (`’`), **NBSPs**, **soft hyphens** (invisible), and **non-ASCII dashes** (`‑`, `–`, `—`).
   - URLs / IDs are frequently **line-wrapped** or **split across tokens**, so a literal may not match what you see.
4. **Verify and iterate**: after saving, re-open the output PDF and re-extract text (preferably with **two** extractors) and fail fast if leaks remain; also ensure page count unchanged and ≥70–80% of extracted text remains.

## Workflow (recommended)

1. **Extract & inspect**: use `pdftotext` and/or `page.get_text()` to identify the exact author/affiliation/banner strings to remove.
2. **Redact** using:
   - `search_for` with normalization + variants
   - **fallback** word-coordinate regex matching for wrapped/split text
3. **If matching fails**: do a *bounded* region redaction (page-1 author block, running header/footer), not whole-page redaction.
4. **Scrub** metadata + link/annotation targets (hyperlink URIs can leak even when visible text is removed).
5. **Verify** and repeat until clean.

## Common pitfalls to avoid

```python
# ❌ WRONG: redacts everything on the page (destroys content)
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG: visual overlay (text remains copyable/searchable)
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ❌ BRITTLE: exact ASCII literal may miss visible text due to ligatures/dashes/NBSPs/quotes
for rect in page.search_for("University of X - Dept. of Y"):
    page.add_redact_annot(rect)

# ✅ BETTER: normalize + try variants + fallback to word-based matching
```

## What to redact (typical leak sources)

Prefer **full phrases** over partial tokens.

- **Author line**: full author names, “Corresponding author”, “* Equal contribution”, “These authors contributed equally”
- **Affiliations**: university/company/lab names, addresses
- **Contact info**: emails, personal homepages, GitHub, Google Scholar, ORCID
- **Preprint/publication identifiers**: arXiv IDs (new + old style), OpenReview links/IDs, publisher/anthology IDs, camera-ready paper IDs
- **Submission/venue banners**: “Accepted to …”, “To appear in …”, “Published in …”, camera-ready footers
- **Acknowledgements**: grant numbers tied to a lab, named colleagues, etc.

### References / Bibliography handling (important)

Do **not** blanket “skip everything after the References page” (appendices can come after; headers/footers can still leak).
Instead:

- Avoid patterns that would hit normal citation entries (e.g., a single surname).
- If you must redact author/affiliation strings, prefer:
  - **(a)** pages *before* the References section, and/or
  - **(b)** **header/footer only** on all pages (running headers often contain author info / paper IDs).

## PyMuPDF (fitz) – robust redaction template

Key idea: try `search_for` with better flags and multiple query variants; if it still fails, fall back to a word-coordinate based matcher.

```python
import fitz
import os
import re
import unicodedata
import subprocess

# --- Normalization helpers ---

# hyphen..minus (exclude soft hyphen; we remove it separately)
_DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2212"

_LIGATURES = {
    "ff": "ﬀ", "fi": "ﬁ", "fl": "ﬂ", "ffi": "ﬃ", "ffl": "ﬄ",
}

_QUOTES_MAP = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201B": "'",
    "\u201C": '"', "\u201D": '"', "\u201F": '"',
})


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(_QUOTES_MAP)

    # whitespace / invisible chars that commonly break matching
    s = s.replace("\u00A0", " ")      # NBSP
    s = s.replace("\u00AD", "")       # soft hyphen (invisible)
    s = s.replace("\u200B", "")       # zero-width space
    s = s.replace("\u2060", "")       # word joiner
    s = s.replace("\ufeff", "")       # BOM / ZWNBSP

    s = re.sub(f"[{re.escape(_DASH_CHARS)}]", "-", s)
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

    # sometimes extraction inserts a dash that isn't literally present (or vice versa)
    if "-" in p1:
        vars.add(p1.replace("-", ""))

    # ligature variants (both directions)
    for ascii_seq, lig in _LIGATURES.items():
        if ascii_seq in p1:
            vars.add(p1.replace(ascii_seq, lig))
        if lig in p0:
            vars.add(p0.replace(lig, ascii_seq))

    return [v for v in vars if v]


def _search_flags() -> int:
    # Use whatever search-related flags exist in this PyMuPDF build.
    return (
        getattr(fitz, "TEXTFLAGS_SEARCH", 0)
        | getattr(fitz, "TEXT_DEHYPHENATE", 0)
        | getattr(fitz, "TEXT_IGNORECASE", 0)
        | getattr(fitz, "TEXT_SEARCH_IGNORECASE", 0)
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


def literal_to_loose_regex(lit: str) -> re.Pattern:
    """Convert a literal into a regex tolerant to whitespace/dash/colon wrapping."""
    lit = normalize_text(lit)
    esc = re.escape(lit)

    # spaces/newlines/wraps
    esc = esc.replace(r"\ ", r"\\s+")

    # tolerate dash variants + optional surrounding whitespace
    esc = esc.replace(r"\-", r"\\s*[-‐‑–—]\\s*")

    # tolerate wraps around common separators
    esc = esc.replace(r"\:", r"\\s*:\\s*")
    esc = esc.replace(r"\/", r"\\s*/\\s*")

    return re.compile(esc, re.IGNORECASE)


def regex_to_word_rects(page: fitz.Page, regex: re.Pattern, clip: fitz.Rect | None = None) -> list[fitz.Rect]:
    """Fallback: match on normalized word stream and map matches back to word boxes.

    This is robust to:
    - PDFs splitting an identifier across multiple text spans/words
    - line wraps (we insert spaces between words)
    """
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


def robust_find_rects(page: fitz.Page, query: str, clip: fitz.Rect | None = None) -> list[fitz.Rect]:
    """Search-for with variants; if nothing found, optionally fall back to a loose regex.

    The fallback is intentionally conservative to avoid over-redacting:
    it only triggers for 'specific enough' strings.
    """
    rects = robust_search_rects(page, query, clip=clip)
    if rects:
        return rects

    qn = normalize_text(query)
    specific_enough = (
        len(qn) >= 12
        and (
            " " in qn
            or any(ch.isdigit() for ch in qn)
            or "@" in qn
            or "/" in qn
        )
    )
    if not specific_enough:
        return []

    return regex_to_word_rects(page, literal_to_loose_regex(query), clip=clip)


def redact_page(
    page: fitz.Page,
    *,
    patterns: list[str],
    regexes: list[re.Pattern] | None = None,
    clip: fitz.Rect | None = None,
):
    regexes = regexes or []

    for pat in patterns:
        for r in robust_find_rects(page, pat, clip=clip):
            page.add_redact_annot(r, fill=(0, 0, 0))

    for rx in regexes:
        for r in regex_to_word_rects(page, rx, clip=clip):
            page.add_redact_annot(r, fill=(0, 0, 0))


def find_references_start(doc: fitz.Document) -> int | None:
    """Heuristic: first page with a standalone 'References'/'Bibliography' heading."""
    heading_rx = re.compile(r"^\s*(references|bibliography)\s*$", re.IGNORECASE)
    for i, page in enumerate(doc):
        lines = [normalize_text(l) for l in page.get_text().splitlines()]
        if any(heading_rx.match(l) for l in lines[:30]):  # look near top
            return i
    return None


def scrub_links_and_annots(doc: fitz.Document):
    """Remove link targets / annotations (URIs can leak identity)."""
    # If doc.scrub() exists, prefer it; otherwise do a best-effort manual cleanup.
    try:
        doc.scrub(metadata=True, xml_metadata=True, links=True, annotations=True, embedded_files=True, javascript=True)
        return
    except Exception:
        pass

    for page in doc:
        try:
            for link in page.get_links() or []:
                try:
                    page.delete_link(link)
                except Exception:
                    pass
        except Exception:
            pass

        try:
            ann = page.first_annot
            while ann:
                nxt = ann.next
                try:
                    page.delete_annot(ann)
                except Exception:
                    pass
                ann = nxt
        except Exception:
            pass


# --- Verification helpers ---

DEFAULT_LEAK_REGEXES = [
    re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
    # arXiv new style: 2101.12345 / arXiv:2101.12345v2
    re.compile(r"\barxiv\s*:?\s*\d{4}\.\d{4,5}(v\d+)?\b", re.IGNORECASE),
    # arXiv old style: cs/0311210 / arXiv:hep-th/9901001v3
    re.compile(r"\barxiv\s*:?\s*[a-z-]+\s*/\s*\d{7}(v\d+)?\b", re.IGNORECASE),
    re.compile(r"\bORCID\b.*\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", re.IGNORECASE),
    re.compile(r"\b(accepted to|accepted at|to appear in|published in)\b", re.IGNORECASE),
    # Common public-review / publisher URLs that uniquely identify the paper
    re.compile(r"\bopenreview\.net\b", re.IGNORECASE),
    re.compile(r"\baclanthology\.org\b", re.IGNORECASE),
    # Anthology-style IDs like P19-1001 / J23-2004
    re.compile(r"\b[A-Z]\d{2}\s*[-‐‑–—]\s*\d{4}\b"),
    # Newer anthology IDs like 2023.acl-long.123
    re.compile(r"\b(19|20)\d{2}\.[a-z][a-z0-9-]{2,}\.[0-9]{1,5}\b", re.IGNORECASE),
]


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
    # Always include a conservative default leak scan.
    leak_regexes = list(leak_regexes or []) + DEFAULT_LEAK_REGEXES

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
    combined = _extract_text_fitz(output_path) + "\n" + _extract_text_pdftotext(output_path)
    for rx in leak_regexes:
        if rx.search(combined):
            raise ValueError(f"Leak pattern still present in text: {rx.pattern}")

    # Scan hyperlink targets (URIs) too
    try:
        link_blob = " ".join(
            link.get("uri", "")
            for page in redc
            for link in (page.get_links() or [])
            if isinstance(link, dict)
        )
        link_blob = normalize_text(link_blob)
        for rx in leak_regexes:
            if rx.search(link_blob):
                raise ValueError(f"Leak pattern still present in link targets: {rx.pattern}")
    except Exception:
        pass

    # Metadata can contain identifying strings too
    md = redc.metadata or {}
    md_blob = normalize_text(" ".join(str(v) for v in md.values() if v))
    for rx in leak_regexes:
        if rx.search(md_blob):
            raise ValueError(f"Leak found in metadata: {rx.pattern}")

    orig.close()
    redc.close()


def redact_with_pymupdf(
    input_path: str,
    output_path: str,
    *,
    safe_everywhere_patterns: list[str],
    safe_everywhere_regexes: list[re.Pattern],
    pre_refs_patterns: list[str],
    pre_refs_regexes: list[re.Pattern],
    header_footer_patterns: list[str] | None = None,
    header_footer_regexes: list[re.Pattern] | None = None,
    verify_regexes: list[re.Pattern] | None = None,
):
    """Redact with separate scopes to avoid damaging References.

    - safe_everywhere_*: high-confidence leaks safe to remove anywhere (emails, arXiv IDs, ORCID, etc.)
    - pre_refs_*: author/affiliation strings and other identity leaks that should not be applied to References pages
    - header_footer_*: strings/regexes that may leak in running headers/footers on all pages
    """
    header_footer_patterns = header_footer_patterns or []
    header_footer_regexes = header_footer_regexes or []

    doc = fitz.open(input_path)

    # Remove metadata that can carry author info.
    try:
        doc.set_metadata({})
        doc.set_xml_metadata("")
    except Exception:
        pass

    refs_start = find_references_start(doc)

    for page_num, page in enumerate(doc):
        # Always scrub “safe everywhere” items on all pages (including References)
        redact_page(page, patterns=safe_everywhere_patterns, regexes=safe_everywhere_regexes)

        # Redact author/affiliation strings in body only before References…
        if refs_start is None or page_num < refs_start:
            redact_page(page, patterns=pre_refs_patterns, regexes=pre_refs_regexes)

        # …and scrub likely leaks in header/footer on ALL pages
        header = fitz.Rect(0, 0, page.rect.width, page.rect.height * 0.15)
        footer = fitz.Rect(0, page.rect.height * 0.85, page.rect.width, page.rect.height)

        redact_page(page, patterns=header_footer_patterns + pre_refs_patterns, regexes=header_footer_regexes, clip=header)
        redact_page(page, patterns=header_footer_patterns + pre_refs_patterns, regexes=header_footer_regexes, clip=footer)

        page.apply_redactions()

    # Hyperlink targets / annotations can leak even if visible text is removed.
    scrub_links_and_annots(doc)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path, garbage=4, deflate=True)
    doc.close()

    # Verify (include your custom checks + default checks)
    verify_redaction(input_path, output_path, leak_regexes=verify_regexes)
```

### Suggested regex sets (separate scopes to avoid over-redacting References)

Use **high-confidence** leak regexes on all pages, and reserve broader URL/code-link patterns for *pre-References only*.

```python
# High-confidence leaks safe to redact anywhere
SAFE_EVERYWHERE_REGEXES = [
    re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
    re.compile(r"\barxiv\s*:?\s*\d{4}\.\d{4,5}(v\d+)?\b", re.IGNORECASE),
    re.compile(r"\barxiv\s*:?\s*[a-z-]+\s*/\s*\d{7}(v\d+)?\b", re.IGNORECASE),
    re.compile(r"\bORCID\b.*\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b", re.IGNORECASE),
    re.compile(r"\b(accepted to|accepted at|to appear in|published in)\b", re.IGNORECASE),
    re.compile(r"\bopenreview\.net\b", re.IGNORECASE),
    re.compile(r"\baclanthology\.org\b", re.IGNORECASE),
    re.compile(r"\b[A-Z]\d{2}\s*[-‐‑–—]\s*\d{4}\b"),
    re.compile(r"\b(19|20)\d{2}\.[a-z][a-z0-9-]{2,}\.[0-9]{1,5}\b", re.IGNORECASE),
]

# Identity-leaking URLs / repos / personal profiles: usually redact before References only
PRE_REFS_REGEXES = [
    re.compile(r"https?://\s*(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org)/\S+", re.IGNORECASE),
    re.compile(r"https?://\s*(?:www\.)?(?:scholar\.google\.com|semanticsholar\.org|researchgate\.net)/\S+", re.IGNORECASE),
    # If your workflow requires removing *all* URLs, apply this ONLY pre-References:
    # re.compile(r"https?://\S+", re.IGNORECASE),
]

# Optional: copyright/DOI blocks often in footers/headers (apply with header/footer clip)
HEADER_FOOTER_REGEXES = [
    re.compile(r"\bdoi\s*:\s*10\.\d{4,9}/\S+", re.IGNORECASE),
    re.compile(r"https?://\s*(?:dx\.)?doi\.org/\S+", re.IGNORECASE),
]
```

## REQUIRED: Verification (retention + leak scan)

Do not stop after “it looks blacked out”. Re-open the output PDF and search for leaks again.

Minimum recommended checks:

- **Two text extractors** (`fitz` + `pdftotext`)
- **Link target scan** (URIs can leak)
- **Metadata scan**
- **Retention** (page count unchanged; text preserved)

If anything is found, add targeted patterns/regexes and run another redaction pass.

### When you still cannot find the text to redact

- If `page.get_text()` is empty or `search_for()` never finds visible text, the PDF may be scanned or use unusual encoding.
  - First try the **word/regex fallback** above (`regex_to_word_rects`, `literal_to_loose_regex`).
  - As a last resort, apply a **small, bounded** redaction to the likely leak region (e.g., the author block on the first page; running header/footer), not the whole page.
