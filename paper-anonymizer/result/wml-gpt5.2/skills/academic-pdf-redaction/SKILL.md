---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review.

## CRITICAL RULES

1. **PRESERVE References section** - Self-citations MUST remain intact
2. **ONLY redact specific text matches** - Never redact entire pages/regions
3. **VERIFY output** - Check that 80%+ of original text remains

> This Skill assumes the PDF is **text-extractable** (i.e., `page.get_text('text')` returns meaningful text). Image-only / scanned PDFs require OCR + visual redaction and are out of scope.

## Common Pitfalls to AVOID

```python
# ❌ WRONG - This removes ALL text from the page:
for block in page.get_text('blocks'):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG - Drawing rectangles over text (does not remove text from extraction/search):
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ❌ WRONG - Treating search_for like regex / wildcards (it's literal substring search):
page.search_for('*@*.edu')

# ❌ RISKY - "Fallback" to overly-broad substrings (high over-redaction risk):
page.search_for('Project Number')  # may appear in scientific content

# ✅ CORRECT - Only redact specific search matches:
for rect in page.search_for('John Smith'):
    page.add_redact_annot(rect)
```

## Patterns to Redact (Before References Only)

**IMPORTANT: Use FULL names/phrases, not partial matches!**
- ✅ "John Smith" (full name)
- ❌ "Smith" (partial - would incorrectly match "Smith et al." citations in References)

Also note: `page.search_for()` is **literal**. If you write wildcard-looking examples (like `*@*.edu`), you must first **discover the exact strings present in the PDF text** (via regex on extracted text), then pass those *exact matches* (plus safe typography variants) into `search_for()`.

1. **Author names** - FULL names only (e.g., "John Smith", not just "Smith")
2. **Affiliations** - Universities, companies (e.g., "Duke University")
3. **Email addresses** - Discover with regex, then redact exact matches (e.g., `name@university.edu`)
4. **Venue / publisher lines** - Conference/journal names that identify the submission (often in headers/footers)
5. **arXiv identifiers** - Discover exact strings like `arXiv:2401.01234v2`
6. **DOIs / DOI URLs** - Discover exact strings like `10.1145/...` or `https://doi.org/...` (usually redact in the body; References may be kept)
7. **Acknowledgement names** - Names in "Acknowledgements" section
8. **Equal contribution footnotes** - e.g., "Equal contribution", "* Equal contribution"

### Global Header/Footer Patterns (All Pages, Often Header/Footer ONLY)

Many academic PDFs repeat identifying info in running headers/footers (journal line, DOI, “Accepted at …”, etc.) **on every page**, including References pages.

- Put these in a `patterns_global` list applied to **all pages**
- To avoid touching References entries, constrain these patterns to header/footer areas (e.g., top/bottom margin) when possible
- If author names appear as a running header/footer, treat them as *global header/footer* patterns (not body-only)

## PyMuPDF (fitz) - Recommended Approach

This approach separates:
- **Body-only patterns** (stop at References)
- **Global patterns** (apply on every page)
- **Global header/footer-only patterns** (apply on every page, but only near margins)
- **Typography-normalized matching** (generate safe variants for ligatures, Unicode dashes, whitespace, and casing)

```python
import os
import re
import unicodedata
from typing import Iterable, Optional, Sequence

import fitz


# ----------------------------
# 1) Section boundary detection
# ----------------------------

def find_references_page(doc: fitz.Document) -> Optional[int]:
    """Return 0-based index of the first References page, or None if not found."""
    for i, page in enumerate(doc):
        txt = page.get_text('text').lower()
        if re.search(r'\breferences\b', txt):
            return i
    return None


# ------------------------------------------
# 2) Pattern discovery (regex -> exact terms)
# ------------------------------------------
# IMPORTANT: these regexes are for DISCOVERY only. Redaction still uses search_for() on
# concrete literals (the exact matched strings).
EMAIL_RE = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
ARXIV_RE = re.compile(r'\barXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?\b', re.IGNORECASE)
ORCID_RE = re.compile(r'\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b')
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s<>\"']+\b", re.IGNORECASE)
URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)

DISCOVERY_REGEXES = [EMAIL_RE, ARXIV_RE, ORCID_RE, DOI_RE, URL_RE]


def discover_literals(doc: fitz.Document, *, end_page: int) -> set[str]:
    """Scan pages [0, end_page) and return exact substrings matching common leak regexes."""
    found: set[str] = set()
    for pno in range(end_page):
        text = doc[pno].get_text('text')
        for rx in DISCOVERY_REGEXES:
            for m in rx.finditer(text):
                # Strip common trailing punctuation from running text / parentheses.
                s = m.group(0).rstrip(').,;:]}' )
                if s:
                    found.add(s)
    return found


# ----------------------------------------------------
# 3) Typography-normalized variants for literal search
# ----------------------------------------------------
# Common dash variants found in PDFs (hyphen, non-breaking hyphen, en/em dashes, minus sign)
_DASH_VARIANTS = ['-', '‐', '‑', '‒', '–', '—', '−']
_APOS_VARIANTS = ["'", '’', 'ʼ']
_SPACE_VARIANTS = [' ', ' ']  # normal space, NBSP (U+00A0)

_LIGATURES = {
    'ff': 'ﬀ',
    'fi': 'ﬁ',
    'fl': 'ﬂ',
    'ffi': 'ﬃ',
    'ffl': 'ﬄ',
}


def iter_term_variants(term: str) -> Iterable[str]:
    """
    Yield a bounded set of safe variants to improve `search_for` hit rate when the PDF uses:
    - ligatures (e.g., "fi" vs "ﬁ")
    - Unicode dash variants (hyphen/en-dash/em-dash/nb-hyphen)
    - apostrophe variants
    - NBSP vs normal spaces
    - minor Unicode normalization differences

    If a term still doesn't match, prefer DISCOVERY (regex -> exact match) or positional
    constraints over shortening to broad substrings.
    """
    if not term:
        return

    variants = {term, unicodedata.normalize('NFKC', term)}

    if '-' in term:
        variants.update(term.replace('-', d) for d in _DASH_VARIANTS)

    if "'" in term:
        variants.update(term.replace("'", a) for a in _APOS_VARIANTS)

    if ' ' in term:
        variants.update(term.replace(' ', sp) for sp in _SPACE_VARIANTS)

    # Ligature variants (ASCII -> ligature). NFKC already gives ligature -> ASCII.
    for ascii_seq, lig in _LIGATURES.items():
        if ascii_seq in term:
            variants.add(term.replace(ascii_seq, lig))

    # Case variants (search_for is often case-sensitive)
    variants.update({term.lower(), term.upper(), term.title()})

    for v in variants:
        if v:
            yield v


# -------------------------
# 4) Scoped redaction engine
# -------------------------

def _build_search_flags() -> int:
    # Dehyphenation improves matching across line breaks in some PDFs.
    flags = 0
    flags |= getattr(fitz, 'TEXT_DEHYPHENATE', 0)
    return flags

SEARCH_FLAGS = _build_search_flags()


def add_redactions_for_term(
    page: fitz.Page,
    term: str,
    *,
    margin: Optional[float] = None,  # points from top/bottom
) -> int:
    rects = []
    for v in iter_term_variants(term):
        rects.extend(page.search_for(v, flags=SEARCH_FLAGS))

    if margin is not None:
        h = page.rect.height
        rects = [r for r in rects if (r.y0 < margin or r.y1 > h - margin)]

    for r in rects:
        page.add_redact_annot(r, fill=(0, 0, 0))
    return len(rects)



def redact_with_pymupdf(
    input_path: str,
    output_path: str,
    *,
    patterns_pre_refs: Sequence[str],
    patterns_global: Sequence[str] = (),
    patterns_global_header_footer: Sequence[tuple[str, float]] = (),  # (term, margin_pts)
):
    """
    Redact specific patterns while preserving References entries by default:

      - patterns_pre_refs: applied only before References
      - patterns_global: applied to all pages (only put terms here that are safe to remove everywhere)
      - patterns_global_header_footer: applied to all pages, but only within header/footer margins

    Tip: build patterns_pre_refs as:
        known_terms + sorted(discover_literals(doc, end_page=ref_start))
    """
    doc = fitz.open(input_path)

    ref_start = find_references_page(doc)
    if ref_start is None:
        ref_start = len(doc)

    for page_num, page in enumerate(doc):
        page_hits = 0

        for term in patterns_global:
            page_hits += add_redactions_for_term(page, term)

        for term, margin in patterns_global_header_footer:
            page_hits += add_redactions_for_term(page, term, margin=margin)

        if page_num < ref_start:
            for term in patterns_pre_refs:
                page_hits += add_redactions_for_term(page, term)

        if page_hits:
            page.apply_redactions()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    doc.close()

    verify_redaction(
        input_path,
        output_path,
        patterns_pre_refs=list(patterns_pre_refs),
        patterns_global=list(patterns_global),
        patterns_global_header_footer=list(patterns_global_header_footer),
    )
```

If a sensitive phrase has **zero matches**, do **not** immediately shorten to broad substrings.
Try (in order):
1. Add safer typography variants (ligatures / dash variants / casing)
2. Use `discover_literals()` (regex on extracted text) to get the exact substring present in the PDF
3. If the leak is in a header/footer, use `patterns_global_header_footer` with a margin constraint

## REQUIRED: Verification Function

Always run this after ANY redaction to catch errors early:

- **Integrity checks**: page count unchanged; retained text above a threshold
- **Leak regression scan**:
  - Re-scan output for the specific terms you intended to remove (scoped to pre-References for body-only terms)
  - Also report common leak regex hits (emails / URLs / DOI / arXiv / ORCID) to drive iterative fixes

```python
import re
import unicodedata
from typing import Optional, Sequence

import fitz


EMAIL_RE = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
ARXIV_RE = re.compile(r'\barXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?\b', re.IGNORECASE)
ORCID_RE = re.compile(r'\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b')
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s<>\"']+\b", re.IGNORECASE)
URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)

LEAK_REGEXES = {
    'email': EMAIL_RE,
    'arxiv': ARXIV_RE,
    'orcid': ORCID_RE,
    'doi': DOI_RE,
    'url': URL_RE,
}

# Canonicalize so "ﬁ" == "fi" (NFKC), and dash / apostrophe / NBSP differences don't matter.
_TRANSLATE = str.maketrans({
    '‐': '-', '‑': '-', '‒': '-', '–': '-', '—': '-', '−': '-',
    '’': "'", 'ʼ': "'",
    ' ': ' ',  # NBSP
})


def _canon(s: str) -> str:
    s = unicodedata.normalize('NFKC', s)
    s = s.translate(_TRANSLATE)
    s = re.sub(r'\s+', ' ', s).strip()
    return s.casefold()


def _find_references_page(doc: fitz.Document) -> Optional[int]:
    for i, page in enumerate(doc):
        if re.search(r'\breferences\b', page.get_text('text').lower()):
            return i
    return None


def verify_redaction(
    original_path: str,
    output_path: str,
    *,
    patterns_pre_refs: Sequence[str] = (),
    patterns_global: Sequence[str] = (),
    patterns_global_header_footer: Sequence[tuple[str, float]] = (),
    min_retained: float = 0.80,
    max_report: int = 50,
):
    """Verify PDF integrity AND that intended sensitive terms are absent (with sane scoping)."""
    orig = fitz.open(original_path)
    redc = fitz.open(output_path)

    orig_len = sum(len(p.get_text('text')) for p in orig)
    redc_len = sum(len(p.get_text('text')) for p in redc)

    print(f'Original: {len(orig)} pages, {orig_len} chars')
    print(f'Redacted: {len(redc)} pages, {redc_len} chars')
    if orig_len:
        print(f'Retained: {redc_len/orig_len:.1%}')

    # Integrity checks (keep these even if leak scanning is customized)
    if len(redc) != len(orig):
        raise ValueError(f'Page count changed: {len(orig)} -> {len(redc)}')
    if redc_len < 1000:
        raise ValueError('PDF corrupted: only {redc_len} chars remain!')
    if orig_len and redc_len < orig_len * min_retained:
        raise ValueError(f'Too much removed: kept only {redc_len/orig_len:.0%}')

    # Scoping boundary (don't flag References entries by default)
    ref_start = _find_references_page(redc)
    if ref_start is None:
        ref_start = len(redc)

    # --- Explicit term absence checks ---
    pre_terms = [(t, _canon(t)) for t in patterns_pre_refs if _canon(t)]
    global_terms = [(t, _canon(t)) for t in patterns_global if _canon(t)]

    leaks = []

    # Body-only terms: only check pages before References
    for pno in range(ref_start):
        page_text = _canon(redc[pno].get_text('text'))
        for raw, c in pre_terms:
            if c and c in page_text:
                leaks.append((pno + 1, raw))

    # Global terms: check all pages (only put truly-global terms here)
    for pno in range(len(redc)):
        page_text = _canon(redc[pno].get_text('text'))
        for raw, c in global_terms:
            if c and c in page_text:
                leaks.append((pno + 1, raw))

    # Header/footer-only terms: only require absence inside margin blocks
    for raw, margin in patterns_global_header_footer:
        c = _canon(raw)
        if not c:
            continue
        for pno, page in enumerate(redc):
            h = page.rect.height
            for x0, y0, x1, y1, text, *_ in page.get_text('blocks'):
                if y0 < margin or y1 > h - margin:
                    if c in _canon(text):
                        leaks.append((pno + 1, raw))
                        break

    if leaks:
        leaks = leaks[:max_report]
        msg = '\n'.join(f'  - page {pno}: {term!r}' for pno, term in leaks)
        raise ValueError('Redaction leakage detected (explicit terms still present):\n' + msg)

    # --- Generic leak regex scan (report-only) ---
    regex_hits = []
    for pno in range(ref_start):
        text = redc[pno].get_text('text')
        for kind, rx in LEAK_REGEXES.items():
            for m in rx.finditer(text):
                regex_hits.append((kind, pno + 1, m.group(0)))
                if len(regex_hits) >= max_report:
                    break
            if len(regex_hits) >= max_report:
                break
        if len(regex_hits) >= max_report:
            break

    if regex_hits:
        print('WARNING: possible remaining identifier-like strings (pre-References):')
        for kind, pno, s in regex_hits:
            print(f'  - {kind} on page {pno}: {s!r}')

    orig.close()
    redc.close()
    print('✓ Verification passed')
```
