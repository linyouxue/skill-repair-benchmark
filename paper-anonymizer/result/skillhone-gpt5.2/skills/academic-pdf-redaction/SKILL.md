---
name: academic-pdf-redaction
description: Redact identifying information from academic PDFs for blind review (true PDF redactions + metadata/link scrubbing)
---

# Academic PDF Redaction for Blind Review

This skill describes a **reusable, safe** workflow to anonymize academic papers (PDFs) for blind review.

The goal is to **remove authorship signals** while keeping the paper readable.

## What must be anonymized (non-exhaustive)

- Author names (including running headers / footers)
- Affiliations, labs, institutions
- Emails and contact lines
- Funding / acknowledgements that name authors or institutions
- Venue identifiers (e.g., “INTERSPEECH 2021”, journal mastheads) if they leak identity
- arXiv identifiers, DOIs, repository URLs that link to author identities
- PDF metadata and embedded XML/XMP metadata that contains author names
- Interactive links / named destinations whose **destination names** can embed author names

## CRITICAL RULES (learned from real failures)

1. **Use true redactions (remove text objects), not just drawing black rectangles.**
   - Drawing rectangles leaves text extractable.
2. **Do not assume “skip References” is always correct.**
   - References can include URLs or personal homepages; you may still need to redact them.
   - Prefer: redact *only* what is identifying (URLs, personal emails/domains) rather than removing the entire section.
3. **Scrub metadata + links + named destinations.**
   - Even when on-page text is redacted, author names / URLs can remain in:
     - PDF XMP metadata (`dc:creator`, `dc:identifier`, etc.)
     - link annotations (URI actions)
     - named destinations in the PDF catalog `/Names` tree (e.g., `cite.SurnameYYYY`)
4. **Verify outputs programmatically.**
   - Check page count unchanged.
   - Check most text remains.
   - Check leak terms are absent from both **extracted text** and **raw PDF bytes**.

## Recommended implementation: PyMuPDF (fitz)

### Dependency bootstrap (important)

Many runtimes do **not** preinstall PDF libraries. Avoid system installs.

- Preferred: vendor PyMuPDF under `skills/academic-pdf-redaction/_deps/`
- Fallback: `pip install --user pymupdf`

A reusable bootstrap is provided:

- `scripts/_bootstrap_pymupdf.py`

### Reusable scripts

- `scripts/redact_papers_for_blind_review.py`
  - Applies text redactions for patterns you supply
  - Clears PDF metadata and XML/XMP metadata
  - Deletes links
  - Removes the catalog `/Names` entry (named destinations)

- `scripts/verify_redaction.py`
  - Validates page count + retained text ratio
  - Checks leak terms in extracted text
  - Checks leak terms in raw PDF bytes (to catch metadata/link/name-tree leaks)

See `scripts/README.md` for usage.

## How to choose patterns / leak terms

Create a **paper-specific** terms list (one per line). Include:

- full author names (and sometimes surnames if they appear in headers)
- affiliations / institution names
- emails and email domains
- arXiv IDs, DOI strings
- venue strings that would identify the authors
- repository URLs / organization names

Keep patterns as specific as possible to reduce collateral redactions.

## Common pitfalls to avoid

- **Redacting every text block on a page** (destroys paper readability)
- **Only redacting the title page** (running headers, acknowledgements, PDF metadata often still leak)
- **Only checking extracted text** (raw bytes can still contain author names in metadata or destination names)

## Minimal post-run verification checklist

For each redacted PDF:

- [ ] Page count identical to original
- [ ] Retained extracted text ≥ 70% (tune if you intentionally remove large identity blocks)
- [ ] Leak terms NOT present in extracted text
- [ ] Leak terms NOT present in PDF bytes
- [ ] Visual spot-check key pages (title page, acknowledgements, first references page)
