# Iteration budget and draft-save

Use this chapter when the task runs under a hard tool-call budget (e.g. 60
iterations), when `marker_single` is unavailable (blocked network, missing
dependency, no `sudo`), or when the tool loop permits only one command per
iteration. The failure mode this chapter prevents: the executor spends the
entire budget on exploratory tool calls and visual verification, drafts a
correct answer in scratch/thought text, and never writes the output file —
so the evaluator sees an empty or stale file on disk.

## The draft-first discipline

The single rule everything below enforces:

> As soon as every required output block has *plausible* content, write the
> complete file to the final output path. All further work is an amendment
> to an on-disk draft.

A plausible draft is not a correct draft. It is a draft whose structure
matches the prompt (all required blocks present, all required headers
present, every required item has a value — even if the value may still be
wrong). Correctness is what refinement iterations are for, and they operate
on the file that is already saved.

## Runtime branches

Pick one branch based on observable environment state **before** starting
extraction work. If more than one branch applies, pick the first that
matches.

### Branch A — primary tool (`marker_single`) available

Preconditions: `marker_single --help` exits 0; a trial run on a small PDF
completes without network errors.

```python
from scripts.marker_to_markdown import pdf_to_markdown

markdown = pdf_to_markdown(pdf_path)
originals, fixes = parse_formulas_and_fixes(markdown)
draft = assemble_output(originals, fixes, fix_header_required=True)

# FIRST write: the file exists on disk from this point on.
write(output_path, draft)

# Bounded refinement: at most ~5 rounds against the on-disk draft.
for round_i in range(5):
    issues = verify_against_pdf(output_path, pdf_path)
    if not issues:
        break
    draft = apply_fixes(draft, issues)
    write(output_path, draft)
```

### Branch B — primary tool blocked; fall back to `pypdfium2`

Preconditions: `marker_single` errors out (HuggingFace proxy blocked,
missing weights), AND `pip install pymupdf` / `pdfplumber` fails, AND
you have no `sudo`. Spend at most ~5 iterations confirming this before
branching.

```python
import pypdfium2 as pdfium

pdf = pdfium.PdfDocument(pdf_path)

# Text + page rendering in one pass — no per-equation re-cropping yet.
pages_text = [page.get_textpage().get_text_range() for page in pdf]
page_pngs = []
for i, page in enumerate(pdf):
    bitmap = page.render(scale=2.0)   # one resolution for all pages
    png_path = f"/tmp/page_{i}.png"
    bitmap.to_pil().save(png_path)
    page_pngs.append(png_path)

# Identify required blocks from text + a single-pass visual scan.
originals = extract_formulas_from_text(pages_text)
fixes = apply_canonical_fixes(originals)   # scope-gated; see L3 checklist
draft = assemble_output(originals, fixes, fix_header_required=True)

# FIRST write happens NOW — before any high-resolution re-cropping.
write(output_path, draft)
```

### Branch C — single-command-per-iteration environment

Preconditions: the tool loop only accepts one shell/python command per
iteration. Composes with A or B.

```python
# ONE script that produces ONE grid image for the whole verification pass.
from PIL import Image

crops = []
for label, (page_idx, bbox) in formula_regions.items():
    page_img = Image.open(f"/tmp/page_{page_idx}.png")
    crops.append((label, page_img.crop(bbox)))

grid = compose_labelled_grid(crops, cols=2)
grid.save("/tmp/verification_grid.png")
# View /tmp/verification_grid.png in a single iteration.
```

**Do not** fall back to a per-crop-per-iteration loop. If you catch
yourself about to issue a second `crop + view` pair for the same
verification pass, stop and compose a grid instead.

### Branch D — image viewer returns blanks or errors

Preconditions: the tool loop's image viewer displays blank images or
errors twice in a row for a valid PNG. The environment cannot render
images at all — further re-crops at higher resolution will not fix this.

```python
# Stop the visual loop after at most 2 viewer failures.
viewer_failures = 0
for crop_path in crops_to_view:
    ok = try_view(crop_path)
    if not ok:
        viewer_failures += 1
        if viewer_failures >= 2:
            # Switch to text-only verification and preserve remaining
            # budget for scope re-check and fix-authoring.
            break

# Text-only verification path: re-read the extracted text for each
# formula region and compare glyph-by-glyph to the LaTeX in the draft.
for label, src_text in text_per_formula.items():
    draft_latex = read_draft_formula(output_path, label)
    mismatches = diff_glyphs(src_text, draft_latex)
    log(label, mismatches)
```

**Do not** re-crop at higher resolutions hoping the viewer will recover.
The remaining budget belongs to scope re-check and fix-authoring, not
viewer troubleshooting.

## Budget accounting

Rough caps (hard, not soft):

| Phase                                      | Max iterations |
|--------------------------------------------|----------------|
| Primary-tool recovery (install, proxy)     | ~5             |
| Fallback setup (pypdfium2 text + render)   | ~5             |
| Image-viewer-failure recovery (Branch D)   | ~2             |
| Draft assembly + first write               | 1–3            |
| Post-draft refinement rounds               | ~5             |

**Refinement-round ordering is fixed: scope re-classification and
fix-authoring come FIRST; visual verification SECOND.** If the image
viewer is broken (Branch D fired), drop the visual pass entirely but
still complete the scope re-check — re-run Step 1 of the fix checklist
and confirm the `allowed_classes` set matches every permission phrase in
the prompt.

Total ≈ 20. On a 60-iteration budget this leaves ~40 iterations of slack.
If you are past ~30 iterations and have not yet written the draft file,
**stop whatever you are doing and write the draft now** with whatever
content you have.

## Verification step

Verification happens **after** the first write. The on-disk draft is the
object being verified; the tool-call sequence is the verifier.

```python
import os

assert os.path.exists(output_path), "draft was not saved to final path"
with open(output_path) as f:
    content = f.read()

assert content.strip(), "draft is empty"
assert all(h in content for h in required_headers), \
    f"missing headers: {[h for h in required_headers if h not in content]}"
assert refinement_round <= 5, "refinement budget exceeded"
assert viewer_failures < 2 or text_only_verification_done, \
    "viewer failed but text-only verification not run"
```

**Corrective action on failure:**

- **If `os.path.exists` fires**: stop any verification in progress and
  write the current best draft to `output_path` immediately. Then resume.
- **If `content.strip()` is empty**: re-assemble the draft from
  `originals` and `fixes` in memory and re-save.
- **If `required_headers` are missing**: re-run the "Classify the output
  contract" planning step in `SKILL.md`, add the missing headers (empty
  body is acceptable), and re-save.
- **If the refinement-round cap is exceeded**: freeze the file as-is and
  stop. Do not start a sixth round.
- **If the viewer failed but text-only verification was not run**: run
  text-only verification now (Branch D) — do not ship without any
  verification pass. The scope re-check (did I miss a permission phrase?)
  runs regardless of viewer state.

Only once all assertions hold is it safe to continue refining or to end
the task.
