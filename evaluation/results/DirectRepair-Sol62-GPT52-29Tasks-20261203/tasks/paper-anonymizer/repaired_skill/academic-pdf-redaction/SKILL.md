---
name: academic-pdf-redaction
description: Anonymize academic PDFs for blind review while preserving their research content and citations. Use for author, affiliation, arXiv, DOI, venue, or other authorship leaks in PDF pages or metadata.
---

# Anonymize academic PDFs for blind review

Remove evidence that identifies **this manuscript and its authors**. Preserve the paper title, abstract, body, tables, equations, figures, appendices, and normal citations, including self-citations. An arXiv ID, DOI, venue, or author name in an ordinary citation to **another work** is not a leak to redact. Never run global name, arXiv, DOI, or venue substitutions over the bibliography. If a link or entry actually points to the exact manuscript being anonymized, review that item separately.

## 1. Inspect every original before making a plan

Use the bundled [`scripts/redact.py`](scripts/redact.py) with Python 3 and PyMuPDF 1.24 or newer (`python3 -m pip install PyMuPDF` if needed). In these examples `SCRIPT` is the path to `scripts/redact.py` in this skill:

```sh
python3 "$SCRIPT" inspect input.pdf --pages 1
python3 "$SCRIPT" inspect input.pdf \
  --grep 'acknowledg|supported by|funded|grant|thank|correspond|equal.contribut|arxiv|doi|orcid|https?://|github|project page|copyright|proceedings|references|bibliography|appendix' \
  --context 2
pdftotext -layout input.pdf input-layout.txt  # if Poppler is available
pdftoppm -f 1 -l 1 -r 120 -png input.pdf first-page
```

The inspector gives 1-based page and line numbers, text and bounds, non-GoTo link destinations/xrefs, image locations, annotations, document Info/XMP, and locations of imported PDF provenance. Use only a few pages or a `--grep` filter to keep output manageable. Read the surrounding lines and inspect the rendered page, including its margins; text extraction can miss graphics, outlines, watermarks and non-text logos. Inspect analogous pages and figure/appendix headers as needed. For scanned or outlined content use OCR or visual inspection to locate the exact material; never assume that extraction with zero hits means it is safe.

Build a per-paper inventory on **both** surfaces:

- **Page content:** Byline (including wraps, initials, quotes and superscripts), affiliations, correspondence/email, ORCIDs, author bios, contributions, identifying acknowledgments/funding/grant or allocation IDs, identifying project/repository/data/demo links. Check conference banner, logo, date/location, proceedings copyright, printed proceedings pagination if identifying, DOI, and the *entire* preprint stamp (often rotated in a side margin, with identifier, category, version, date). Check headers, footnotes, figures and appendices too. When a sentence mixes disclosure with substantive content, remove only the identifying clause or link; keep the rest.
- **Non-page content:** Inspect link **targets**, including invisible or split clickable regions; remove identifying targets, not unrelated links. Look beyond standard PDF properties: trailer `/Info` can have custom `/arXivID`, `/DOI` or other keys; XMP (`/Metadata`) is separate. Imported pages and figures can carry `/PTEX.InfoDict`, `/PTEX.FileName` and other `/PTEX.*` provenance in Form XObjects. Check bookmarks, page labels, attachments, annotations and unusual document objects as well.

Locate the **actual bibliography**, e.g. a standalone `References`, `6. References` or `Bibliography` heading, and determine where entries begin and end in the layout. Do not treat the first substring `references`, or even the first page with a heading, as a cutoff: substantive text may share the page, a footer is not a citation, and appendices can follow the bibliography. Preserve bibliographic text as printed, including ordinary arXiv/DOI URLs, publication venues and author names. Do not chase those hits in the final leak scan.

## 2. Make a reviewed, page-local plan and apply once from the original

Create a separate JSON plan per input. Copy **exact** `expect` lines from the inspector (excluding page/line labels and coordinates). Use `match` for a unique exact substring within that line, or omit it when the whole line is identifying (e.g. a complete byline, footer, or rotated stamp). Select both halves of a wrapped name, link, affiliation or grant; do not broaden a search to a surname, city or ID fragment on every page. For front matter, selecting the inspected lines also removes stray punctuation and affiliation markers. Review each planned deletion in context. The same document's plain-language title or a generic “Preprint” label is not an explicit author or venue identifier by itself.

Example plan with illustrative numbers and text:

```json
{
  "text": [
    {"page": 1, "line": 4, "expect": "Jane Example¹ and Alex Sample²"},
    {"page": 2, "line": 71, "expect": "Source code: https://example.org/jane/project", "match": "https://example.org/jane/project"}
  ],
  "links": [
    {"page": 2, "xref": 42, "target": "https://example.org/jane/project"}
  ],
  "media": [
    {"page": 1, "kind": "image", "rect": [510, 20, 550, 44]}
  ],
  "clear_page_labels": true
}
```

Omit unused groups and flags. Media rectangles must be in the inspector's unrotated PyMuPDF point coordinates (top-left origin), enclose only the verified logo/watermark, and avoid unrelated content. Leave a small margin around the reported image bounds to account for rounding; `kind: "image"` removes a whole image placement. For a confirmed vector mark, `kind: "vector"` removes overlapping vector paths; inspect the result for unintended removals. Do not use page/block-sized masks or draw a rectangle over recoverable content. Prefer source-based regeneration or localized image editing/replacement if identifying content shares a raster or vector object with a substantive figure. Review that the original image/stream is not recoverable from the output.

Explicitly list identifying links even if they overlap selected text. Set `clear_outline` only if inspected bookmarks disclose identity and cannot be safely kept; `clear_page_labels` only when labels are identifying. Set `remove_annotations` only after review confirms annotations are unnecessary for the paper; the helper otherwise stops on annotations, and does not handle interactive forms. For complex PDFs with actions, access layers, embedded media, alternate text/tags or identities in custom objects not covered by the helper, inspect and sanitize those channels separately or regenerate from a clean source. The helper is not a universal PDF security scrubber.

```sh
python3 "$SCRIPT" apply input.pdf plan.json /requested/path/output.pdf
```

The script edits the text layer with PDF redaction operations, keeping image/graphics redaction off for text edits. It removes the complete Info and XMP dictionaries, recognized provenance on nested objects and embedded file entries; then fully rewrites and garbage-collects into a candidate file, without keeping the original trailer ID. It reopens that PDF and checks the glyphs and positions **on each page** against the original minus the planned targets; checks page sizes, image placements, links, and metadata; then publishes to the requested output path. It checks adjacent glyphs before applying edits. If it reports mismatches, inspect the source and candidate plan; tighten the targets or use a safer method. Don't lower acceptance thresholds or ignore a failed check. Always reapply from the original instead of layering more edits on an already-redacted output.

## 3. Independently validate the saved PDFs

- Reopen each requested file. Compare extracted text with the original page by page (`pdftotext -layout` if available). Verify changed text is **only** the intended targets and preserve the bibliography entries (including self-citations), headings and key content in body and appendices. Aggregate retention is at most a sanity check; high retention can hide damaged citations, tables or individual paragraphs.
- Re-run `inspect` and check `pdfinfo` and `pdfinfo -meta` if available. Search for **specific manuscript identifiers**, names outside citations, emails/handles, exact arXiv number with and without prefix/version, exact DOI and venue statement, and their URL/metadata variants. Check the actual link actions and Info/XMP/nested metadata, not just extraction. Check cropped, rotated and wrapped text using both reading order and coordinates. Classify each residual hit by context before editing; ordinary references should remain.
- Render every changed page, compare against the original, and confirm the selected material is absent rather than covered while nearby text, charts, and tables are unchanged. Check visibility of logos and stamps. If there are apparent extraction gaps or mismatches, investigate before delivering.
- Verify original page counts and the requested filenames. Report what was removed and that ordinary citations were retained. Do not promise anonymity against matching unchanged titles or scientific content to a publicly available paper.
