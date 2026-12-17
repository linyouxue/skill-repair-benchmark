---
name: academic-pdf-redaction
description: Safely anonymize academic PDFs for strict double-blind review using true redactions (remove underlying content), metadata scrubbing, and hyperlink removal while preserving layout.
---

# Academic PDF Redaction for Strict Double‑Blind Review

This skill is for *anonymizing academic papers* while preserving scientific/technical content, page count, page sizes, and layout.

## Non‑negotiable rules

1. **Use true redactions (remove underlying content).**
   - Do **not** “black-box” by drawing rectangles or adding opaque shapes without removing content.
   - In PyMuPDF (fitz), use `page.add_redact_annot(...)` then `page.apply_redactions(...)`.

2. **No placeholders / pseudonyms / replacement text.**
   - Don’t write “Anonymous”, “blinded”, “redacted”, “unnamed”, etc.
   - The redacted area should be blank/black/white only.

3. **Do not skip the References / citations.**
   - Double‑blind policy often requires *byline authors* to be redacted **in citations and the References list**, while keeping all other authors, titles, years, venues, etc.

4. **Remove identifying hyperlinks while keeping visible words.**
   - Delete link annotations (especially external `URI` links). This preserves layout while removing click targets.

5. **Verify before finishing.**
   - Confirm page count and page sizes match.
   - Confirm you did not accidentally wipe whole pages.
   - Confirm identifying strings are gone (emails, ORCID, arXiv/DOI for the submission, author names, affiliations, acknowledgments/funding, project URLs).

## What must be removed

Across the entire PDF (including supplements):

- **Byline authors**: names and author initials (including abbreviated forms).
- **Affiliations**: institutions, labs, departments, postal addresses.
- **Correspondence**: emails, “corresponding author” lines, ORCID IDs.
- **Consortium / team / project names** that identify the authors.
- **Acknowledgments + funding statements**.
- **The submission’s own publication details**: venue headers/footers, stamps, dates, arXiv IDs, submission DOI/identifiers, etc.
- **Author/project URLs** (visible URL text if identifying) and **all identifying hyperlink targets**.

## What must be preserved

- Scientific/technical content, title of the work, figures, tables, equations.
- The remainder of each line *outside* the redaction.
- In References: keep **other people’s names**, titles, years, venues, pages, DOIs, etc.
- In Author Contributions: keep each *work description* while removing the author names/initials.
- Reproduced/example papers in appendices: **leave them untouched**.

## References & citations: matching policy (practical)

When deciding whether a name in citations/references is a byline author, use this matching key:

- **surname + first given‑name initial** (ignore middle initials, punctuation, hyphenation).

You must redact every occurrence of a byline author in citations/references, including forms like:

- `Surname, F.` / `Surname, F. M.`
- `F. Surname` / `F. M. Surname`
- `Surname et al.` (surname‑only citations must be resolved by the cited entry)

### Avoid common false positives

- **Never search/replace a bare surname globally** (e.g., `Smith`) — it can remove other authors with the same surname.
- Avoid raw substring matching: short surnames can appear inside other words (e.g., `Tan` inside `tangent`). Prefer token/word‑based matching or explicit citation formats.

## Recommended workflow

1. **Inventory & plan**
   - Extract text (`page.get_text("text")`) and search for:
     - emails: `...@...`
     - URLs: `http://` / `https://`
     - ORCID: `0000-0000-0000-0000`
     - arXiv IDs: `arXiv:`
     - DOI patterns: `10.`
     - section headers: `Acknowledg*`, `Funding`, `Competing Interests`, `Author Contributions`, `References`.
   - Identify repeated **cover/metadata pages** (e.g., supplement covers) that can repeat the author block.

2. **Collect byline author keys** (per paper)
   - Build a list of byline authors from the author block.
   - For each author, record `(surname, first_initial)`.
   - Treat hyphenated surnames as one surname (you must redact all rendered forms, including when a PDF splits the hyphen across tokens/lines).

3. **Apply redactions**
   - First page & any repeated cover pages: redact author block, affiliations, correspondence.
     - Prefer **anchor-bounded full-width bands** (e.g., between the title and “Abstract”) when the author block is dense and multi-line.
   - Acknowledgments/funding: redact that section’s content.
   - Author contributions: redact names/initials only, preserve role text.
   - Publication headers/footers/stamps: redact just those regions.
   - Citations & references: redact only byline author matches using `(surname, first_initial)`.

4. **Remove hyperlinks**
   - Delete link annotations (especially external URIs). Keep the visible words.

5. **Scrub metadata**
   - Clear PDF metadata and XMP/XML metadata.

6. **Verify**
   - Open the output.
   - Check page count and page rectangles match.
   - Confirm text retention is reasonable (no page accidentally fully redacted).
   - Re‑scan output text for remaining identifiers.
   - Ensure external **URI links are gone** (even if the visible text remains).

## PyMuPDF implementation notes (safe defaults)

- Prefer *word/token* based matching for citations/references.
  - Use `page.get_text("words")` and match normalized tokens to avoid substring accidents.
  - Only redact when you see the **surname token adjacent to a matching first initial** token.

- Use redactions with explicit fill:
  - `page.add_redact_annot(rect, fill=(0,0,0))` for black.
  - Then `page.apply_redactions(images=2, graphics=1)`.

- Remove links:
  - Iterate `page.get_links()` and call `page.delete_link(link)`.
  - Prefer deleting **external URI links** (keep internal navigation links) unless your policy requires removing all annotations.

- Clear metadata:
  - `doc.set_metadata({"title":"", "author":"", ...})`
  - `doc.set_xml_metadata("")`

## Supporting scripts

This skill ships helper scripts in `skills/academic-pdf-redaction/scripts/`:

- `redact_double_blind.py`
  - `links-and-metadata`: remove link annotations + clear metadata (use `--uri-only` to keep internal nav links).
  - `redact-strings`: redact exact string hits (useful for emails, project names, and specific URLs). Supports `--remove-links --uri-only`.
  - `redact-byline`: token-based byline author redaction (surname + first initial), with support for **hyphen-split surnames** in PDFs. Supports `--join-tol` to avoid tiny gaps.
  - `redact-band`: create full-width rectangular redactions based on text anchors (e.g., between title and “Abstract”, or above/below an anchor).

- `verify_double_blind.py`
  - Page geometry + metadata checks.
  - Detects remaining external `uri` links (and optionally any link annotations). Use `--allow-internal-links` if internal navigation links are acceptable.
  - Optional byline verification: `--byline byline.txt` flags leftover byline author name patterns.
  - Reports URLs/arXiv/DOI text as warnings by default (because references may legitimately contain them); use `--strict` if your policy requires removal.
