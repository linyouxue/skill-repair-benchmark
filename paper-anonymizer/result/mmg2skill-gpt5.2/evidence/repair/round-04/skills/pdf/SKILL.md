---
name: pdf
description: Comprehensive PDF manipulation toolkit for extracting text and tables, creating new PDFs, merging/splitting documents, and handling forms. When Claude needs to fill in a PDF form or programmatically process, generate, or analyze PDF documents at scale.
license: Proprietary. LICENSE.txt has complete terms
---

## Steps
1. **Pick the right tool for the job:**
   - Use **pypdf** for basic structure/metadata/merge/split.
   - Use **pdfplumber** for layout-aware text extraction and tables.
   - Use **poppler-utils** (`pdftotext`, `pdftoppm`, `pdfimages`) for fast CLI extraction/rendering.
   - Use **qpdf** for robust CLI merge/split/repair and encryption operations.
2. **Extract/inspect text or metadata** to guide downstream processing (e.g., validation, auditing).
3. **Apply transformations** (merge/split/rotate/watermark/forms) using the smallest reliable toolchain.
4. **Validate outputs** (page counts, text presence, metadata) after writing. In terminal runners that accept only **one shell command per call**, execute each check as a separate call (or chain with `&&` in a single command string)—don’t send multiple newline-separated commands at once.

## Expected Result
You can reliably inspect, extract, and transform PDFs (text, pages, metadata, images, forms) using standard Python and CLI tools, with post-operation checks to ensure outputs are correct.
