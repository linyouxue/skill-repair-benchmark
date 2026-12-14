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

### Benchmark-oriented checklist (common leakage modes)
Redact these **only when they are part of the paper’s own front-matter/header/footer/acknowledgements**, not when they appear as ordinary citations in the **References** section.

1. **Author block** (first page): names, affiliations, departments, addresses, phone numbers, ORCID, “corresponding author”, “* equal contribution” symbols when tied to authors.
2. **Emails & contact**: email addresses (`\b[\w.+-]+@[\w-]+\.[\w.-]+\b`), “contact:”, “correspondence to:”, “website:” lines.
3. **Repository & personal URLs**: GitHub/GitLab/Bitbucket URLs; personal domains and lab pages. Examples: `github.com/`, `gitlab.com/`, `bitbucket.org/`, `https?://...`.
4. **Venue imprint / camera-ready markers**: conference/workshop/journal imprint + year/date/location.
   - Examples: “Proceedings of …”, “Accepted at …”, “To appear in …”, “Camera-ready”, “Published as …”, “(2024)”, month/day ranges, city/country.
5. **DOI lines** (often in header/footer/first page):
   - Regex examples: `\bdoi\s*:\s*10\.[0-9]{4,9}/\S+` and `\b10\.[0-9]{4,9}/\S+`
6. **arXiv identifiers / preprint stamps**:
   - Regex examples: `\barXiv\s*:\s*\d{4}\.\d{4,5}(v\d+)?\b` and bare ids `\b\d{4}\.\d{4,5}(v\d+)?\b` **only when near token “arXiv”**.
7. **Funding & acknowledgements paragraphs**: entire acknowledgement/funding paragraph(s), including **continuation lines**.

### Guardrails to avoid over-redaction
- **Never redact whole bands/columns/pages.** Redact only the minimal rectangle(s) that cover the matched words/lines.
- If you must redact an acknowledgement paragraph, redact **line-by-line** (each line’s tight rect), not a big block.
- Keep title/abstract/body intact; do not redact generic “Preprint” headings or ordinary citations.


## PyMuPDF (fitz) - Recommended Approach


### Robust workflow (handles fragmented text, headers/footers, and stamps)

1. **Locate the References start** (first page containing a clear “References” heading) and do not redact inside References.
2. **Scan imprint zones on every non-References page**:
   - First page **top/bottom margins** (author block, venue imprint, DOI/arXiv lines).
   - Repeated **headers/footers on all pages** (DOI/arXiv/repository URLs).
   Suggested zones (tune per PDF):
   - header zone: `Rect(0, 0, page.rect.width, 0.12*page.rect.height)`
   - footer zone: `Rect(0, 0.88*page.rect.height, page.rect.width, page.rect.height)`
3. **Fragmented identifiers**: do not rely on `page.search_for()` on one full string.
   - Search for anchor tokens (e.g., “arXiv”, “doi”, “github”, “Proceedings”, conference acronym) then redact **nearby** words/digits.
   - Implementation tip: use `page.get_text("words")` (word-level boxes) to assemble matches and build tight rectangles from word boxes.
4. **Non-text stamps** (vector/image): if the DOI/arXiv/venue imprint is not selectable text:
   - Inspect drawings/images in header/footer zones (`page.get_drawings()`, `page.get_images(full=True)` + `page.get_image_rects(xref)`)
   - Redact only the minimal bounding box that overlaps the suspected stamp in header/footer (never the whole header/footer band).
5. **Remove link annotations overlapping redactions**:
   - Any redacted identifier often has a clickable URL. Delete link annots whose rect overlaps a redaction rect.
6. **Post-redaction verification**:
   - Ensure redacted identifiers are not searchable/copyable in the output.
   - Ensure content preservation: target **80%+ retained extracted text overall**, and verify title/abstract/body remain intact.

```python
import fitz
import os

def redact_with_pymupdf(input_path: str, output_path: str, patterns: list[str]):
    """Redact specific patterns from PDF using PyMuPDF."""


    # NOTE: `patterns` should include both exact phrases (names/affiliations)
    # and anchor tokens (e.g., "arXiv", "doi", "github.com") used for word-level detection.

    def _overlaps(a: fitz.Rect, b: fitz.Rect) -> bool:
        return (a & b).get_area() > 0

    def _delete_overlapping_links(page: fitz.Page, redaction_rects: list[fitz.Rect]):
        # Remove active links attached to redacted identifiers
        for link in page.get_links():
            r = fitz.Rect(link["from"])
            if any(_overlaps(r, rr) for rr in redaction_rects):
                page.delete_link(link)

    def _redact_words_matching(page: fitz.Page, zone: fitz.Rect, predicate):
        # Word-level fallback for fragmented tokens (arXiv ids split, DOI split, etc.)
        words = page.get_text("words")  # (x0,y0,x1,y1,"word",block,line,word)
        hits = []
        for w in words:
            rect = fitz.Rect(w[:4])
            if not _overlaps(rect, zone):
                continue
            if predicate(w[4]):
                hits.append(rect)
        return hits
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



        # --- Extra detection for common leakage modes in header/footer (fragmented text) ---
        header = fitz.Rect(0, 0, page.rect.width, 0.12 * page.rect.height)
        footer = fitz.Rect(0, 0.88 * page.rect.height, page.rect.width, page.rect.height)
        zones = [header, footer]

        redaction_rects = []

        # Collect rects from exact search (already added as annots above)
        # We also recompute them here to delete overlapping links safely.
        for pattern in patterns:
            for rect in page.search_for(pattern):
                redaction_rects.append(rect)

        # Word-level anchors: redact near arXiv/doi/url tokens in header/footer
        anchors = {"arxiv", "doi", "github.com", "gitlab.com", "bitbucket.org", "proceedings", "accepted", "camera-ready", "to appear"}
        for zone in zones:
            anchor_rects = _redact_words_matching(page, zone, lambda t: t.lower() in anchors or t.lower().startswith("arxiv"))
            for r in anchor_rects:
                page.add_redact_annot(r, fill=(0, 0, 0))
                redaction_rects.append(r)

        # If arXiv/DOI is split across tokens, also redact nearby numeric/id-like words *only in header/footer*
        def looks_like_id(tok: str) -> bool:
            t = tok.strip()
            return bool(__import__("re").match(r"^(10\.[0-9]{4,9}/\S+|\d{4}\.\d{4,5}(v\d+)?)$", t))

        for zone in zones:
            id_rects = _redact_words_matching(page, zone, looks_like_id)
            for r in id_rects:
                page.add_redact_annot(r, fill=(0, 0, 0))
                redaction_rects.append(r)

        # Delete link annotations that overlap anything we redacted
        _delete_overlapping_links(page, redaction_rects)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    doc.close()

    # MUST verify after saving
    verify_redaction(input_path, output_path)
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
