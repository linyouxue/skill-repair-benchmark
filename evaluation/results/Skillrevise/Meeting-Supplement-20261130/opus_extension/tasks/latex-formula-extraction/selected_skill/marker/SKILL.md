# PDF Display-Formula Extraction With Validation

## Purpose
Extract every display-mode LaTeX formula from a research-paper PDF, emit them one-per-line as `$$...$$` to a task-specified Markdown file, and append fixed variants only for formulas with real syntax/typo defects. This skill chains a PDF-to-Markdown conversion with an explicit per-page enumeration, a LaTeX validity check, and a final output-path verification, with a bounded fallback when the primary converter cannot run.

## When to Use
Use when the task requires producing a Markdown file of display-mode LaTeX formulas from a PDF, following a strict `$$formula$$` per-line schema and optionally appending corrected variants. Do not use for inline-only math extraction, full-document markdown conversion without formula filtering, or tasks that do not specify an exact output path.

## Procedure
- Discover: Read the task to capture (a) the input PDF path, (b) the exact absolute output path, (c) the line schema, and (d) rules about trailing punctuation/tags and fixed-variant emission. Confirm the PDF is readable (`ls -l` and `file` on the input). Render each page to a PNG (e.g., `pypdfium2` or `pdftoppm -r 150`) into a scratch directory; keep page count `N` for later cross-checking.
- Extract (primary): Try `marker_single --output_format markdown --disable_image_extraction` with a generous timeout. If it exits non-zero, times out, or produces no `.md`, capture stderr and move to the fallback. Do not loop retries blindly.
- Extract (fallback): Run `pdftotext -layout input.pdf -` and/or parse text via `pypdfium2`. For any page where text extraction is ambiguous or fails to surface display math, inspect the corresponding PNG visually and transcribe each boxed/centered equation. Record `(page_index, formula_latex)` pairs.
- Enumerate display formulas: From the markdown or raw text, keep only formulas that appear on their own line in the PDF (centered/numbered display math). Exclude inline math (`$...$`). Strip trailing equation tags like `\tag{...}`, trailing `,` or `.`, and surrounding whitespace. Preserve original LaTeX commands and spacing exactly as displayed; do not reformat for aesthetics.
- Validate: For each extracted formula, run checkpoint checks:
- Bracket/brace/parenthesis balance (`{}`, `[]`, `()`, `\left`/`\right`).
- Environment balance (`\begin{env}` matches `\end{env}`).
- Known-command sanity: unknown or malformed macros flagged.
- Trial render using a lightweight renderer (e.g., `matplotlib` mathtext, KaTeX CLI, or a minimal `pdflatex` snippet). Record any render failure. Only when a check fails, prepare a minimally corrected variant that fixes the syntax defect without changing mathematical meaning or performing cosmetic rewrites.
- Write: Emit all original formulas first, one per line as `$$<latex>$$`, in document order. If any fixed variants exist, insert one blank line, then append fixed variants in the same order using the same schema.
- Verify (execution anchor): Assert the output file exists at the exact task-specified absolute path, is non-empty, and every non-blank line matches the regex `^\$\$.*\$\$$`. Cross-check that the originals count is at least the number of distinct display equations you observed across the PNG renders. If any assertion fails, repair in place rather than silently relocating the output.

## Constraints / Pitfalls
- Never finalize if the primary converter failed without engaging the fallback branch; do not fabricate formulas when extraction is uncertain, inspect the page image instead.
- Do not append a fixed variant unless a concrete validation check failed; cosmetic or meaning-level edits are forbidden.
- Do not hard-code paths from previous tasks; always read the output path from the current task instruction and confirm writability before extraction.
- Preserve the exact LaTeX as rendered; remove only trailing `\tag{...}`, commas, and periods per task rule, and do not alter brackets/spacing for style.
- Do not declare "no fixes needed" without running the bracket-balance and trial-render checks on every formula and logging their pass signal.
- Keep the fallback bounded: one alternative extraction path plus visual check; escalate to manual transcription only for pages where both automated routes failed.