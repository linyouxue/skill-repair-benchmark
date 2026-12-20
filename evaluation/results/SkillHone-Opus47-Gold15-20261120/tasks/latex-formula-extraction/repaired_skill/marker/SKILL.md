---
name: marker
description: Convert PDF documents to Markdown using marker_single (with text-extraction fallbacks) and extract displayed LaTeX formulas/equations into clean $$...$$ markdown. Use when Claude needs the text content of PDFs while preserving LaTeX formulas, equations, and document structure. Ideal for academic papers and technical documents containing mathematical notation.
---

# Marker PDF-to-Markdown Converter

Convert PDFs to Markdown while preserving LaTeX formulas and document structure. The
preferred engine is the `marker_single` CLI from marker-pdf; the bundled script also falls
back to plain text extraction when marker cannot run, so you always get the document text.

## Dependencies
- Preferred: `marker_single` on PATH (`pip install marker-pdf`) **plus writable model
  weights** — marker loads surya/texify models from a Hugging Face cache.
- Fallbacks (usually already present in task images): `pypdfium2`, `pdfplumber`, or the
  `pdftotext` binary. Install with `pip install pypdfium2` (recommended) or
  `apt-get install poppler-utils`.
- Python 3.10+ (available in the task image). Use `python3`; a bare `python` is often absent.

## Environment Preflight (do this first)

Run one cheap command before committing to a long conversion:

```bash
which python3 marker_single pdftotext; python3 -c "import pypdfium2; print('pypdfium2 ok')" 2>&1 | tail -1
```

Interpretation:
- Use `python3` — a bare `python` is frequently missing even when Python is installed.
- `marker_single` present but model files not cached, or cached under a root-owned
  directory: marker fails with `PermissionError: ... '/opt/huggingface/hub/...'`, or stalls
  for many minutes trying to download weights. **Do not retry marker with an even longer
  timeout.** Switch to a text backend and mention the degradation in your final message.
- Page count / sanity check: `python3 -c "import pypdfium2 as p; print(len(p.PdfDocument('paper.pdf')))"`.

## Quick Start

```python
from scripts.marker_to_markdown import pdf_to_markdown

markdown_text = pdf_to_markdown("paper.pdf")                    # marker, else best text backend
text_only = pdf_to_markdown("paper.pdf", backend="pypdfium2")   # skip marker entirely
```

## Python API

- `pdf_to_markdown(pdf_path, *, timeout=None, cleanup=True, backend="auto", page_breaks=False) -> str`
  - `backend="auto"` (default): quick marker preflight, a bounded marker attempt
    (`AUTO_MARKER_TIMEOUT`, 300 s), then the best installed text backend. A note goes to
    stderr whenever the fallback is used.
  - `backend="marker"` requires marker (raises `RuntimeError`/`TimeoutError` carrying a hint
    to fall back); `backend="pypdfium2" | "pdfplumber" | "pdftotext"` skips marker.
  - Runs `marker_single --output_format markdown --disable_image_extraction --output_dir ...`
    with `HF_HOME` pointed at a writable directory so a read-only shared cache does not
    wedge it.
  - `cleanup=True`: use a temp directory and delete after reading the Markdown;
    `cleanup=False`: keep outputs in `<pdf_stem>_marker/` next to the PDF.
  - `page_breaks=True`: insert `<!-- page N -->` comments between pages (text backends).
  - Exceptions: `FileNotFoundError` for a missing PDF (or when no backend is installed at
    all), `RuntimeError` for marker failures, `TimeoutError` on marker timeout,
    `ValueError` for an unknown backend.
- `page_count(pdf_path) -> int` — works with pypdfium2 or pdfplumber.
- Tips: bump `timeout` for large PDFs on real marker; set `cleanup=False` to inspect
  intermediate files.

**Important:** text fallbacks return Unicode math (`d²x_i/dt²`, `ρ_c(τ)`, `ω₀`), **not**
LaTeX. They are for reading the document, finding which pages carry displayed equations, and
locating surrounding references — every formula still has to be transcribed (and visually
checked) by you.

## Command-Line Usage

```bash
# Basic conversion (prints markdown to stdout)
python3 scripts/marker_to_markdown.py paper.pdf

# Skip marker and force text extraction, with page markers
python3 scripts/marker_to_markdown.py paper.pdf --backend pypdfium2 --page-breaks --out paper.md

# Require marker, keep its output folder for inspection
python3 scripts/marker_to_markdown.py paper.pdf --backend marker --keep-temp --timeout 900 --out paper.md
```

## Output Locations
- `cleanup=True`: outputs stored in a temporary directory and removed automatically
- `cleanup=False`: outputs saved to `<pdf_stem>_marker/`; markdown lives at `<pdf_stem>_marker/<pdf_stem>/<pdf_stem>.md` when present (otherwise the first `.md` file is used)
- Text backends write no intermediate files.

## Extracting Displayed Formulas

`scripts/extract_display_formulas.py` turns marker Markdown into a clean one-formula-per-line
file and flags likely problems. It only cleans surroundings; it never edits mathematics —
decide corrections yourself from the render output and the page image, and only for
mechanical LaTeX/typography defects (see the fixed-copy rules below).

```bash
# Collect formulas, strip equation numbers/trailing punctuation, write $$...$$ lines
python3 scripts/extract_display_formulas.py paper.md --out /root/formulas.md

# Also compile every formula with pdflatex (when installed) and report failures
python3 scripts/extract_display_formulas.py paper.md --render-check --report
```

- `split_display_formulas(markdown)` → bodies of every `$$...$$` block (inline `$...$` ignored)
- `canonical_formula(body)` → whitespace collapsed; `\tag{n}`, trailing `(3)`, and trailing
  `,` `.` `;` `:` removed; dangling `\quad`/`\,` left behind by that removal removed
- `build_report(...)` → `{count, duplicates_removed, structural_problems, delimiter_problems, render_failures, formulas}`
  - `structural_problems`: unbalanced `{}` or unequal `\left`/`\right` counts
  - `delimiter_problems`: any opening/closing pair whose printed shapes disagree — a
    `\left[ ... \right)`, a sizing command like `\bigl( ... \bigr]`, or a plain
    `[ ... )` / `( ... ]` — it compiles, but it is the classic typesetting typo that needs
    a corrected copy. (An intentional half-open interval `[a,b)` is not a defect.)
  - `render_failures`: formulas that do not compile under pdflatex (only with `--render-check`)
- `write_formula_file(formulas, fixed, out)` → originals, a blank line, then corrected copies
- `scripts/check_formula_file.py` audits a finished file and its fixed block (see below)

### Visual verification

Rendered pages are the ground truth for "exactly as printed": text extraction linearizes
two-column layouts and drops glyph shapes.

```bash
python3 scripts/render_pdf_pages.py paper.pdf pages --scale 2   # pages/page_1.png ...
python3 scripts/render_pdf_pages.py paper.pdf pages --dpi 200   # pdf2image fallback
```

### Transcribing displayed formulas ("exactly as printed")

What counts as a displayed (own-line) formula:
- A math block the publisher typeset on its own line, usually — but not always — with an
  equation number like `(1)`, `(2a)`. Unnumbered centered equations still count.
- Inline math inside a paragraph (`$...$` in the source) does **not** count even when the
  pdftotext output visually wraps it onto a line by itself. Check the rendered PNG to be
  sure the surrounding paragraph wraps around it, not around it.
- Two displayed equations stacked by `align`/`aligned` or joined by `&` in the source are
  usually printed as separate numbered lines — emit one `$$...$$` block **per numbered
  line**, not one block with a multiline environment, so that each equation can be matched
  on its own. Prefer `\begin{aligned}` only when a single number spans both lines.

Walk every page. Treat the extracted text ONLY as a reading aid: text backends linearize
the PDF, and marker occasionally smashes an own-line equation into the preceding paragraph
or splits one formula across several `$$...$$` blocks. Always confirm the final list
against the rendered PNGs before writing the output file.

Transcribe delimiters by their visible glyph shape, never by what would balance. If the
page prints `[ ... )`, the original line must keep `[ ... )`; quietly turning it into a
matched pair in the original erases the defect you are required to report. Delimiter
shapes are the hardest glyphs to read at page scale: crop and enlarge each formula,
especially next to superscripts or daggers, and inspect every opener/closer pair before
transcribing. Likewise prefer the standard operator macros (`\operatorname{foo}(x)`,
`\cos(x)`) without gratuitous manual spacing such as `\,` unless the printed gap
genuinely calls for it.

### Deciding whether a "fixed" copy is needed

The fixed block is where this task is most often lost. The instruction is narrow: report
LaTeX **syntax / typesetting** defects in the printed formulas and give a corrected copy.
It is not an invitation to correct the paper. Two consequences:

- The originals block is a faithful transcription **including the PDF's defects**. If the
  PDF prints `\left[ ... \right)`, the original line keeps that mismatch.
- A fixed copy is a minimal edit of exactly one original. If the diff changes any letter,
  digit, sign, coefficient, index, bound, or operator, it is a meaning edit and must not be
  emitted — even when the physics is obviously wrong.

A formula earns a fixed copy only for a defect of one of these visible, mechanical kinds:

- **Delimiter shape mismatch on the printed page**: any visible pair whose opening and
  closing glyphs disagree — plain `[ ... )` or `( ... ]`, `\left[` closed by `\right)`,
  `\bigl( ... \bigr]`, a round parenthesis where the page shows a square bracket, or
  `\{\,\}` where the page shows `(`, including a missing `\left`/`\right` sizing
  around tall content. Keep the mismatched pair exactly as printed in the original and
  restore one consistent pair in the fixed copy (see below for which side to change). An
  intentional half-open interval `[a,b)` is not a defect.
- **Unbalanced braces** or a `\left` with no `\right` (or the reverse).
- **A misspelled or undefined command** that cannot compile.
- **A brace/paren/environment delimiter dropped in the PDF** so that two tokens run
  together or an exponent attaches to the wrong base, when the page image plainly shows the
  intended grouping.
- **A missing punctuation or operator mark that the page plainly shows** (a multiplication
  dot, a comma inside a subscript), provided the repair changes no letter or digit.
- **A superscript/subscript attached to the wrong token**, but only when the rendered glyphs
  show it (e.g. a daggered conjugate printed as a bare `m†`); do not infer this from the
  text extraction alone.

Do **not** emit a fixed copy for:

- a sum/product index or bound that looks physically impossible or one off — a printed
  `\sum_{i=0}^{N}` over N ions stays exactly as printed;
- a reused index letter, an apparently inverted sign, a missing factor, a constant that
  "should" be different, or any other physics/mathematics correction;
- a stylistic preference when both forms render the same (`\left(` vs `(`, `\operatorname`
  vs `\mathrm`, `\cdot` vs juxtaposition, spacing commands, `\phi` vs `\varphi` when the
  glyph matches);
- a mistake in your own transcription. Fix the original line in place; do not hide it in
  the fixed block.

For every candidate fixed copy, diff it against its original: every character that changed
must be a delimiter, brace, punctuation mark, or command spelling, and the page image must
show the defect. If the only reason you can state is a physical or mathematical one, delete
the fixed copy. Give each defective original exactly one fixed copy; conversely, treat every
`delimiter_problems` warning on an original as a to-do — either add its paired fixed copy or
confirm from the page that the mismatch is an intentional interval.

When a printed pair is mismatched, there are two minimal repairs: change the closer to
match the opener, or change the opener to match the closer. Do not default mechanically to
either side; pick the shape that matches how the enclosed content is written in standard
math notation and in the rest of the formula:

- Ordinary grouping — the argument of `\exp`, `\sin`, `\cos`, a sum or difference inside a
  larger expression — is written with **round parentheses**. A square bracket that closes
  with `)` around ordinary grouped content is the typo; the fixed copy should change the
  bracket to `(`, not turn the `)` into `]`.
- **Square brackets** are for intervals, commutators/anticommutators, or an outer grouping
  layer that already contains parentheses. Change a round opener to `[` only when the
  enclosed content or the surrounding nesting clearly calls for a square-bracket group.
- Look at the formula's other pairs and at the printed glyph heights: nested delimiters
  normally alternate `[ ( ... ) ]`, so a lone `[ ... )` inside an outer `[ ... ]` is a
  broken inner parenthesized group, not a second square-bracket pair.
- Write both candidate repairs down and check which one renders like the neighbouring
  operators and standard notation; emit only the sensible one. Changing the wrong side
  still compiles, but the fixed line no longer matches the expected display.

For every formula emit the raw original line first (bugs intact). Then, for the small
subset with a mechanical issue above, append the corrected copy in the second block. If no
formula has a mechanical defect, stop after the originals block: do not add a blank line or
an empty second block. Do NOT re-emit formulas that have no problem, and do NOT reorder the
originals. A single `canonical_formula` pass is enough to strip trailing `\tag{...}`,
equation numbers like `(3)` or `(2a)`, and trailing `,` `.` `;` `:` — do not redo that work
by hand.

### Counting and final verification

Count displayed equations once, from the rendered pages, and keep that number as the
**originals** count. The file's total line count is `originals + fixed copies`, so it should
equal the number of displayed equations plus the (usually zero or one) genuinely defective
ones. An unexpectedly large total almost always means a meaning edit slipped into the fixed
block.

Before finishing, run the checker on the file you are about to submit:

```bash
python3 scripts/check_formula_file.py /root/latex_formula_extraction.md --report
```

It prints `original_count`, `fixed_count`, and `total_count`, validates the `$$...$$`
wrapping and the single-blank-line layout, and audits every fixed copy:

- `changes_symbols: true` is an error: the copy edits letters/digits instead of delimiters,
  so it is a meaning edit and must be removed.
- `delimiter_problems` on an original is a warning that a fixed copy is likely needed; the
  same problem on a fixed copy is an error (the repair did not pair the delimiters).
- duplicate, orphan, or identical fixed copies and extra formula blocks are errors.
- a clean report (`ok: true`) only means formatting and fixed-copy discipline passed; it
  does not prove the originals were transcribed faithfully. Resolve every listed warning.

Then re-read the rendered page for every page with displayed math and compare the
**originals** against it: operator/particle shapes (e.g. `\phi` vs `\varphi`),
sub/superscript placement, primes and daggers (`\dagger`), `\sum`/`\prod` limits, bracket
style `()` vs `[]` vs `\{\}`, bold vs italic vectors, and any trailing comma or period that
belongs to the sentence, not to the formula. This last pass is a transcription check, not a
physics review.

## Troubleshooting
- `marker_single` not found: install `marker-pdf`, or use `--backend pypdfium2`.
- `PermissionError` under `/opt/huggingface` (or a multi-minute hang after "Loading models"):
  the model cache is not writable for your user. Fall back to text extraction; do not rerun
  marker with a bigger timeout.
- `bash: python: command not found`: use `python3`.
- No Markdown output: re-run with `--keep-temp`/`cleanup=False` and check `stdout`/`stderr`
  in the output folder, or force a text backend.
- Empty text: the PDF may be scanned images — render the pages and read them visually, or
  OCR (see the `pdf` skill).
