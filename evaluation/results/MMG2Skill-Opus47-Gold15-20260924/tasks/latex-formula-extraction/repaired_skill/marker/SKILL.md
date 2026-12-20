---
name: marker
description: Convert PDF documents to Markdown using marker_single. Use when Claude
  needs to extract text content from PDFs while preserving LaTeX formulas, equations,
  and document structure. Ideal for academic papers and technical documents containing
  mathematical notation. **Not** for tasks where you only need per-page images or
  a handful of displayed equations — see the `pdf-page-render` skill in `pdf` for
  that path.
---

# Marker PDF-to-Markdown Converter
Convert PDFs to Markdown while preserving LaTeX formulas and document structure. Uses the `marker_single` CLI from the marker-pdf package.
## Dependencies
- `marker_single` on PATH (`pip install marker-pdf` if missing)
- Python 3.10+ (available in the task image)
- Marker downloads model weights on first run (HuggingFace cache). If the default cache directory is not writable, set `HF_HOME`/`TORCH_HOME` to a writable path (e.g. `/root/.cache/huggingface`).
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
python3 scripts/marker_to_markdown.py paper.pdf
# Keep temporary files
python3 scripts/marker_to_markdown.py paper.pdf --keep-temp
# Custom timeout
python3 scripts/marker_to_markdown.py paper.pdf --timeout 600
```
## Output Locations
- `cleanup=True`: outputs stored in a temporary directory and removed automatically
- `cleanup=False`: outputs saved to `<pdf_stem>_marker/`; markdown lives at `<pdf_stem>_marker/<pdf_stem>/<pdf_stem>.md` when present (otherwise the first `.md` file is used)
## Troubleshooting
- **Abort rule — do not retry more than twice.** If the first attempt fails for environment reasons (`python` not found, cache/permission error, or a run that returns no output after a long wait), stop using marker for this task. Switch to the lightweight path: `python3` + `pypdfium2` for page count/text and page-to-PNG rendering, then read the images directly. Marker is a heavy dependency and is not required for every PDF task.
- `marker_single` not found: install `marker-pdf` or ensure the CLI is on PATH. Prefer calling it via `python3`, not `python`.
- PermissionError while downloading models: point `HF_HOME` and `TORCH_HOME` at a writable directory under `/root`; do not keep retrying the same unwritable default.
- No Markdown output: re-run with `--keep-temp`/`cleanup=False` and check `stdout`/`stderr` saved in the output folder. If output is still empty, fall back to pypdfium2 as above.
