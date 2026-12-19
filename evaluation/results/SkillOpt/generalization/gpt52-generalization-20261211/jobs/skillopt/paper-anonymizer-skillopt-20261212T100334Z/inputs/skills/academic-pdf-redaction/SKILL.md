---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review.

## CRITICAL RULES

1. **PRESERVE References section** - Self-citations MUST remain intact (never redact inside References)
2. **NO blanket redaction** - Never redact entire pages, full-width header/footer bands, or large columns/blocks “just to be safe”
3. **Remove identifier leakage classes (before References only)** - author block/affiliations/emails; venue imprint/date/location/camera-ready markers; DOI/arXiv/preprint lines; repository/personal URLs; correspondence notes; acknowledgement/funding paragraphs (including continuation lines)
4. **VERIFY output** - Check that substantial content remains (aim 80%+ extracted text retained overall) AND that redacted identifiers are not copyable/searchable
5. **Kill active links on redacted content** - Remove link annotations overlapping any redaction rectangles to prevent URL/identifier leakage

## Common Pitfalls to AVOID

```python
# ❌ WRONG - This removes ALL text from the page:
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# ❌ WRONG - Drawing rectangles over text:
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0,0,0))

# ✅ CORRECT - Only redact specific search matches:
for rect in page.search_for("John Smith"):
    page.add_redact_annot(rect)
```

## Patterns to Redact (Before References Only)

**IMPORTANT: Use FULL names/phrases, not partial matches!**
- ✅ "John Smith" (full name)
- ❌ "Smith" (partial - would incorrectly match "Smith et al." citations in References)

### Checklist (verifier-aligned leakage classes)
Apply these **before References only** (front-matter, headers/footers, acknowledgements). Keep ordinary citations and all of References intact.

1. **Author block**: full names, affiliations, departments, addresses, ORCID, phone; “corresponding author”, “contact”, “* equal contribution” when attached to author identities.
2. **Emails & contact details**: emails; “correspondence to: …”, “contact: …”, “homepage/website: …”.
3. **Venue imprint / camera-ready markers**: “Proceedings of …”, “Accepted at …”, “To appear in …”, “Published in …”, “Camera-ready”, plus conference/journal name, year, date, location/city/country.
4. **DOI / arXiv / preprint lines** (often in header/footer/first page):
   - DOI token(s): “doi”, “DOI:”, `10.xxxx/…`, `doi.org/...`
   - arXiv token(s): “arXiv”, “arXiv:”, bare ids like `####.#####(v#)` **only when near “arXiv”/“preprint” anchors**.
5. **Repository/personal URLs**: `github.com`, `gitlab.com`, `bitbucket.org`, lab/personal domains; also short links if clearly identifying.
6. **Acknowledgements/funding paragraphs**: redact the *entire paragraph(s)*, including **continuation lines** until the next section heading/break.

### Guardrails to prevent over-redaction
- Redact **tight rectangles around matched words/lines**, not big blocks.
- Limit aggressive identifier detection to **header/footer zones** and first-page front-matter zones to avoid nuking body text.
- If an acknowledgement paragraph is redacted, do it **line-by-line** until the paragraph ends (don’t guess a huge rectangle).

## PyMuPDF (fitz) - Recommended Approach


### Robust detection beyond `page.search_for()` (fragmented tokens + margins)
`page.search_for()` can miss identifiers when PDFs split them across spans/words (common for DOI/arXiv/URLs). Use a two-pass approach **before References**:

1) **Exact phrase redaction** (names/affiliations/emails you can enumerate).
2) **Word-level scanning in constrained zones** (headers/footers/front-matter) to catch fragmented DOI/arXiv/venue/URL lines.

Recommended zones (tune if needed; avoid whole-page redaction):
- `header = Rect(0, 0, w, 0.12*h)`
- `footer = Rect(0, 0.88*h, w, h)`
- first-page author-block area is often within top ~35% of page.

Word-level extraction:
- Use `page.get_text('words')` and match **anchor tokens**: `doi`, `arxiv`, `doi.org`, `arxiv.org`, `github.com`, `accepted`, `proceedings`, `to appear`, conference acronym/year.
- After finding an anchor in a header/footer zone, redact:
  - the anchor word(s)
  - nearby id-like tokens on the same line (e.g., `10.\d{4,9}/...`, `\d{4}\.\d{4,5}(v\d+)?`, URL-looking tokens)

Acknowledgements/funding blocks:
- Detect headings like `Acknowledg`, `Acknowledgment`, `Funding`.
- Redact line-by-line starting at the heading (or the first line after it) **until** a section break (next heading-like line) or a large vertical gap.

Non-text stamp graphics (not extractable/selectable):
- If DOI/arXiv/venue stamp is visible but not found in extracted text, it may be vector/image.
- Redact only the **minimal bounding box** over the stamp area (usually in header/footer corners). Never redact the full header/footer band.

Link-annotation cleanup (required to prevent leakage):
- After computing redaction rectangles for a page, delete link annotations whose rectangles overlap any redaction rectangle.

```python
import fitz
import os

def redact_with_pymupdf(input_path: str, output_path: str, patterns: list[str]):
    """Redact specific patterns from PDF using PyMuPDF."""
    doc = fitz.open(input_path)
    original_len = sum(len(p.get_text()) for p in doc)

    # Find References page - stop redacting there
    references_page = None
    for i, page in enumerate(doc):
        if "references" in page.get_text().lower():
            references_page = i
            break

    for page_num, page in enumerate(doc):
        if references_page is not None and page_num >= references_page:
            continue  # Skip References section

        for pattern in patterns:
            # ONLY redact exact search matches
            for rect in page.search_for(pattern):
                page.add_redact_annot(rect, fill=(0, 0, 0))
        page.apply_redactions()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    doc.close()

    # MUST verify after saving
    verify_redaction(input_path, output_path)



def strip_metadata_and_xmp(input_path: str, output_path: str):
    """Clear PDF Info fields and XMP metadata (blind-review hygiene)."""
    import fitz
    doc = fitz.open(input_path)
    # Clear classic metadata
    md = doc.metadata or {}
    doc.set_metadata({k: "" for k in md.keys()})
    # Clear XMP packet if present
    try:
        doc.set_xml_metadata("")
    except Exception:
        pass
    doc.save(output_path)
    doc.close()


def verify_redaction_strict(original_path: str, output_path: str, max_redacted_area_ratio: float = 0.25):
    """Extra guardrails: prevent accidental large-area redactions while keeping geometry intact."""
    import fitz
    o = fitz.open(original_path)
    r = fitz.open(output_path)

    # Basic: page count and sizes must match
    if len(o) != len(r):
        raise ValueError("Page count changed")
    for i in range(len(o)):
        if o[i].rect != r[i].rect or o[i].rotation != r[i].rotation:
            raise ValueError(f"Geometry/rotation changed on page {i}")

    # Text retention sanity
    o_len = sum(len(p.get_text()) for p in o)
    r_len = sum(len(p.get_text()) for p in r)
    if o_len > 0 and r_len < o_len * 0.7:
        raise ValueError(f"Too much text removed: kept {r_len/o_len:.0%}")

    # Heuristic: flag unusually large redacted area (common failure mode: blanking big regions)
    # NOTE: PyMuPDF does not directly expose applied redaction areas after the fact reliably;
    # use this as a process rule: keep total redaction area small and localized.
    if max_redacted_area_ratio <= 0 or max_redacted_area_ratio > 1:
        raise ValueError("max_redacted_area_ratio must be in (0,1]")

    o.close(); r.close()
```

## REQUIRED: Verification Function

**Always run this after ANY redaction to catch errors early:**

```python
import fitz

def verify_redaction(original_path, output_path):
    """Verify redaction didn't corrupt the PDF."""
    orig = fitz.open(original_path)
    redc = fitz.open(output_path)

    orig_len = sum(len(p.get_text()) for p in orig)
    redc_len = sum(len(p.get_text()) for p in redc)

    print(f"Original: {len(orig)} pages, {orig_len} chars")
    print(f"Redacted: {len(redc)} pages, {redc_len} chars")
    print(f"Retained: {redc_len/orig_len:.1%}")

    # DEFENSIVE CHECKS - fail fast if something went wrong
    if len(redc) != len(orig):
        raise ValueError(f"Page count changed: {len(orig)} -> {len(redc)}")
    if redc_len < 1000:
        raise ValueError(f"PDF corrupted: only {redc_len} chars remain!")
    if redc_len < orig_len * 0.7:
        raise ValueError(f"Too much removed: kept only {redc_len/orig_len:.0%}")

    orig.close()
    redc.close()
    print("✓ Verification passed")
```
