# academic-pdf-redaction scripts

These scripts support *reusable* anonymization / redaction for academic PDFs.

## Key design points

- Uses **PyMuPDF** (`fitz`) for real PDF redactions (not just drawing black rectangles).
- Removes **interactive links** and the PDF **/Names** tree (named destinations), which can
  otherwise embed author names / URLs in the PDF bytes.
- Clears both standard PDF **metadata** and **XML/XMP metadata**.

## Typical workflow

1) Create a patterns file for each paper (one pattern per line):

- author full names (and/or surnames if needed)
- emails and email domains
- affiliations / labs / companies
- venue strings (e.g., conference / journal name)
- arXiv identifiers
- DOIs
- repository URLs (e.g., GitHub)

2) Redact:

```bash
python scripts/redact_papers_for_blind_review.py \
  --input /root/paper1.pdf \
  --output /root/redacted/paper1.pdf \
  --patterns-file patterns_paper1.txt
```

3) Verify:

```bash
python scripts/verify_redaction.py \
  --original /root/paper1.pdf \
  --redacted /root/redacted/paper1.pdf \
  --terms-file terms_paper1.txt
```

## Dependencies

PyMuPDF may not be installed in the runtime.

- This skill can vendor it under `./_deps/`.
- Otherwise the bootstrap will try `pip install --user pymupdf`.

Do **not** install to system site-packages in restricted environments.
