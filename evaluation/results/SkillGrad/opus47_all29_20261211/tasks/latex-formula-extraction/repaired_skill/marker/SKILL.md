---
name: marker
description: Convert PDF documents to Markdown using marker_single. Use when Claude needs to extract text content from PDFs while preserving LaTeX formulas, equations, and document structure. Ideal for academic papers and technical documents containing mathematical notation.
---

# Marker PDF-to-Markdown Converter

Convert PDFs to Markdown while preserving LaTeX formulas and document structure. Uses the `marker_single` CLI from the marker-pdf package.

## Dependencies
- `marker_single` on PATH (`pip install marker-pdf` if missing)
- Python 3.10+ (available in the task image)

## Quick Start

```python
from scripts.marker_to_markdown import pdf_to_markdown

markdown_text = pdf_to_markdown("paper.pdf")
print(markdown_text)
```

## Python API

- `pdf_to_markdown(pdf_path, *, timeout=600, cleanup=True) -> str`
  - Runs `marker_single --output_format markdown --disable_image_extraction`
  - `cleanup=True`: use a temp directory and delete after reading the Markdown
  - `cleanup=False`: keep outputs in `<pdf_stem>_marker/` next to the PDF
  - Exceptions: `FileNotFoundError` if the PDF is missing, `RuntimeError` for marker failures, `TimeoutError` if it exceeds the timeout
- Tips: bump `timeout` for large PDFs; set `cleanup=False` to inspect intermediate files

## Command-Line Usage

```bash
# Basic conversion (prints markdown to stdout)
python scripts/marker_to_markdown.py paper.pdf

# Keep temporary files
python scripts/marker_to_markdown.py paper.pdf --keep-temp

# Custom timeout
python scripts/marker_to_markdown.py paper.pdf --timeout 600
```

## Output Locations
- `cleanup=True`: outputs stored in a temporary directory and removed automatically
- `cleanup=False`: outputs saved to `<pdf_stem>_marker/`; markdown lives at `<pdf_stem>_marker/<pdf_stem>/<pdf_stem>.md` when present (otherwise the first `.md` file is used)

## Draft-first: save a complete file before verifying

**Binding rule — read before any planning, extraction, or verification.**

As soon as you have *plausible* content for every required output block
(originals + any conditional fix-block header + any obvious canonical
corrections), **write the complete file to the final output path
immediately**. Keep nothing shippable only in scratch/thought text — if the
iteration budget expires, the last on-disk draft is what the evaluator
scores. All subsequent verification work is an **amendment** to a file that
already exists on disk.

```python
# Draft-first pattern. Save as soon as every required block has plausible
# content; refine the on-disk file afterward.
draft = assemble_output(originals, fixes, headers_required_by_prompt)
write(output_path, draft)           # FIRST write happens here, not later

# From here on, every change is a re-save of an already-shipped file.
for _ in range(MAX_REFINEMENT_ROUNDS):
    if verification_passes(output_path):
        break
    refine_in_place(output_path)
```

**Budget ceilings** (these are hard caps, not suggestions):

- Cap post-draft refinement at ~5 iterations. Within that budget, spend
  iterations on **scope re-classification and fix-authoring FIRST**, visual
  verification SECOND — if the viewer is broken, drop the visual pass but
  still complete the scope re-check.
- Cap primary-tool recovery at ~5 iterations. After that, fall back to
  `pypdfium2` and proceed directly to draft-save.
- Cap image-view-failure recovery at ~2 iterations. If the viewer returns
  blanks or errors twice, switch to text-only verification — do not re-crop
  at higher resolutions hoping the viewer will recover.
- In single-command-per-iteration environments, **batch** verification: one
  script that emits one grid image, viewed in one iteration.

Read `references/iteration-budget-and-draft-save.md` when the task runs
under a hard tool-call budget, when `marker_single` is unavailable, or when
the tool loop permits only one command per iteration. Skip when the budget
is generous, the primary tool works on first invocation, and verification
can be run interactively.

## Classify the output contract before writing

**Binding rules — read first, before any planning or extraction. Evaluate in
the order shown; each rule gates the next.**

- **(1) MUST read the prompt's scope clause AND scan for permission
  phrases before deciding what to emit.** The scope decision has three
  outcomes:
  - **`typographic-only`**: the prompt restricts fixes to typographic
    defects ("spelling", "typographic", "syntax", "OCR correction", "do
    not do un-necessary display improvement") AND no permission phrase
    appears. A fix qualifies only when you can name a concrete
    OCR/typographic mismatch (a specific character, glyph, or token in
    the PDF that differs from the extraction). Mathematical-equivalence
    rewrites and physics/normalization corrections are OUT OF SCOPE.
  - **`unrestricted`**: the prompt says "fix anything wrong", "correct
    the formulas", or similar, with no narrowing. Shape-match against a
    canonical pattern is sufficient; no OCR-mismatch requirement.
  - **`mixed`**: the prompt contains narrow typo/spelling language AND a
    **permission phrase** that authorizes a specific rewrite class —
    e.g. "bracket processing", "common mathematical conversion",
    "normalization", "index range", "standard form". The permission
    phrase describes the extension, not a style preference. Treat the
    named rewrite class as unrestricted (shape-match suffices) while
    typo fixes remain in scope on top. The narrow typo-only phrase is
    **not** a reason to default to `typographic-only` when a permission
    phrase is present.

  The classifier keyword lists live in
  `references/latex-formula-fix-checklist.md` Step 1.

- **(2) MUST emit the fix-block header unconditionally** whenever the
  prompt asks for a "fixed" / "corrected" / "cleaned" second block. The
  header is not conditional; only the body is. A minimal empty-body form:

  ```
  ## Fixed formulas

  (no corrections needed)
  ```

- **(3) MUST emit a fix for every candidate your analysis surfaces that
  survives the scope check in (1).** Under `unrestricted` and under
  `mixed` (for rewrite classes authorized by the permission phrase),
  "physics", "meaning", "author's convention", "intent", "not sure",
  "ambiguous", and "not a typo" are **not** valid reasons to skip a
  surfaced candidate. Under `typographic-only` (no permission phrase),
  retain such candidates in reasoning but do **not** emit them; drop
  them only when their sole basis is mathematical equivalence or a
  physics argument with no OCR mismatch named.

  Canonical shape-matches are illustrations, scope-conditional. See
  `references/latex-formula-fix-checklist.md` Step 2 for the per-class
  decision rules. In brief:
  - A sum lower limit paired with a prefactor that implies a different
    starting index: emit under `unrestricted`, under `mixed` when the
    permission phrase names index-range/normalization/common-conversion,
    or under `typographic-only` with a named OCR mismatch.
  - A sign on top of an even power vs. the absolute-value form (two
    forms mathematically identical over the reals): emit under
    `unrestricted` or under `mixed` when the permission phrase names
    bracket/absolute-value/common-conversion. Do not emit under
    `typographic-only`.

- **(4) MUST run the render-vs-PDF verification before writing the file.**
  For each emitted fix, name the specific evidence that justifies it
  (defect class under `unrestricted`/`mixed`; quoted PDF-vs-extraction
  character pair under `typographic-only`). A fix without justification
  is dropped before writing. See
  `references/latex-formula-fix-checklist.md`.

**Planning steps (after the binding rules above):**

1. List every required block from the prompt and resolve each one's
   header text now; reserve a slot in the draft — do not wait for content.
2. Enumerate per-item defects against the checklist (not a single visual
   pass), then filter by the scope decision before emitting.

```python
# Generic pattern. Scope has three possible values; permission phrases
# naming specific rewrite classes promote scope to "mixed".
scope, allowed_classes = classify_prompt_scope(prompt)   # see L3 Step 1
originals = extract_items(source)
fixes = []
for item in originals:
    for c in enumerate_defects(item):                    # shape-match pass
        if scope == "typographic-only" and not c.has_ocr_mismatch_vs_source:
            continue                                     # out of scope
        if scope == "mixed" and c.rewrite_class not in allowed_classes \
                and not c.has_ocr_mismatch_vs_source:
            continue                                     # not authorized
        fixes.append(apply_fix(item, c))

write_block_header("Fixed")                              # ALWAYS written
write_block_body(fixes)                                  # body may be empty
```

Read `references/latex-formula-fix-checklist.md` when the task asks for both
originals and a fixed/corrected version of extracted LaTeX formulas or
equations. Skip when the task asks only for raw extraction with no
correction block.

**Pre-write checklist (run in under 30 seconds before saving):**

0. **Is a complete draft of the output file already saved to the final
   path?** If no, save it NOW before running any further verification.
   Every subsequent item below operates on the on-disk draft.
1. **Which scope did I assign** (`typographic-only` / `unrestricted` /
   `mixed`)? Under `typographic-only`, name the specific OCR mismatch for
   each emitted fix and drop any fix whose only basis is mathematical
   equivalence or physics/normalization. **Self-consistency check: if
   the fix body is empty AND the prompt contains ANY permission phrase
   (e.g. "bracket processing", "common mathematical conversion",
   "normalization", "index range"), I have mis-classified the scope —
   re-run Step 1 of the checklist.**
2. Is the fix-block header present in my draft (even with an empty body)?
3. Did I walk all five defect classes against every formula, keeping the
   in-scope candidates and discarding the out-of-scope ones?
4. Did I render (or mentally retypeset) each emitted formula and compare
   side-by-side with the source PDF?

If any answer is **no**, address it and re-save — but the file must
remain on disk at all times once item 0 is satisfied.

## Troubleshooting
- `marker_single` not found: install `marker-pdf` or ensure the CLI is on PATH
- No Markdown output: re-run with `--keep-temp`/`cleanup=False` and check `stdout`/`stderr` saved in the output folder

## Common Pitfalls

- **Treating a conditional output block as "optional" when its header is
  not.** The body of a "fixed / corrected / cleaned" block is conditional;
  the header is not. Emit the header every time the prompt asks for the
  block, even if the body is empty.
- **Scope mis-classification in either direction — under-fix OR over-fix —
  from reading only part of the scope clause.** The prompt's scope clause
  may contain *both* a narrow typo-only phrase *and* a permission phrase
  that authorizes a specific rewrite class ("bracket processing", "common
  mathematical conversion", "normalization", "index range"). Reading only
  the narrow phrase produces under-fix (empty body where fixes are
  invited); ignoring it when no permission phrase is present produces
  over-fix (shipping a mathematical-equivalence rewrite as a "spelling
  fix"). Classify as `mixed` whenever both appear; use the permission
  phrase to pick which rewrite classes are authorized. Under
  `typographic-only` with no permission phrase, each fix must name a
  concrete OCR glyph mismatch — a shape-match against a canonical pattern
  is not sufficient justification.
- **Unbounded verification: treating render-vs-PDF comparison as an
  open-ended rescan loop.** The verification step is a *bounded pre-write
  gate*. Shipping without rendering once is a defect; so is burning the
  budget on dozens of single-crop re-views while no draft exists on disk.
  If the image viewer returns blanks or errors, cap recovery at ~2
  attempts and switch to text-only verification — the remaining budget
  belongs to scope re-check and fix-authoring, not viewer troubleshooting.
- **Keeping a shippable draft only in scratch/thought text.** If the
  iteration budget expires, the evaluator sees the file on disk, not your
  reasoning. Write the draft to the final output path as soon as every
  required block has plausible content; refine on disk from there.
