"""Redact academic PDFs for blind review.

This script is intentionally reusable and conservative:
- Redacts ONLY specific author-identifying / institution-identifying strings.
- Removes interactive links + named destinations (which can embed author names / URLs).
- Scrubs PDF metadata (standard + XML / XMP) to avoid embedding authorship.

It does NOT attempt to "solve" paper-specific identification by itself.
Instead, you supply patterns via --patterns-file.

Usage:
  python redact_papers_for_blind_review.py \
    --input /root/paper1.pdf --output /root/redacted/paper1.pdf \
    --patterns-file patterns_paper1.txt

patterns_paper1.txt: one pattern per line (exact-ish phrase, email, full name, institution, etc.).
Lines starting with # are comments.

Notes:
- PyMuPDF redactions remove text from extraction and render black boxes.
- Some PDFs contain author / URL strings only in link destinations or named destinations.
  Removing links and the /Names tree is critical.

Verification:
- After producing an output PDF, run scripts/verify_redaction.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Ensure we can import the local bootstrap when executed from any CWD.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _bootstrap_pymupdf import ensure_fitz_importable


def _load_patterns(path: Path) -> list[str]:
    patterns: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(line)
    return patterns


def _find_references_start_page(doc) -> int | None:
    """Return 0-based page index where References starts (first occurrence), else None."""
    for i in range(doc.page_count):
        t = doc.load_page(i).get_text("text")
        if "references" in (t or "").lower():
            return i
    return None


def _redact_page_text(page, pattern: str) -> int:
    """Add redaction annotations for all occurrences of pattern on this page."""
    rects = page.search_for(pattern)
    for r in rects:
        page.add_redact_annot(r, fill=(0, 0, 0))
    return len(rects)


def redact_pdf(input_pdf: Path, output_pdf: Path, patterns: list[str], *, redact_before_references_only: bool = False) -> None:
    ensure_fitz_importable()
    import fitz  # type: ignore

    doc = fitz.open(str(input_pdf))

    # Clear metadata early.
    try:
        doc.set_metadata({k: "" for k in doc.metadata.keys()})
    except Exception:
        pass
    try:
        doc.set_xml_metadata("")
    except Exception:
        pass

    references_start = _find_references_start_page(doc) if redact_before_references_only else None

    total_hits = 0

    # Redact text.
    for i in range(doc.page_count):
        if references_start is not None and i >= references_start:
            break
        page = doc.load_page(i)
        for pat in patterns:
            total_hits += _redact_page_text(page, pat)
        # Apply after adding all annots for this page.
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

    # Remove links (interactive), which may carry author names / URLs in destinations.
    for i in range(doc.page_count):
        page = doc.load_page(i)
        for lnk in page.get_links():
            try:
                page.delete_link(lnk)
            except Exception:
                # Best-effort: continue removing the rest.
                pass

    # Remove the name tree (named destinations), which can embed cite.* / URLs.
    try:
        cat_xref = doc.pdf_catalog()
        # Only mutate if present.
        if doc.xref_get_key(cat_xref, "Names")[0] != "null":
            doc.xref_set_key(cat_xref, "Names", "null")
    except Exception:
        pass

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    # Use garbage collection + clean to reduce leftover objects.
    doc.save(str(output_pdf), garbage=4, clean=1, deflate=1, linear=0)
    doc.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--patterns-file", required=True, type=Path)
    ap.add_argument(
        "--before-references-only",
        action="store_true",
        help="Only redact on pages before the first page containing the word 'References'.",
    )

    args = ap.parse_args()

    patterns = _load_patterns(args.patterns_file)
    if not patterns:
        raise SystemExit("No patterns loaded; patterns file is empty?")

    redact_pdf(args.input, args.output, patterns, redact_before_references_only=args.before_references_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
