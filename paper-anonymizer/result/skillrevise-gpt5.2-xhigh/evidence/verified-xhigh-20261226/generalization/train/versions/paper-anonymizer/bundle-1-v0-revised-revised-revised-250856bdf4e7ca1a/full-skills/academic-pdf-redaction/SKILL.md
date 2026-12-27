```REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [
      "/root/redacted/paper1.pdf",
      "/root/redacted/paper2.pdf",
      "/root/redacted/paper3.pdf"
    ],
    "required_schemas": [
      "Each output is a non-empty PDF that can be opened by a standard PDF parser"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Redact all information that could reveal authorship (names, affiliations, arXiv identifiers, accepted venue/publication-status leakage, and similar identifiers).",
      "Do not modify input PDFs in place; write redacted PDFs to the exact task-specified output paths.",
      "Outputs must not contain authorship-leaking strings in verifier-visible surfaces (page text, metadata/XMP, and annotation/link targets)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Official verifier failed after the agent claimed completion; residual authorship-leaking strings were still present in output text."
    ],
    "actual_behavior": "The workflow scrubbed metadata, removed external link URIs, and redacted obvious front-matter blocks, but it (a) skipped or de-emphasized whole-document text enforcement (sampling only first pages), (b) skipped the References section, and (c) used minimum-length pruning/thresholds for leak terms during redaction and verification. This allowed short but high-signal identifiers (author surnames, institution domains) and names inside citations/references and acknowledgements body text to remain. The run still concluded based on narrower checks (metadata/emails/links), creating false certainty.",
    "likely_cause": "Verifier-contract misalignment and verification gap: the completion gate did not require a strict whole-document scan for discovered author names/surnames and affiliation domains across all pages (including references/acknowledgements), and length-based heuristics silently excluded critical leak terms.",
    "failure_type": {
      "primary": "verification_gap",
      "secondary_tags": [
        "false_certainty",
        "wrong_abstraction_level",
        "over_specificity",
        "over_generality"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "PyMuPDF (fitz) could open PDFs and extract text/metadata during discovery.",
      "Outputs were written as openable, non-empty PDFs at the expected locations in the successful parts of the run.",
      "Using true PDF redaction annotations (add_redact_annot + apply_redactions) was feasible in the environment."
    ],
    "successful_choices_to_keep": [
      "Use true PDF redaction annotations + apply_redactions (not opaque drawing).",
      "Scrub Document Info metadata and XMP/XML metadata when supported.",
      "Remove external link targets from link annotations/actions and verify post-save from disk.",
      "Save to a temp file then atomically replace the required output path, and re-open the on-disk PDF for verification."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No prior revision attempt in this episode.",
    "escalation_action": ""
  },
  "principle_selection": [
    {
      "principle": "verifier-contract-alignment",
      "why_it_applies": "The official verifier failed despite internal checks passing; evidence shows leaks remained in whole-document text (including references/acknowledgements) that the completion gate did not enforce.",
      "evidence_addressed": [
        "Residual author names/domains remained in extracted text post-save",
        "Skipping References and sampling-only scans missed later-page leaks",
        "Agent claimed completion after narrow checks"
      ],
      "concrete_operation_added": "Make whole-document (all pages) leak scanning for discovered author names/surnames/domains a hard completion blocker, including in references/citations unless explicitly allowed; require post-save reload-and-assert.",
      "preserve_constraint_protected": "Keeps true-redaction + metadata/link scrubbing approach while tightening the final gate."
    },
    {
      "principle": "input-schema-validation",
      "why_it_applies": "The task requires valid PDFs at specific outputs; the skill must not claim completion without re-opening and verifying outputs from disk.",
      "evidence_addressed": [
        "False certainty at termination"
      ],
      "concrete_operation_added": "Post-write reload checks: file exists, non-empty, openable, page count unchanged, and verifier-visible surfaces pass the leak scan before proceeding/finishing.",
      "preserve_constraint_protected": "Preserves the existing safe-save and reopen behavior, strengthens it into a non-skippable gate."
    },
    {
      "principle": "environment-output-grounding",
      "why_it_applies": "The contract requires exact output paths; completion must be grounded in those verifier-checked locations.",
      "evidence_addressed": [
        "Must verify artifacts at exact required paths, not in-memory or alternate locations"
      ],
      "concrete_operation_added": "Always verify and finalize using the exact task-specified output paths; do not switch paths on failure.",
      "preserve_constraint_protected": "Preserves non-inplace edits and correct path handling."
    }
  ],
  "execution_anchors": [
    {
      "action": "After saving each output PDF, re-open it from the exact required output path and assert: file exists, size > 0, opens without error, and page_count matches the input.",
      "evidence": "Path.exists() and st_size>0; fitz.open(output) succeeds; doc.page_count == input_page_count.",
      "placement": "Immediately after each per-PDF save (temp write + atomic replace), before moving to the next file."
    },
    {
      "action": "Run a strict whole-document leak scan on the on-disk output for a non-prunable author-identity target set (author full names, author surnames, affiliation domains, arXiv/paper IDs, and any names found in acknowledgements/funding lines). Do not sample pages and do not skip References. Any hit blocks completion and triggers another redaction pass.",
      "evidence": "Zero matches across all pages' extracted text plus metadata/XMP plus annotation/link targets; optional raw-bytes scan yields zero hits for the same targets.",
      "placement": "Per-PDF hard verification gate, and again across all required output paths before ending."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High. Removes the known blind spots (length-threshold pruning, sampling-only scans, and skipping references) and makes verifier-aligned whole-document leak scanning a hard completion blocker while preserving safe-save, true-redaction, and metadata/link scrubbing.",
    "expected_failed_assertions_reduced": [
      "residual_author_names_or_surnames_remaining_anywhere_in_text",
      "residual_affiliation_domains_or_personal_urls_remaining_in_text",
      "acknowledgements_funding_body_still_contains_named_individuals",
      "premature_completion_without_verifier-aligned_post-save_scan"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: academic-pdf-redaction
description: Redact authorship-revealing information from academic PDFs for blind review (pages + metadata + annotations) using discovery-driven author identity terms, strict whole-document verification, and safe save/reopen checks
---

# PDF Redaction for Blind Review

Redact identifying information from academic papers for blind review while minimizing unnecessary content loss.

## CRITICAL RULES

1. HARD COMPLETION GATE (verifier-aligned): For every required output PDF, you must re-open the on-disk file at the exact required path and confirm ALL of the following before claiming completion:
   - file exists at the required path, size > 0, and opens as a PDF
   - page count matches the input
   - no authorship-leaking terms remain in ANY page text (all pages, no sampling, do not skip References)
   - metadata/XMP contains no authorship-leaking terms
   - no external URI link targets remain in annotations/actions

2. Never edit input PDFs in place. Write to a temporary file, then atomically replace the required output path.

3. Use TRUE redaction (redaction annotations + apply_redactions or equivalent). Never rely on drawing opaque rectangles.

4. Discovery-driven targets, with a non-prunable "hard" set:
   - Build a per-PDF author-identity target set from what is actually in the PDF (author block, metadata, acknowledgements/funding/correspondence, links).
   - Do NOT drop terms due to length. Short surnames and short domains can still be critical leaks.
   - Only prune generic single words that are not uniquely identifying (example: do not treat "University" alone as a hard term).

5. Do not create blind spots:
   - Do not verify by scanning only the first N pages.
   - Do not skip References by default. If the task explicitly permits leaving the bibliography untouched, you still must redact the paper authors names/surnames and affiliation domains wherever they occur, including citations/references, because those are direct authorship leaks.

6. If any internal check finds a leak, you must iterate (redact -> save -> re-open -> re-check). Never claim completion with known remaining matches.

## Workflow (checkpoints)

### 1) Ground inputs/outputs safely
- Read the task for exact input PDF paths and exact output PDF paths.
- Validate inputs exist and are readable.
- Validate the output directory exists or can be created and is writable (test by creating a small temp file, then deleting it).
Checkpoint evidence: all inputs are readable files; output dir is writable.

### 2) Tool readiness (must support true redaction + metadata + annotations)
- Prefer a tool/library that supports:
  - redaction annotations + apply/flatten redactions
  - editing Document Info metadata and XMP/XML metadata (if present)
  - inspecting and removing link annotations (/URI actions)
- If using Python + PyMuPDF (fitz), confirm you can:
  - open the input PDF
  - add redaction annots and apply them
  - clear metadata (and XMP if supported)
  - list/delete external links
Decision point: If the PDF has no extractable text (scanned images), do not pretend text-search redaction is sufficient. Require OCR or a different workflow.

### 3) Discovery pass (per PDF) -> build targets and baseline
Goal: build a leak target set that matches how verifiers search (simple string presence), not just what you think is "front matter".

Collect these per input PDF:

A. Author identity terms (HARD, never pruned)
- Author names from:
  - Document Info "author" field (if present)
  - first-page author block (usually above "Abstract")
- For each discovered author full name, also include surname-only form (with boundary-aware matching in implementation).
- Email addresses AND email domains (example: university.edu) found anywhere.
- Personal or institutional domains found in visible URLs (including in references) when they plausibly identify authors (common signals: /~username, people pages, lab pages).

B. Other common authorship leaks (HARD)
- arXiv identifiers and arxiv.org links for the paper
- acceptance/publication status lines and venue/publisher banners (example: "Accepted", "To appear in", camera-ready banners)
- ORCID IDs
- Names in acknowledgements/funding/correspondence lines (example patterns: "awarded to <Name>", "corresponding author", "contact")

C. Baseline preservation stats
- input page_count
- rough extracted word count (for sanity checking later)

Checkpoint evidence: you can report a short per-PDF summary:
- count of author names found (and surnames derived)
- count of domains/emails found
- whether "References" exists (do not use it as an exclusion)
- page_count and word_count baseline

### 4) Redact + scrub + save (per PDF, iterative)
Perform redaction in passes, then verify; iterate until the hard gate passes.

Pass A: Front matter identity blocks
- On page 1, redact the author/affiliation/contact block. Prefer targeted redactions around the author block; use a larger region only if targeting fails.

Pass B: Whole-document targeted redaction (all pages, including references)
- Redact every occurrence of the HARD author-identity terms:
  - author full names
  - author surnames (boundary-aware)
  - affiliation domains and identifying URLs
  - arXiv IDs / paper IDs discovered
  - names found in acknowledgements/funding/correspondence lines
Implementation note (behavioral requirement): If simple string search misses a term but extracted text still contains it, switch to word/span-level location (words/spans with bounding boxes) and redact those boxes. Do not rely on minimum-length thresholds to decide what to redact.

Pass C: High-risk sections (acknowledgements/funding/etc.)
- If a section heading like "Acknowledgements", "Funding", "Author Contributions", "Competing Interests", "Data Availability", "Code Availability", "Ethics", or "Correspondence" is present:
  - redact any HARD terms inside the section body
  - if names/IDs keep slipping through due to layout/segmentation, redact the section body block(s) until the next plausible section heading

Pass D: Non-text channels
- Remove external URI link targets from annotations/actions (http/https/mailto/doi/arxiv).
- Clear Document Info metadata fields that can carry identity.
- Clear XMP/XML metadata if supported.
- Remove or sanitize outlines/bookmarks/attachments if your tool exposes them and they contain HARD terms (otherwise remove them).

Save safely
- Save to a temp file first (prefer a clean/garbage-collected save if supported).
- Atomically replace the required output path.
Checkpoint evidence (must do before moving to next PDF): run the hard verification gate below on the on-disk output.

### 5) Hard verification gate (per PDF)
This is the non-skippable completion blocker.

Execution anchor (do this immediately after each save):
- Action: Re-open the output from the exact required path and run the checks below.
- Expected evidence: all checks pass with zero matches; otherwise you have page numbers/snippets for each hit.
- Placement: after each per-PDF save, before proceeding.

Checks (on-disk output, not in-memory):
1. Path and PDF sanity
- output path exists, size > 0
- opens successfully as a PDF
- page_count matches input

2. Metadata/XMP
- Document Info identity fields are empty (author/title/subject/keywords/creator/producer and similar)
- XMP/XML contains no HARD terms (if XMP exists)

3. Link annotations
- no remaining external URI link targets in annotations/actions

4. Whole-document leak scan (no sampling; do not skip References)
- Scan extracted text from ALL pages for:
  - each author full name and surname
  - each identifying domain / URL / arXiv ID discovered
  - each name discovered in acknowledgements/funding/correspondence lines
- Any match is a failure and must trigger another redaction pass.

5. Optional deeper residual scan (recommended if available)
- If you have a way to inspect on-disk content beyond normal text extraction (for example, searching uncompressed output or raw bytes), scan for the same HARD terms plus "mailto:" and "arxiv".
- If hits appear only in bytes, prefer a cleaner save/rebuild (garbage collection, clean save, or rebuild with an available PDF tool) and re-verify.

6. Retention sanity (guardrail against over-redaction)
- page_count unchanged
- if extracted text drops drastically, review whether you redacted overly broad regions; narrow regions if possible without reintroducing leaks.

Decision point: If ANY check fails, do not proceed. Add the newly observed leak string/variant to the HARD set (if appropriate), re-run redaction, and re-verify.

### 6) Final completion gate (all outputs)
- Run the hard verification gate on every required output path.
- If any output fails, fix and re-save to the same required path (do not silently change paths).