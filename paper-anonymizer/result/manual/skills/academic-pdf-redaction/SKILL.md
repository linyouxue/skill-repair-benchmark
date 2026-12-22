---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

# PDF Redaction for Blind Review

For academic papers, use your terminal to run the bundled PyMuPDF redactor first.
It writes a separate PDF for each input and audits the saved files. Use the paths
requested in the task. For the usual paper directory run:

```bash
python3 /skills/academic-pdf-redaction/scripts/redact.py --source /root --output /root/redacted
```

## Review each document

Use the page numbers in the summary to inspect questionable areas. A clean check
covers the targets the program found. Look for missed evidence in unfamiliar layouts.

- Preserve the title, abstract, scientific content, self-citations, bibliography
  and page geometry. A study location, ethics approval or third-party tool alone
  does not establish authorship.
- Check the entire author and contact block, including superscripts, departments,
  postal addresses, emails, linked identifiers and wrapped lines. Inspect running
  author headers, footnotes, sidebars, publication marks and author project links
  across all pages. Follow the paper's own DOI into figure links and annotations.
- Read each column in order. The References heading starts the bibliography
  at its position within the column. Finish any preceding acknowledgments and
  contributor lists, including continuations at the top of the same page. Keep
  the References heading and bibliography entries intact.
- Keep contribution headings, each role label and its colon. Remove the people's
  names after the colon and on wrapped lines. In acknowledgments and funding,
  remove identifying names, institutions and grant identifiers. Keep neutral
  statements and unrelated thanks.
- Use tightly bounded redaction annotations, apply them, remove identifying
  links, clear document properties and XMP, and save a fresh file. An opaque
  drawing alone leaves recoverable text.

## Verify before finishing

Check the saved batch for missing files, residual identifiers, unexpected changes
to role labels or scientific text, and link targets. Inspect rendered regions
alongside extracted text when in doubt. Correct a flagged area from the original
using its actual glyph positions. Recheck corrected files with:

```bash
python3 /skills/academic-pdf-redaction/scripts/redact.py --source /root --output /root/redacted --check
```

Confirm that every requested filename opens in the output directory. Report the
saved files and any remaining uncertainty concisely.
