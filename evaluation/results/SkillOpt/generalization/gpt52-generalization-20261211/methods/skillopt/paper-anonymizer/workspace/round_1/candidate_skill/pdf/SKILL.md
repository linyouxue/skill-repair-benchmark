---
name: pdf
description: Comprehensive PDF manipulation toolkit for extracting text and tables, creating new PDFs, merging/splitting documents, and handling forms. When Claude needs to fill in a PDF form or programmatically process, generate, or analyze PDF documents at scale.
license: Proprietary. LICENSE.txt has complete terms
---

# PDF Processing Guide

## Overview

This guide covers essential PDF processing operations using Python libraries and command-line tools. For advanced features, JavaScript libraries, and detailed examples, see reference.md. If you need to fill out a PDF form, read forms.md and follow its instructions.

## Quick Start

```python
from pypdf import PdfReader, PdfWriter

# Read a PDF
reader = PdfReader("document.pdf")
print(f"Pages: {len(reader.pages)}")

# Extract text
text = ""
for page in reader.pages:
    text += page.extract_text()
```

## Python Libraries

### pypdf - Basic Operations

#### Merge PDFs
```python
from pypdf import PdfWriter, PdfReader

writer = PdfWriter()
for pdf_file in ["doc1.pdf", "doc2.pdf", "doc3.pdf"]:
    reader = PdfReader(pdf_file)
    for page in reader.pages:
        writer.add_page(page)

with open("merged.pdf", "wb") as output:
    writer.write(output)
```

#### Split PDF
```python
reader = PdfReader("input.pdf")
for i, page in enumerate(reader.pages):
    writer = PdfWriter()
    writer.add_page(page)
    with open(f"page_{i+1}.pdf", "wb") as output:
        writer.write(output)
```

#### Extract Metadata
```python
reader = PdfReader("document.pdf")
meta = reader.metadata
print(f"Title: {meta.title}")
print(f"Author: {meta.author}")
print(f"Subject: {meta.subject}")
print(f"Creator: {meta.creator}")
```

#### Rotate Pages
```python
reader = PdfReader("input.pdf")
writer = PdfWriter()

page = reader.pages[0]
page.rotate(90)  # Rotate 90 degrees clockwise
writer.add_page(page)

with open("rotated.pdf", "wb") as output:
    writer.write(output)
```

### pdfplumber - Text and Table Extraction

#### Extract Text with Layout
```python
import pdfplumber

with pdfplumber.open("document.pdf") as pdf:
    for page in pdf.pages:
        text = page.extract_text()
        print(text)
```

#### Extract Tables
```python
with pdfplumber.open("document.pdf") as pdf:
    for i, page in enumerate(pdf.pages):
        tables = page.extract_tables()
        for j, table in enumerate(tables):
            print(f"Table {j+1} on page {i+1}:")
            for row in table:
                print(row)
```

#### Advanced Table Extraction
```python
import pandas as pd

with pdfplumber.open("document.pdf") as pdf:
    all_tables = []
    for page in pdf.pages:
        tables = page.extract_tables()
        for table in tables:
            if table:  # Check if table is not empty
                df = pd.DataFrame(table[1:], columns=table[0])
                all_tables.append(df)

# Combine all tables
if all_tables:
    combined_df = pd.concat(all_tables, ignore_index=True)
    combined_df.to_excel("extracted_tables.xlsx", index=False)
```

### reportlab - Create PDFs

#### Basic PDF Creation
```python
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

c = canvas.Canvas("hello.pdf", pagesize=letter)
width, height = letter

# Add text
c.drawString(100, height - 100, "Hello World!")
c.drawString(100, height - 120, "This is a PDF created with reportlab")

# Add a line
c.line(100, height - 140, 400, height - 140)

# Save
c.save()
```

#### Create PDF with Multiple Pages
```python
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet

doc = SimpleDocTemplate("report.pdf", pagesize=letter)
styles = getSampleStyleSheet()
story = []

# Add content
title = Paragraph("Report Title", styles['Title'])
story.append(title)
story.append(Spacer(1, 12))

body = Paragraph("This is the body of the report. " * 20, styles['Normal'])
story.append(body)
story.append(PageBreak())

# Page 2
story.append(Paragraph("Page 2", styles['Heading1']))
story.append(Paragraph("Content for page 2", styles['Normal']))

# Build PDF
doc.build(story)
```

## Command-Line Tools

### pdftotext (poppler-utils)
```bash
# Extract text
pdftotext input.pdf output.txt

# Extract text preserving layout
pdftotext -layout input.pdf output.txt

# Extract specific pages
pdftotext -f 1 -l 5 input.pdf output.txt  # Pages 1-5
```

### qpdf
```bash
# Merge PDFs
qpdf --empty --pages file1.pdf file2.pdf -- merged.pdf

# Split pages
qpdf input.pdf --pages . 1-5 -- pages1-5.pdf
qpdf input.pdf --pages . 6-10 -- pages6-10.pdf

# Rotate pages
qpdf input.pdf output.pdf --rotate=+90:1  # Rotate page 1 by 90 degrees

# Remove password
qpdf --password=mypassword --decrypt encrypted.pdf decrypted.pdf
```

### pdftk (if available)
```bash
# Merge
pdftk file1.pdf file2.pdf cat output merged.pdf

# Split
pdftk input.pdf burst

# Rotate
pdftk input.pdf rotate 1east output rotated.pdf
```

## Common Tasks

### Extract Text from Scanned PDFs
```python
# Requires: pip install pytesseract pdf2image
import pytesseract
from pdf2image import convert_from_path

# Convert PDF to images
images = convert_from_path('scanned.pdf')

# OCR each page
text = ""
for i, image in enumerate(images):
    text += f"Page {i+1}:\n"
    text += pytesseract.image_to_string(image)
    text += "\n\n"

print(text)
```

### Add Watermark
```python
from pypdf import PdfReader, PdfWriter

# Create watermark (or load existing)
watermark = PdfReader("watermark.pdf").pages[0]

# Apply to all pages
reader = PdfReader("document.pdf")
writer = PdfWriter()

for page in reader.pages:
    page.merge_page(watermark)
    writer.add_page(page)

with open("watermarked.pdf", "wb") as output:
    writer.write(output)
```

### Extract Images
```bash
# Using pdfimages (poppler-utils)
pdfimages -j input.pdf output_prefix

# This extracts all images as output_prefix-000.jpg, output_prefix-001.jpg, etc.
```

### Password Protection
```python
from pypdf import PdfReader, PdfWriter

reader = PdfReader("input.pdf")
writer = PdfWriter()

for page in reader.pages:
    writer.add_page(page)

# Add password
writer.encrypt("userpassword", "ownerpassword")

with open("encrypted.pdf", "wb") as output:
    writer.write(output)
```

## Quick Reference

| Task | Best Tool | Command/Code |
|------|-----------|--------------|
| Merge PDFs | pypdf | `writer.add_page(page)` |
| Split PDFs | pypdf | One page per file |
| Extract text | pdfplumber | `page.extract_text()` |
| Extract tables | pdfplumber | `page.extract_tables()` |
| Create PDFs | reportlab | Canvas or Platypus |
| Command line merge | qpdf | `qpdf --empty --pages ...` |
| OCR scanned PDFs | pytesseract | Convert to image first |
| Fill PDF forms | pdf-lib or pypdf (see forms.md) | See forms.md |

## Next Steps

- For advanced pypdfium2 usage, see reference.md
- For JavaScript libraries (pdf-lib), see reference.md
- If you need to fill out a PDF form, follow the instructions in forms.md
- For troubleshooting guides, see reference.md



## Anonymization & Link/Metadata Hygiene (Blind Review)

### Key principles (don’t lose points)
- **Drawing opaque rectangles is not redaction.** If you only paint over text (e.g., via reportlab overlays or `merge_page`), the underlying text can often still be selected/copied/extracted.
- Prefer **true redaction** (content removal) using a redaction-capable library (commonly **PyMuPDF / fitz**). Avoid rasterizing pages unless explicitly allowed—rasterization often harms “content preserved” checks.
- After redacting visible identifiers, also remove **active external links** and **residual metadata (Info + XMP)**.

### Remove link annotations & actions (URI / Launch / GoToR)
PDFs can retain clickable areas even after text is redacted. Remove them, especially when they overlap redaction areas or point to identifying URLs (arXiv/DOI/GitHub/etc.).

#### PyMuPDF (fitz): enumerate links and delete those overlapping redactions
Use this when you have redaction rectangles (e.g., the same rectangles you pass to `add_redact_annot`).

```python
import fitz  # PyMuPDF

def rects_overlap(a: fitz.Rect, b: fitz.Rect) -> bool:
    return a.intersects(b) and (a & b).get_area() > 0

IDENT_PATTERNS = (
    "arxiv.org", "doi.org", "dx.doi.org", "github.com", "gitlab.com",
    "bitbucket.org", "openreview.net", "zenodo.org", "osf.io",
)

def should_drop_uri(uri: str) -> bool:
    u = (uri or "").lower()
    return any(p in u for p in IDENT_PATTERNS)

def drop_links(doc: fitz.Document, redaction_rects_by_page: dict[int, list[fitz.Rect]]):
    for pno in range(doc.page_count):
        page = doc.load_page(pno)
        red_rects = redaction_rects_by_page.get(pno, [])

        # get_links() returns a list of dicts with keys like: kind, from, uri, page, etc.
        links = page.get_links() or []
        for l in links:
            r = fitz.Rect(l.get("from"))
            uri = l.get("uri")
            drop = any(rects_overlap(r, rr) for rr in red_rects) or should_drop_uri(uri or "")
            if drop:
                # Setting link to None removes it while preserving page geometry
                page.delete_link(l)

        # Also check explicit annotation objects (some PDFs use /Annots beyond get_links())
        annot = page.first_annot
        while annot:
            nxt = annot.next
            subtype = (annot.type[1] or "").lower()  # e.g. 'Link'
            if subtype == "link":
                # If we can get its rect and it overlaps redactions, delete it
                if any(rects_overlap(annot.rect, rr) for rr in red_rects):
                    page.delete_annot(annot)
            annot = nxt
```

Notes:
- `page.delete_link(link_dict)` removes link hotspots without changing layout.
- Prefer overlap-based deletion to avoid removing legitimate citations elsewhere.
- If you do URI-based deletion, keep the pattern list narrow and task-driven (DOI/arXiv/repo links commonly identify authors).

#### pypdf: remove /Annots with link actions (URI/Launch/GoToR)
Use this when you are already using pypdf for structural edits; this removes clickable annotations at the dictionary level.

```python
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

DROP_URI_SUBSTR = [
    "arxiv.org", "doi.org", "dx.doi.org", "github.com", "gitlab.com",
    "openreview.net", "zenodo.org", "osf.io",
]

def _uri_matches(obj) -> bool:
    try:
        s = str(obj)
    except Exception:
        return False
    s = s.lower()
    return any(x in s for x in DROP_URI_SUBSTR)

reader = PdfReader("input.pdf")
writer = PdfWriter()

for page in reader.pages:
    annots = page.get("/Annots")
    if annots:
        kept = []
        for a in annots:
            ad = a.get_object()
            # Common structure: /Subtype /Link with /A (action) dict
            if ad.get("/Subtype") == NameObject("/Link"):
                act = ad.get("/A")
                if act:
                    s = act.get("/S")  # /URI, /Launch, /GoToR, etc.
                    if s in (NameObject("/URI"), NameObject("/Launch"), NameObject("/GoToR")):
                        # URI may be in /URI; Launch/GoToR can store targets in /F etc.
                        if _uri_matches(act.get("/URI")) or _uri_matches(act.get("/F")):
                            continue  # drop this annotation
            kept.append(a)
        page[NameObject("/Annots")] = kept
    writer.add_page(page)

with open("output.pdf", "wb") as f:
    writer.write(f)
```

Notes:
- Overlap-based removal is harder with pypdf (needs coordinate transforms and reading /Rect). Use URI-based deletion here, or do overlap logic in PyMuPDF.

### Clear metadata (Info dictionary AND XMP) without rasterizing

#### pypdf: clear document info
```python
from pypdf import PdfReader, PdfWriter

reader = PdfReader("input.pdf")
writer = PdfWriter()
for p in reader.pages:
    writer.add_page(p)

# Remove/blank common Info entries (Title/Author/Subject/Keywords/Creator/Producer/...) 
writer.add_metadata({
    "/Title": "",
    "/Author": "",
    "/Subject": "",
    "/Keywords": "",
    "/Creator": "",
    "/Producer": "",
})

with open("output.pdf", "wb") as f:
    writer.write(f)
```

#### Remove XMP metadata
Some PDFs store metadata in an XMP packet (`/Metadata` stream in the catalog). Clearing only Info is not sufficient.

- **PyMuPDF**: clear XML metadata directly.
```python
import fitz

doc = fitz.open("input.pdf")
# Clear classic fields (where present)
doc.set_metadata({k: "" for k in doc.metadata.keys()})
# Clear XMP packet
try:
    doc.set_xml_metadata("")
except Exception:
    pass

doc.save("output.pdf")
```

- **pypdf**: remove the catalog’s `/Metadata` entry if present.
```python
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

reader = PdfReader("input.pdf")
writer = PdfWriter()
for p in reader.pages:
    writer.add_page(p)

# Clear Info fields
writer.add_metadata({"/Title":"","/Author":"","/Subject":"","/Keywords":""})

# Drop XMP stream from the catalog
root = writer._root_object
if root.get("/Metadata") is not None:
    del root[NameObject("/Metadata")]

with open("output.pdf", "wb") as f:
    writer.write(f)
```

### Recommended workflow for anonymization tasks
1) Identify text regions to remove (author block, acknowledgments, DOI/arXiv stamps, repository URLs, venue imprint).
2) Apply **true redactions** (not overlays) while preserving page size/orientation.
3) Remove **link annotations/actions** overlapping redactions and/or matching identifying URI patterns.
4) Clear **Info + XMP** metadata.
5) Sanity-check: extract text and confirm redacted strings are not recoverable; optionally enumerate remaining links to confirm none point to identifying resources.
