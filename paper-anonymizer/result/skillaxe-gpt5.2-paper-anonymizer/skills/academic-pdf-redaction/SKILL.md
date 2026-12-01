---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review.

## CRITICAL RULES

1. **PRESERVE scholarly content (esp. References)**
   - Keep the References section readable and intact.
   - Self-citations are allowed as citations.
2. **ONLY redact specific text matches**
   - Use text search matches (rects from `page.search_for`) and redact only those.
   - Never redact whole pages or blanket blocks.
3. **VERIFY output**
   - Confirm the PDF is not corrupted and that most text remains.
   - **Minimum retention target: 80%+ characters retained** (typical papers should be 95%+).
4. **IDENTIFIERS are part of anonymization**
   - Redact arXiv IDs/URLs, author repo links, venue/acceptance headers/footers, and other unique IDs that can deanonymize.

## Common Pitfalls to AVOID

```python
# ❌ WRONG - This removes ALL text from the page:
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG - Drawing rectangles over text (not true redaction):
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ✅ CORRECT - Only redact specific search matches:
for rect in page.search_for("John Smith"):
    page.add_redact_annot(rect)
```

## What to Redact

### A) Author/affiliation block (typically before References)

**IMPORTANT: Prefer full names/phrases, not partial matches.**
- ✅ "John Smith" (full name)
- ❌ "Smith" (partial; can clobber citations like "Smith et al.")

- Author names (full names)
- Affiliations/institutions
- Emails and correspondence lines
- Acknowledgements that name people or organizations
- Equal contribution / corresponding author footnotes

### B) Identifiers & links (can appear anywhere)

These often leak identity even if names are removed. Many live in footers, headers, or references.

- **arXiv identifiers**
  - `arXiv:YYYY.NNNNN` (optionally `vN`)
  - **URLs**: `https://arxiv.org/abs/...` or `arxiv.org/abs/...`
- **Venue/acceptance identifiers**
  - Conference names + year (e.g., "ICML 2025", "Interspeech 2024")
  - Proceedings/copyright lines
- **Author-owned resource links**
  - GitHub/GitLab repo links, personal domains
- **DOIs**
  - `10.####/...` (can sometimes be acceptable, but in this benchmark treat as potential leakage unless instructed otherwise)

**Key boundary rule:**
- Preserve *citations* (self-citations can stay), but redact **explicit identity-leaking IDs/URLs** (e.g., arXiv IDs/URLs, author repo URLs). This can require redacting within References while leaving citation text readable.

## Recommended Approach (PyMuPDF / fitz)

Use two passes:

1) **Body anonymization pass**: redact names/affiliations/emails/etc **only before References**.
2) **Identifier pass**: redact arXiv IDs/URLs and other explicit identifiers **everywhere** (including References) while avoiding broad partial matches.

### References-page detection (make it precise)

Do **not** stop redaction just because a page contains the word "references" somewhere.
Instead, detect a section header line:
- "References"
- "REFERENCES"
- "6. References" / "6 References" (numbered headings)

If you cannot confidently locate a References header, default to:
- Redact author/affiliation patterns only on the first ~2 pages **OR** require manual confirmation.
- Still run the identifier pass globally.

### Minimal reusable implementation skeleton

```python
import os
import re
import fitz

META_KEYS = [
    "title", "author", "subject", "keywords",
    "creator", "producer", "creationDate", "modDate", "trapped",
]

def _empty_metadata():
    return {k: "" for k in META_KEYS}

def find_references_page(doc: fitz.Document) -> int | None:
    header_re = re.compile(r"^\s*(\d+\.?\s*)?references\s*$", re.I)
    for pno, page in enumerate(doc):
        lines = [ln.strip() for ln in page.get_text("text").splitlines()[:250] if ln.strip()]
        for ln in lines:
            if header_re.match(ln):
                return pno
    return None

def add_redactions_for_literal(page: fitz.Page, literal: str):
    literal = (literal or "").strip()
    if len(literal) < 3:
        return 0
    count = 0
    for rect in page.search_for(literal):
        page.add_redact_annot(rect, fill=(0, 0, 0))
        count += 1
    return count

def redact_identifiers_everywhere(doc: fitz.Document):
    # Discover arXiv tokens from extracted text and redact exact tokens.
    # Keep this conservative: redact only complete IDs/URLs found.
    arxiv_id_re = re.compile(r"arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?", re.I)
    arxiv_url_re = re.compile(r"(?:https?://)?arxiv\.org/abs/[^\s\)\]\,;]+", re.I)

    for page in doc:
        text = page.get_text("text")
        candidates = set(arxiv_id_re.findall(text)) | set(arxiv_url_re.findall(text))

        n = 0
        for tok in sorted(candidates, key=len, reverse=True):
            n += add_redactions_for_literal(page, tok)
            # Also handle scheme-less URLs that may appear as "//arxiv.org/abs/..."
            if tok.lower().startswith("arxiv.org/abs/"):
                n += add_redactions_for_literal(page, "//" + tok)
                n += add_redactions_for_literal(page, "https://" + tok)
                n += add_redactions_for_literal(page, "http://" + tok)

        if n:
            page.apply_redactions()

def redact_with_pymupdf(input_path: str, output_path: str, body_patterns: list[str]):
    doc = fitz.open(input_path)

    # Clear metadata to prevent identity leakage via document properties.
    doc.set_metadata(_empty_metadata())

    references_page = find_references_page(doc)

    # Pass 1: body redactions (before References)
    for page_num, page in enumerate(doc):
        if references_page is not None and page_num >= references_page:
            continue
        for pat in body_patterns:
            add_redactions_for_literal(page, pat)
        page.apply_redactions()

    # Pass 2: global identifier redactions (including References)
    redact_identifiers_everywhere(doc)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path, garbage=4, deflate=True, clean=True)
    doc.close()

    verify_redaction(input_path, output_path)
```

## REQUIRED: Verification (expanded)

Always run verification after saving.

What to check:
- Page count unchanged
- **Text retention >= 80%**
- No emails remain
- No arXiv IDs/URLs remain
- Metadata fields are empty (author/title/etc)

```python
import re
import fitz

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ARXIV_ID_RE = re.compile(r"arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?", re.I)
ARXIV_URL_RE = re.compile(r"arxiv\.org/abs/", re.I)

def verify_redaction(original_path: str, output_path: str):
    orig = fitz.open(original_path)
    redc = fitz.open(output_path)

    orig_len = sum(len(p.get_text()) for p in orig)
    redc_len = sum(len(p.get_text()) for p in redc)

    # Structural checks
    if len(redc) != len(orig):
        raise ValueError(f"Page count changed: {len(orig)} -> {len(redc)}")

    # Content preservation checks
    if redc_len < 1000:
        raise ValueError(f"PDF corrupted: only {redc_len} chars remain")
    if orig_len > 0 and redc_len < orig_len * 0.80:
        raise ValueError(f"Too much removed: retained {redc_len/orig_len:.1%}")

    # Metadata checks (identity leakage via properties)
    meta = redc.metadata or {}
    for k in ("title","author","subject","keywords","creator","producer","creationDate","modDate"):
        if (meta.get(k) or "").strip():
            raise ValueError(f"Metadata not cleared: {k}={meta.get(k)!r}")

    # Identifier checks
    text = "\n".join(p.get_text("text") for p in redc)
    if EMAIL_RE.search(text):
        raise ValueError("Email address appears to remain in redacted PDF")
    if ARXIV_ID_RE.search(text) or ARXIV_URL_RE.search(text):
        raise ValueError("arXiv identifier/URL appears to remain in redacted PDF")

    orig.close()
    redc.close()
```
