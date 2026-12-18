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
decide corrections yourself from the render output and the page image.

```bash
# Collect formulas, strip equation numbers/trailing punctuation, write $$...$$ lines
python3 scripts/extract_display_formulas.py paper.md --out /root/formulas.md

# Also compile every formula with pdflatex (when installed) and report failures
python3 scripts/extract_display_formulas.py paper.md --render-check --report
```

- `split_display_formulas(markdown)` → bodies of every `$$...$$` block (inline `$...$` ignored)
- `canonical_formula(body)` → whitespace collapsed; `\tag{n}`, trailing `(3)`, and trailing
  `,` `.` `;` `:` removed; dangling `\quad`/`\,` left behind by that removal removed
- `build_report(...)` → `{count, duplicates_removed, structural_problems, render_failures, formulas}`
  - `structural_problems`: unbalanced `{}` or mismatched `\left`/`\right`
  - `render_failures`: formulas that do not compile under pdflatex (only with `--render-check`)
- `write_formula_file(formulas, fixed, out)` → originals, a blank line, then corrected copies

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

### Deciding whether a "fixed" copy is needed

The task's problematic-formula step is the frequent failure point. Read it carefully: you
are asked to **detect syntax / typographical errors**, which includes publisher-level
oversights that a reader would mentally correct, not only malformed LaTeX. In practice a
formula gets a fixed copy when any of the following is true, even if the original compiles:

- A **sum/product bound** or index starts from a value that cannot occur in the formula
  (e.g. an index labelled "from zero" when the summand is only defined for strictly
  positive indices, or a lower bound one off from the quantity it ranges over). Treat this
  as a numerical typo, not as physics meaning.
- An index letter is **reused** in the same formula with two different scopes (e.g. the
  outer summation variable shadows a superscript or constant already in the summand).
  Rename the outer variable when the original intent is unambiguous from context.
- A **bracket/paren style mismatch** compared with the PDF render (for instance round
  parentheses where the typeset formula shows square brackets or `\{\,\}`), including
  missing `\left`/`\right` sizing on tall content.
- A **missing operator or spacing command** the PDF plainly shows (a missing
  multiplication dot, a missing comma inside a subscript, an exponent fused with the base
  because a brace was dropped in OCR).
- A **superscript/subscript that landed on the wrong token** after OCR (e.g. `a_m^†`
  printed as `a m†` in the extraction; the fix restores the daggered conjugate operator).

For every formula emit the raw original line first (bugs intact). Then, for the subset
with any issue above, append the corrected copy in the second block. Do NOT re-emit
formulas that have no problem in the fixed block, do NOT rewrite physics meaning
(coefficients, signs, constants, or whether a term should be there at all), and do NOT
reorder the originals. A single `canonical_formula` pass is enough to strip trailing
`\tag{...}`, equation numbers like `(3)` or `(2a)`, and trailing `,` `.` `;` `:` — do not
re-do that work by hand.

Checklist before writing the final `.md`:
- Each `$$...$$` line has balanced `{}` and matching `\left`/`\right`.
- Trailing punctuation and equation numbers are stripped (the script does this).
- The originals block and the fixed block are separated by exactly one blank line and the
  fixed block only contains formulas that actually needed a correction.
- Open the rendered PNG for each page one last time and confirm every own-line equation
  from the PDF has a corresponding `$$...$$` line.

Open the PNGs for pages that contain displayed math and compare each formula against your
LaTeX: operator/particle shapes (e.g. `\phi` vs `\varphi`), sub/superscript placement, primes
and daggers (`\dagger`), `\sum`/`\prod` limits, bracket style `()` vs `[]` vs `\{\}`, bold
vs italic vectors, and any trailing comma or period that belongs to the sentence, not to the
formula.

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
