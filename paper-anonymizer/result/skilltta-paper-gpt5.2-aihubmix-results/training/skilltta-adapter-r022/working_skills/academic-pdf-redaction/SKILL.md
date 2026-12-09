---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review (Academic Papers)

Goal: remove *authorship-identifying* information (names, affiliations, emails, author footnotes, etc.) while preserving the paper’s scientific content and *keeping citations readable*.

## CRITICAL RULES

1. **Preserve citations, but do NOT treat References as a safe zone.**
   - Do **not** redact author names inside References (self-citations must remain).
   - **Do** redact *high-signal identifiers everywhere* (including References and later pages): emails, arXiv IDs/URLs, DOI strings/URLs, ORCID IDs/URLs, and other direct profile/traceability links.
2. **ONLY redact specific matches** (tight rectangles around the matched text). Never redact whole pages or large layout regions.
3. **Redaction must remove the underlying content**.
   - Use redaction annotations + `apply_redactions()`.
   - Drawing black boxes is not redaction.
4. **Also remove non-text leak channels**: hyperlink annotations (e.g., clickable `https://arxiv.org/...`, `doi.org/...`, `mailto:`) can leak identifiers even if the visible text is redacted.
5. **Verify**: page count unchanged, text largely preserved, and *leak-scan* extracted text + link URIs + metadata.

## Common Pitfalls to AVOID

```python
# ❌ WRONG - This removes ALL text from the page:
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG - Drawing rectangles over text (underlying text remains searchable):
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ✅ CORRECT - Only redact specific search matches:
for rect in page.search_for("John Smith"):
    page.add_redact_annot(rect, fill=(0, 0, 0))
page.apply_redactions()
```

## What to Redact (two tiers)

### A) Authorship clues (usually *before* References)
Use **FULL names/phrases** (avoid partial matches that would hit citations).

- ✅ "Jane Q. Doe" (full name)
- ❌ "Doe" (partial; will match citations like "Doe et al.")

Typical items:
1. Author full names
2. Affiliations (universities/companies/labs)
3. Author footnotes ("corresponding author", "equal contribution")
4. Acknowledgements section names (if present)
5. Venue/acceptance statements *as exact phrases* (e.g., "Accepted to ...", "To appear in ...")

### B) High-signal identifiers (redact **EVERYWHERE**, including References)
These commonly appear in headers/footers, references, and link annotations.

- Email addresses
- arXiv IDs and URLs (`arXiv:2301.01234`, `https://arxiv.org/abs/...`)
- DOI strings and URLs (`10.1145/...`, `https://doi.org/10....`)
- ORCID IDs and URLs (`0000-0002-1825-0097`, `https://orcid.org/...`)

For identifiers, prefix/substring matching is acceptable (you are not trying to preserve these inside citations).

## PyMuPDF (fitz) - Recommended Approach (Two-pass per page)

Key idea:
- Use **phrase redaction** (exact strings) for names/affiliations, restricted to pages before References.
- Use **regex-on-words redaction** for identifiers on *all pages*.
- Remove **link annotations** that contain sensitive URIs.

```python
import os
import re
import fitz

# Identifier regexes (case-insensitive where appropriate)
EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
ARXIV_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|pdf)/\S+", re.IGNORECASE)
ARXIV_ID_RE = re.compile(r"\b(?:arXiv:)?\d{4}\.\d{4,5}(?:v\d+)?\b", re.IGNORECASE)
DOI_URL_RE = re.compile(r"(?:https?://)?(?:dx\.)?doi\.org/\S+", re.IGNORECASE)
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", re.IGNORECASE)
ORCID_URL_RE = re.compile(r"(?:https?://)?orcid\.org/\d{4}-\d{4}-\d{4}-\d{3}[\dX]", re.IGNORECASE)
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")

IDENTIFIER_RES = [EMAIL_RE, ARXIV_URL_RE, ARXIV_ID_RE, DOI_URL_RE, DOI_RE, ORCID_URL_RE, ORCID_RE]


def find_references_page(doc: fitz.Document) -> int | None:
    """Best-effort detection of the References start page."""
    for i, page in enumerate(doc):
        text = page.get_text("text")
        # Prefer a heading-like match to reduce false positives.
        if re.search(r"^\s*references\s*$", text, flags=re.IGNORECASE | re.MULTILINE):
            return i
    return None


def add_redactions_for_phrases(page: fitz.Page, phrases: list[str]):
    """Exact phrase redaction (use for author names/affiliations)."""
    for phrase in phrases:
        if not phrase:
            continue
        for rect in page.search_for(phrase):
            page.add_redact_annot(rect, fill=(0, 0, 0))


def add_redactions_for_identifier_regexes(page: fitz.Page, regexes: list[re.Pattern]):
    """Regex redaction using word boxes (robust to case/punctuation vs literal search)."""
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        w = (word or "").strip()
        if not w:
            continue
        if any(r.search(w) for r in regexes):
            # Slightly expand to cover punctuation attached to the token.
            rect = fitz.Rect(x0, y0, x1, y1)
            rect.x0 -= 0.5
            rect.y0 -= 0.5
            rect.x1 += 0.5
            rect.y1 += 0.5
            page.add_redact_annot(rect, fill=(0, 0, 0))


def delete_sensitive_links(page: fitz.Page, uri_regexes: list[re.Pattern]):
    """Remove link annotations that embed sensitive URIs (e.g., arXiv/DOI/mailto)."""
    for link in page.get_links():
        uri = (link.get("uri") or "").strip()
        if not uri:
            continue
        if any(r.search(uri) for r in uri_regexes) or uri.lower().startswith("mailto:"):
            page.delete_link(link)


def redact_with_pymupdf(
    input_path: str,
    output_path: str,
    # Use full phrases for authorship items (names/affiliations/footnotes)
    authorship_phrases: list[str],
    # Optional exact phrases that may indicate venue/acceptance text
    extra_phrases: list[str] | None = None,
):
    doc = fitz.open(input_path)

    # Optional but recommended: wipe metadata fields that can reveal authorship.
    md = doc.metadata or {}
    for k in list(md.keys()):
        md[k] = ""
    doc.set_metadata(md)

    references_page = find_references_page(doc)

    for page_num, page in enumerate(doc):
        # 1) ALWAYS remove identifier-like strings on every page (including References)
        add_redactions_for_identifier_regexes(page, IDENTIFIER_RES)

        # 2) Remove hyperlink annotations that can leak identifiers
        delete_sensitive_links(page, IDENTIFIER_RES)

        # 3) Redact names/affiliations only before References to preserve citations
        if references_page is None or page_num < references_page:
            phrases = list(authorship_phrases)
            if extra_phrases:
                phrases += list(extra_phrases)
            add_redactions_for_phrases(page, phrases)

        page.apply_redactions()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path, garbage=4, deflate=True)
    doc.close()

    verify_redaction(input_path, output_path)
```

## REQUIRED: Verification (text + links + basic preservation)

A retention ratio alone can miss hyperlink/metadata leaks. Verify *both* content preservation and identifier removal.

```python
import re
import fitz

# Reuse IDENTIFIER_RES from above.

def verify_redaction(original_path: str, output_path: str):
    orig = fitz.open(original_path)
    redc = fitz.open(output_path)

    # Structural integrity
    if len(redc) != len(orig):
        raise ValueError(f"Page count changed: {len(orig)} -> {len(redc)}")

    orig_text = "\n".join(p.get_text("text") for p in orig)
    redc_text = "\n".join(p.get_text("text") for p in redc)

    # Preservation (coarse)
    if len(redc_text) < 1000:
        raise ValueError("PDF appears corrupted / almost empty after redaction")

    retained = len(redc_text) / max(1, len(orig_text))
    print(f"Retained text: {retained:.1%}")
    if retained < 0.80:
        raise ValueError(f"Too much removed: kept only {retained:.0%}")

    # Per-page sanity: avoid accidentally blanking a page
    for i, page in enumerate(redc):
        if len(page.get_text("text").strip()) < 50:
            raise ValueError(f"Page {i} is nearly blank after redaction")

    # Leak scan: extracted text
    for r in IDENTIFIER_RES:
        if r.search(redc_text):
            raise ValueError(f"Identifier leak remains in extracted text: {r.pattern}")

    # Leak scan: link annotations (URIs can remain even if visible text is redacted)
    for i, page in enumerate(redc):
        for link in page.get_links():
            uri = (link.get("uri") or "")
            if uri and (any(r.search(uri) for r in IDENTIFIER_RES) or uri.lower().startswith("mailto:")):
                raise ValueError(f"Sensitive URI remains in link annotation on page {i}: {uri}")

    # Metadata sanity (should be empty strings if wiped)
    md = redc.metadata or {}
    if any((md.get(k) or "").strip() for k in ("author", "creator", "producer", "subject", "keywords")):
        raise ValueError(f"Metadata still contains values: {md}")

    orig.close()
    redc.close()
    print("✓ Verification passed")
```
