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

## Troubleshooting
- `marker_single` not found: install `marker-pdf` or ensure the CLI is on PATH
- No Markdown output: re-run with `--keep-temp`/`cleanup=False` and check `stdout`/`stderr` saved in the output folder


## Displayed-Formula Extraction Workflow

Use this workflow when a task asks you to extract every display-mode LaTeX formula from a PDF (one `$$...$$` per line), optionally emitting a corrected version.

### 1. Enumerate every display-math block

After `pdf_to_markdown(...)`, scan the Markdown for ALL of these display forms:

- `$$ ... $$` blocks
- `\[ ... \]` blocks
- `\begin{equation}...\end{equation}`, plus `equation*`, `align`, `align*`, `gather`, `gather*`, `multline`, `multline*`, `eqnarray`

**Critical:** marker frequently *merges, splits, or silently drops* display equations — especially when two equations sit close together on the page, when an equation spans a column break, or when it is embedded inside a figure/caption. ALWAYS cross-check the recovered count against the PDF itself before writing output:

```bash
# Render pages to images and visually/programmatically count numbered eqs
pdftoppm -r 150 paper.pdf page -png
# Or grep for equation numbers in a text dump
pdftotext paper.pdf - | grep -E '^\s*\(\d+\)\s*$'
```

If the numbered-equation count in the PDF exceeds the display blocks you extracted from the Markdown, re-inspect the page images directly (the equation is probably missing from marker's output) and transcribe the missing formula by hand from the PDF.

### 2. Preserve LaTeX verbatim

Do NOT "clean up" tokens. Specifically, do not:

- swap `\text{sgn}` ↔ `\mathrm{sgn}` (or `\operatorname{sgn}`)
- add or remove whitespace inside sub/superscripts (`j\neq i` must stay `j\neq i`, not `j \neq i`)
- rewrite `^N` as `^{N}` or vice versa
- collapse `\left(...\right)` to bare `(...)`, or expand bare parens to `\left...\right`
- reorder factors or insert spaces between adjacent macros (`\rho_1(\tau)\rho_2` must not become `\rho_1(\tau) \rho_2`)

When in doubt, copy the token stream exactly as it appears in the PDF.

### 3. Normalize each block to a single `$$...$$` line

For each extracted block, strip:

- trailing `\tag{...}` or `\tag*{...}`
- trailing parenthesized equation numbers like `(1)`, `(2a)`, `(III.4)`
- trailing `,` `.` `;` immediately before the closing delimiter
- outer whitespace and newlines (collapse internal newlines to single spaces only when the source used a line-continuation like `&` in `align`)

Example regex-based normalizer:

```python
import re

DISPLAY_RE = re.compile(
    r"\$\$(.+?)\$\$"
    r"|\\\[(.+?)\\\]"
    r"|\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|eqnarray\*?)\}(.+?)\\end\{\3\}",
    re.DOTALL,
)

TAG_RE = re.compile(r"\\tag\*?\{[^}]*\}\s*$")
EQNUM_RE = re.compile(r"\(\s*[\w\.]+\s*\)\s*$")
TRAIL_PUNCT_RE = re.compile(r"[,.;]\s*$")

def normalize(body: str) -> str:
    s = body.strip()
    for _ in range(3):
        new = TAG_RE.sub("", s).strip()
        new = EQNUM_RE.sub("", new).strip()
        new = TRAIL_PUNCT_RE.sub("", new).strip()
        if new == s:
            break
        s = new
    return f"$$ {s} $$".replace("\n", " ")
```

### 4. LaTeX syntax audit

After normalization, audit each formula. The most common marker-induced bug is a mismatched `\left`/`\right` *shape* — e.g. `\left[ ... \right)` or `\left[ a_m + a_m^\dagger \right)`. Check:

- `\left(` pairs only with `\right)`; `\left[` with `\right]`; `\left\{` with `\right\}`; `\left.` / `\right.` are wildcards
- balanced `{` / `}` count
- known macro names (flag unknown `\foo` tokens for human review)
- no stray ASCII like `?`, non-ASCII minus, or smart quotes

```python
def audit(formula: str) -> list[str]:
    issues = []
    opens = re.findall(r"\\left(.)", formula)
    closes = re.findall(r"\\right(.)", formula)
    pairs = {"(":")", "[":"]", "\\":"\\", ".":"."}  # \{ handled separately
    if len(opens) != len(closes):
        issues.append(f"\\left/\\right count mismatch: {len(opens)} vs {len(closes)}")
    for o, c in zip(opens, closes):
        if pairs.get(o, o) != c and not (o == "." or c == "."):
            issues.append(f"shape mismatch: \\left{o} ... \\right{c}")
    if formula.count("{") != formula.count("}"):
        issues.append("unbalanced braces")
    return issues
```

### 5. Fix convention: original first, then corrected copy

When the task asks for a "fixed version," emit the ORIGINAL line unchanged, then — after all originals — append a corrected copy of any formula that has a true syntax/typo bug (bracket-shape mismatch, misspelled macro). Do NOT change physics meaning, variable names, index ranges, or cosmetic spacing. If a formula has no syntax error, do NOT emit a fixed copy of it.

Final file layout:

```md
$$original_1$$
$$original_2$$
$$original_3$$
...
$$fixed_version_of_original_k$$
```

### 6. End-to-end example

```python
from scripts.marker_to_markdown import pdf_to_markdown

md = pdf_to_markdown("latex_paper.pdf")
blocks = []
for m in DISPLAY_RE.finditer(md):
    body = m.group(1) or m.group(2) or m.group(4)
    blocks.append(normalize(body))

# Cross-check count against PDF numbered equations before writing!
fixes = []
for line in blocks:
    inner = line.strip().removeprefix("$$").removesuffix("$$").strip()
    if audit(inner):
        # Hand-correct only the syntax error, leave physics alone.
        fixes.append(line)  # replace with corrected version

with open("/root/latex_formula_extraction.md", "w") as f:
    f.write("\n".join(blocks) + "\n")
    if fixes:
        f.write("\n" + "\n".join(fixes) + "\n")
```
