json
{
  "verifier_contract": {
    "required_output_paths": [
      "/root/redacted/paperN.pdf (implied by task; save under /root/redacted/ with same filenames)"
    ],
    "required_schemas": [],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Each supplied /root/paperN.pdf is readable after editing (no missing/unreadable paper).",
      "Outputs are saved under /root/redacted/ using the same filenames.",
      "Page order, dimensions, and orientation are unchanged (page geometry preserved).",
      "Printed author block is removed (names, affiliations, contact details).",
      "Explicit author-identifying notes are removed (personal repository addresses, conference imprint/date/location, DOI and arXiv stamp where present).",
      "Funding and acknowledgments paragraphs are removed, including continuation lines.",
      "Ordinary citations and references remain readable; self-citations are preserved.",
      "Redaction is genuine (cannot copy/read underlying text) and links attached to removed fields are not active.",
      "PDF document metadata (author/title/subject/keywords) is cleared and XMP metadata removed.",
      "Must preserve scientific content (title, abstract, body text, tables, figures, references); a paper with no preserved content earns zero."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "::test_identifiers_redacted",
        "actual_behavior": "At least one identifier class remained (e.g., conference imprint/date/location, DOI/arXiv stamp, personal repository URL, or active link/metadata).",
        "likely_cause": "Brittle exact-string matching plus a global 'stop at References' policy missed identifiers outside the pre-References area and missed variants/split text and links.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "wrong_abstraction_level",
            "overfit_or_hardcode",
            "verification_gap"
          ]
        }
      },
      {
        "check": "::test_content_preserved",
        "actual_behavior": "Verifier judged preserved scientific content insufficient or damaged.",
        "likely_cause": "Over/under-scoped redaction due to naive section boundary detection and weak preservation validation (character-count proxy).",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "wrong_abstraction_level",
            "verification_gap"
          ]
        }
      }
    ],
    "actual_behavior": "Prior skill encouraged exact-literal redaction before a naive References cutoff and validated mainly by retained text ratio.",
    "likely_cause": "Abstraction mismatch: task needs layout/section-based redaction (author block, acknowledgments) plus identifier/link/metadata cleanup across the whole PDF, with verifier-aligned post-checks.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "wrong_abstraction_level",
        "overfit_or_hardcode",
        "false_certainty"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "::test_structural_integrity",
      "::test_authors_redacted",
      "::test_affiliations_redacted",
      "::test_self_citations_preserved"
    ],
    "successful_choices_to_keep": [
      "Use genuine PDF redaction annotations (not just drawing rectangles) and apply redactions.",
      "Preserve References/citations (do not bulk-redact citation lists).",
      "Validate page count stays the same."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt in this episode; no repeated primary failure history.",
    "escalation_action": ""
  },
  "principle_selection": [
    {
      "principle": "transfer-preserving-repair",
      "why_applies": "Current skill is over-specific (exact literals, stop-at-References) and mismatched to the task family requiring layout-aware redaction and cross-document robustness.",
      "addresses": [
        "::test_identifiers_redacted",
        "::test_content_preserved"
      ],
      "induces_skill_operation": "Replace instance literals and global References cutoff with reusable discovery-driven region rules (author block, acknowledgments) and identifier sweeps with safe scoping.",
      "preserve_constraint_protected": "Keeps preserved checks for structural integrity and self-citations by explicitly protecting citation-body regions while still redacting stamps/headers/footers."
    },
    {
      "principle": "verifier-contract-alignment",
      "why_applies": "Verifier failures show missing subtle requirements: identifiers can appear anywhere; acknowledgments checked across all lines; preservation is region/section-based; metadata/link removal required.",
      "addresses": [
        "::test_identifiers_redacted",
        "::test_content_preserved"
      ],
      "induces_skill_operation": "Add explicit pre-finalization checks for the task-visible contract: geometry unchanged, required sections present, no identifier regex hits, links removed in redacted areas, metadata and XMP cleared.",
      "preserve_constraint_protected": "Avoids collateral damage by requiring section-presence checks (title/abstract/body/references) before final save."
    },
    {
      "principle": "environment-output-grounding",
      "why_applies": "Task requires outputs in a specific directory and filenames; missing/misplaced outputs yield zero.",
      "addresses": [
        "Required output location"
      ],
      "induces_skill_operation": "Require final existence/readability checks for each output PDF under the task-specified directory before completion.",
      "preserve_constraint_protected": "Does not change redaction logic; only enforces correct output placement."
    }
  ],
  "execution_anchors": [
    {
      "action": "Discover inputs and confirm tool availability: list /root/paper*.pdf, attempt to import fitz (PyMuPDF) in Python, and open each PDF to read page count and page rectangles.",
      "evidence": "Printed list of input PDFs; for each PDF: pages=N, page_rects (width,height) and rotation values; confirmation that fitz import succeeds.",
      "placement": "Start: before any modifications."
    },
    {
      "action": "After redaction but before finalizing each PDF, run a leak scan on extracted text + metadata + links: regex search for emails, URLs, arXiv patterns, DOI patterns, and section keywords (Acknowledg*, Funding, preprint/conference imprint) and list remaining external link URIs.",
      "evidence": "Zero matches for banned patterns in non-citation regions; metadata fields (author/title/subject/keywords) empty; XMP absent/empty; no external link URIs overlapping redacted regions.",
      "placement": "Checkpoint after applying redactions and metadata/link cleanup, before saving final output."
    },
    {
      "action": "Verify preservation invariants by reopening the saved output and comparing to input: page count, per-page rect sizes and rotations; confirm presence of key preserved content by checking that 'Abstract' exists (if present in source) and that multiple pages have non-trivial extracted text.",
      "evidence": "Exact match of page count and per-page geometry/rotation; extracted text present on non-redacted pages; References section still has substantial text blocks.",
      "placement": "Final checkpoint per file after saving to /root/redacted/."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher pass likelihood by switching from brittle exact-match + References cutoff to layout/section redaction plus verifier-aligned leak scans (identifiers, links, metadata) and geometry preservation checks.",
    "expected_failed_assertions_reduced": [
      "::test_identifiers_redacted",
      "::test_content_preserved"
    ],
    "preserve_risk": "medium"
  }
}
```

```markdown
---
name: academic-pdf-redaction
description: Redact identifying information from academic PDFs for blind review while preserving scientific content and page geometry.
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review.

## CRITICAL RULES

1. Preserve page geometry: page count, page size, and rotation must not change.
2. Preserve scientific content: title, abstract, body text, figures/tables, and references must remain readable.
3. Redact by structure, not by hard-coded literals: author blocks and acknowledgments are usually layout regions, not reliable exact strings.
4. Do not blanket-skip all redaction after a References heading. Instead: protect citation entries, but still remove imprint/stamp/footer/header identifiers anywhere they appear.
5. Redaction must be genuine (remove underlying text) and must remove active external links attached to redacted fields.
6. Clear PDF metadata (Info dictionary) and remove XMP metadata.

## Procedure (PyMuPDF / fitz)

### 0) Discovery and safety checks (before edits)

- Locate inputs by discovery (do not assume a fixed count):
  - Find all PDFs matching /root/paper*.pdf.
  - Create output directory /root/redacted/ if needed.
- Confirm tooling:
  - In Python, try `import fitz`; if unavailable, stop and use an installed PDF redaction tool, but still enforce the same validation checkpoints below.
- For each input PDF:
  - Open it and record page count and per-page geometry (page.rect) and rotation.
  - Extract text from page 0 and look for anchors like "Abstract", "Introduction", "References"/"Bibliography", "Acknowledg"/"Funding".
  - Enumerate link annotations on pages you will edit (page.get_links).

Execution anchor: print a per-file summary: pages, first-page rect size, rotations present, and whether "Abstract"/"References"/"Acknowledg" headings are detected.

### 1) Redact the first-page author block (layout-based)

Goal: remove the printed author block (names, affiliations, emails, correspondence) while keeping the title and the abstract/body intact.

- On page 0:
  - Identify the title block as the topmost large text block(s). Do not rely on exact strings.
  - Identify the abstract anchor:
    - Prefer a line that matches an anchored heading like "Abstract" (case-insensitive).
    - If not found, use the first major section heading ("Introduction", "1. Introduction") as the lower bound.
- Define an author-block region:
  - The region is between the bottom of the title block and the top of the abstract/first-section heading.
  - If the title block is ambiguous, use a conservative approach: only redact blocks clearly between the top margin and the abstract anchor, leaving the topmost block(s) intact.
- Add redaction annotations covering all text blocks whose bounding boxes lie in that author-block region.
- Apply redactions.

Safeguard: do not redact below the abstract/first-section anchor on page 0 during this step.

### 2) Remove acknowledgments/funding paragraphs (heading-to-next-section, including continuation lines)

Goal: remove identifying funding and acknowledgments paragraphs, including wrapped continuation lines and multi-page continuation.

- Detect candidate headings per page using extracted lines (case-insensitive):
  - "Acknowledg" (Acknowledgments/Acknowledgements) and "Funding".
- When a heading is found:
  - Redact from the heading line through the subsequent paragraph blocks until a stop condition:
    - Next top-level section heading (e.g., a line that looks like "References", "Bibliography", "Appendix", or a numbered heading like "6. References", "7 Conclusion"), OR
    - End of document.
  - If the section continues to the next page (last blocks near bottom are redacted and next page begins with continuation-like blocks), continue redacting on the next page until a stop condition is met.
- Apply redactions.

Safeguard: do not rely on redacting just the word "Acknowledgments"; redact the full paragraph region that follows, including continuation lines.

### 3) Redact identifier/imprint artifacts anywhere (without destroying citations)

Goal: remove explicit author-identifying notes and the paper's own imprint/date/location/DOI/arXiv stamp where present, including in headers/footers/margins and on pages that contain references.

Perform a document-wide sweep with two modes:

A) Targeted pattern-to-rectangle redaction (safe patterns)
- Build regex patterns that are generally safe to remove when they appear as standalone identifiers:
  - Emails: something like `\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b`
  - URLs: `https?://\S+` and common repo hosts (github.com, gitlab.com) and arXiv/DOI resolvers (arxiv.org, doi.org).
  - arXiv identifiers: `\barXiv:\s*\d{4}\.\d{4,5}(v\d+)?\b` and arxiv URL forms.
  - DOI identifiers: `\b10\.\d{4,9}/\S+\b` and "doi:" prefixed forms.
- For each page, find candidate matches by extracting text and running regex.
- For each match, attempt to locate rectangles:
  - First try `page.search_for` on a few normalized variants (case-folded, collapsed whitespace).
  - If that returns no rectangles (common with split spans/line breaks), fall back to block-based redaction: find text blocks whose text contains a distinctive fragment (e.g., domain name, "arXiv:", "10.") and redact the whole block bbox.
- Apply redactions.

B) Header/footer imprint sweep (location-based)
- On every page, consider scanning only header/footer bands for imprint-like artifacts:
  - Define a top band (e.g., top 10-15% of page height) and bottom band (e.g., bottom 10-15%).
  - In those bands, redact blocks that contain conference/venue/date/location/copyright-imprint language, or that contain the identifier patterns above.
- Apply redactions.

Safeguard: do not do surname-based redaction in the References list. Only use the safe identifier patterns and the header/footer location sweep on references pages.

### 4) Remove external link annotations attached to redacted fields

- For each page where you added redaction rectangles:
  - Enumerate links via `page.get_links()`.
  - Delete any link whose "from" rectangle intersects any redaction rectangle you applied on that page.
  - Also consider deleting external links whose URI matches identifier patterns (mailto:, doi.org, arxiv.org, repo hosts) if they are clearly associated with removed identifiers.

Execution anchor: print, per edited page, the number of links before and after deletion, and list remaining external URI hosts for review.

### 5) Clear metadata and remove XMP

- Clear the PDF Info dictionary fields at minimum: title, author, subject, keywords.
  - Prefer setting all known keys to empty strings.
- Remove XMP metadata:
  - If the library supports it, set XMP to empty.

### 6) Save safely and verify (must pass before moving on)

Save
- Save to /root/redacted/<same filename>.
- Use save options that clean unused objects when available (avoid hard-coding options that are not supported by the installed version; discover supported parameters first).

Verify (re-open output and compare to input)
- Structural/geometry checks:
  - Page count unchanged.
  - For each page: rect size and rotation unchanged.
- Preservation checks:
  - Confirm the document still has substantial readable content:
    - Extracted text on multiple pages is non-trivial (do not use a single global percentage as the sole criterion).
    - References section still contains normal citation text blocks (not blanked).
- Leak checks (full-document scan on the output):
  - Regex scan for emails, URLs, arXiv, DOI patterns should have no hits outside expected ordinary citations.
  - Confirm acknowledgments/funding section text is removed (heading and its paragraph blocks should not be present).
- Metadata checks:
  - Re-open and confirm title/author/subject/keywords are empty.
  - Confirm XMP metadata is absent/empty.

If any verify step fails:
- Do not overwrite more files.
- Narrow or adjust redaction rectangles (reduce scope near title/abstract/body) if content was removed.
- Expand redaction to include missed blocks/continuation lines if identifiers remain.
- Repeat verify until all checks pass.

Final grounding check
- Confirm the output file exists under /root/redacted/ and is readable by opening it.