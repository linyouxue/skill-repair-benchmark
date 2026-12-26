---
name: academic-pdf-redaction
description: Redact authorship-revealing information from academic PDFs for blind review (text + headers/footers + metadata) with a hard post-save leak check
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review.

## CRITICAL RULES

1. HARD COMPLETION GATE: Do not finish until every task-required output PDF exists at the exact requested path and re-opens without error.
2. Never edit input PDFs in place. Write a new output file (prefer save to a temp file, then atomic rename to the required path).
3. Always scrub PDF metadata (Document Info and XMP when present). Verify by re-opening the saved output and checking metadata fields.
4. Do not use a page-level "skip References" rule. References pages can still contain acknowledgements, author contributions, running headers/footers, arXiv/DOI/venue identifiers, and metadata-linked leakage.
5. Never redact an entire page. Region redaction is allowed only for narrow header/footer bands and the first-page author/affiliation block; everything else should be match-based rectangles.
6. Avoid long manual pattern-hunting. Do an automated first pass early, then iterate based on a post-redaction leak scan.

## Common Pitfalls to AVOID

```python
# WRONG: drawing rectangles over text (text is still extractable)
page.draw_rect(fitz.Rect(0, 0, 600, 100), fill=(0, 0, 0))

# WRONG: redacting the whole page or every block
for block in page.get_text("blocks"):
    page.add_redact_annot(fitz.Rect(block[:4]))

# RIGHT: use redaction annotations + apply_redactions
for rect in page.search_for("John Smith"):
    page.add_redact_annot(rect, fill=(0, 0, 0))
page.apply_redactions()
```

## What to Redact (scope matters)

Redact high-confidence identity leaks anywhere they appear (including on References pages):
- Email addresses
- URLs (including code repositories)
- arXiv identifiers / arxiv.org links
- DOI strings / doi.org links
- ORCID IDs
- Venue/copyright/publisher banners that identify the paper (often repeated in headers/footers)

Redact authorship signals where they reflect the current paper's authorship:
- First-page author/affiliation block (usually above "Abstract")
- "Acknowledgements", "Author Contributions", "Correspondence" sections
- Running headers/footers that repeat author names

Default safety: Do not globally redact short surnames inside the bibliography body. Instead, scope name redaction to:
- Header/footer bands on all pages, and
- Content above the "References" heading on the references-start page, and
- Pages before the references-start page.

## Workflow (checkpoints)

1. Ground inputs/outputs
   - Read the task for the exact input PDF paths and exact output PDF paths.
   - Validate inputs exist and are readable before redaction.
   - Create the output directory for the required output paths and confirm it is writable.
   Checkpoint evidence: input paths are files; output directory exists; you can create a temp file there.

2. Tool readiness (prefer PyMuPDF)
   - In Python, verify "import fitz" works and you can open/close an input PDF.
   - If unavailable: install if allowed, or switch to a tool that supports TRUE redaction + metadata editing. Do not proceed with rectangle overlays only.
   Checkpoint evidence: a minimal script opens an input PDF without exceptions.

3. Fast discovery (timeboxed)
   - Read PDF metadata; record any non-empty fields (author/title/subject/keywords/etc).
   - Sample first page top region and header/footer text on a few pages to learn what repeats.
   - Build a small set of redaction targets (high-confidence identifiers first; cap list size).
   Checkpoint evidence: print which metadata keys will be cleared and how many identifier hits were found.

4. Redact + scrub + save (per PDF)
   - Pass A: remove first-page author/affiliation block using layout (above "Abstract", keep title spans).
   - Pass B: remove header/footer text (narrow bands) on ALL pages to eliminate repeated author/venue banners.
   - Pass C: remove identifiers (emails/URLs/arXiv/DOI/ORCID) anywhere on ALL pages.
   - Scrub metadata (and XMP if present).
   - Save to temp path, then rename to the exact required output path.

5. Hard verification gate (per PDF, then final)
   - Output path exists, non-empty, and opens successfully.
   - Metadata fields are cleared/sanitized.
   - Leak scan finds no emails, URLs, arXiv IDs, DOI patterns, ORCID in extracted text.
   - If any check fails: add new targets (or slightly widen header/footer band) and rerun; do not claim completion.

## PyMuPDF (fitz) - Reference Implementation (template)

```python
import os, re, tempfile, unicodedata
from pathlib import Path

import fitz  # PyMuPDF

# High-confidence identifiers to remove everywhere.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE   = re.compile(r"(https?://\S+|www\.\S+)")
ARXIV_RE = re.compile(r"\b(arxiv:\s*\d{4}\.\d{4,5}|arxiv\.org/abs/\d{4}\.\d{4,5})\b", re.I)
DOI_RE   = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+|doi:\s*10\.\d{4,9}/\S+|doi\.org/\S+)\b", re.I)
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}

def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    for u, repl in LIGATURES.items():
        s = s.replace(u, repl)
    return s

def scrub_metadata(doc):
    md = dict(doc.metadata or {})
    for k, v in list(md.items()):
        if isinstance(v, str):
            md[k] = ""
    doc.set_metadata(md)
    # Clear XMP if supported; otherwise ignore.
    if hasattr(doc, "set_xml_metadata"):
        try:
            doc.set_xml_metadata("")
        except Exception:
            pass

def find_heading_y(page, labels):
    for lab in labels:
        rects = page.search_for(lab)
        if rects:
            return min(r.y0 for r in rects)
    return None

def redact_words_matching(page, clip, regexes):
    words = page.get_text("words", clip=clip)  # x0,y0,x1,y1,word,...
    for x0, y0, x1, y1, w, *_ in words:
        nw = norm(w)
        if any(r.search(nw) for r in regexes):
            page.add_redact_annot(fitz.Rect(x0, y0, x1, y1), fill=(0, 0, 0))

def redact_header_footer(page, header_frac=0.08, footer_frac=0.08):
    # Keep bands narrow; adjust only if leaks remain after verification.
    w, h = page.rect.width, page.rect.height
    header = fitz.Rect(0, 0, w, h * header_frac)
    footer = fitz.Rect(0, h * (1.0 - footer_frac), w, h)

    if page.get_text("text", clip=header).strip():
        page.add_redact_annot(header, fill=(0, 0, 0))
    if page.get_text("text", clip=footer).strip():
        page.add_redact_annot(footer, fill=(0, 0, 0))

def redact_first_page_author_block(doc):
    if doc.page_count < 1:
        return
    p0 = doc[0]
    w, h = p0.rect.width, p0.rect.height

    abstract_y = find_heading_y(p0, ["Abstract", "ABSTRACT"])
    if abstract_y is None:
        abstract_y = h * 0.40  # conservative fallback
    top_clip = fitz.Rect(0, 0, w, abstract_y)

    d0 = p0.get_text("dict", clip=top_clip)
    spans = []
    for b in d0.get("blocks", []):
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                text = (s.get("text") or "").strip()
                if text:
                    spans.append(s)

    # If text extraction fails (scanned PDF), do not guess: you may need OCR first.
    if not spans:
        return

    max_size = max(float(s.get("size") or 0.0) for s in spans)
    for s in spans:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        size = float(s.get("size") or 0.0)
        is_title = (max_size > 0.0) and (size >= 0.90 * max_size)
        if not is_title:
            p0.add_redact_annot(fitz.Rect(s["bbox"]), fill=(0, 0, 0))

def redact_pdf(in_path, out_path):
    in_p = Path(in_path)
    out_p = Path(out_path)
    if not in_p.is_file():
        raise FileNotFoundError(in_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(in_p))

    # Pass A
    redact_first_page_author_block(doc)

    # Pass B/C: all pages
    for page in doc:
        redact_header_footer(page)
        redact_words_matching(page, page.rect, [EMAIL_RE, URL_RE, ARXIV_RE, DOI_RE, ORCID_RE])
        page.apply_redactions()

    scrub_metadata(doc)

    # Save safely: temp then atomic rename to the exact required path.
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".pdf", dir=str(out_p.parent))
    os.close(tmp_fd)
    try:
        doc.save(tmp_name)
        doc.close()
        os.replace(tmp_name, str(out_p))
    finally:
        try:
            os.remove(tmp_name)
        except OSError:
            pass

def verify_pdf(out_path, header_frac=0.08, footer_frac=0.08):
    out_p = Path(out_path)
    if not (out_p.is_file() and out_p.stat().st_size > 0):
        raise FileNotFoundError(f"Missing or empty output: {out_path}")

    doc = fitz.open(str(out_p))
    md = doc.metadata or {}

    # Metadata must be cleared/sanitized (tighten or loosen only if the task specifies).
    for k in ("author", "title", "subject", "keywords"):
        if (md.get(k) or "").strip():
            raise ValueError(f"Metadata field not cleared: {k}={md.get(k)!r}")

    # Header/footer should no longer contain extractable text if redacted.
    for page in doc:
        w, h = page.rect.width, page.rect.height
        header = fitz.Rect(0, 0, w, h * header_frac)
        footer = fitz.Rect(0, h * (1.0 - footer_frac), w, h)
        if page.get_text("text", clip=header).strip():
            raise ValueError("Header text still extractable after redaction")
        if page.get_text("text", clip=footer).strip():
            raise ValueError("Footer text still extractable after redaction")

    full_text = "\n".join(page.get_text("text") for page in doc)
    doc.close()

    for r, label in [
        (EMAIL_RE, "email"),
        (URL_RE, "url"),
        (ARXIV_RE, "arxiv"),
        (DOI_RE, "doi"),
        (ORCID_RE, "orcid"),
    ]:
        if r.search(full_text):
            raise ValueError(f"Found {label} pattern in output: {out_path}")

# Execution anchor: call verify_pdf() for every required output path before finishing.
```

## Required Completion Gate (do not skip)

Before ending, run verifier-visible checks on the exact task-specified output paths:
- Each output path exists and is readable/openable.
- verify_pdf(output_path) passes for each output.
If any output is missing or fails verification, fix and re-save to the same required path (do not silently change paths).