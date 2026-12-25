# PPTX Programmatic Editing

## Purpose
Edit an existing .pptx in place with python-pptx: find specific text boxes, restyle runs, resize and reposition shapes, and append new slides whose bullets use real PPTX auto-numbering. The skill is workflow-first and avoids design/creation guidance.

## When to Use
Trigger when the task is to modify an existing .pptx (restyle text runs, move/resize shapes, add a summary/reference slide, deduplicate content, or enforce single-line fit) and the output must be written back as a .pptx at a given path. Do not use for creating new decks from scratch or for template-based authoring.

## Procedure
- Step 0: Discover and validate.
- Confirm the input .pptx exists and is readable; confirm the output path is writable.
- Import `python-pptx`; if missing, install `python-pptx` and `lxml`. Do not fall back to OOXML unpack/pack unless python-pptx cannot express the required change (e.g., buAutoNum).
- Read slide dimensions: `prs.slide_width`, `prs.slide_height`.
- Checkpoint signal: `len(prs.slides) > 0` and EMU dimensions are known.
- Step 1: Identify target shapes with an explicit predicate.
- Define the selection rule in code (e.g., "non-placeholder shapes of type TEXT_BOX whose text matches a paper-title heuristic"). Use `shape.has_text_frame`, `shape.is_placeholder`, and `shape.shape_type == MSO_SHAPE_TYPE.TEXT_BOX`.
- Log each matched (slide_index, shape_id, text) for traceability before mutating.
- Checkpoint signal: a printed list of candidates; fail fast if the list is empty on a slide that was expected to have one.
- Step 2: Restyle every run inside each target text frame.
- Iterate `tf.paragraphs -> p.runs` and set per run: `run.font.name`, `run.font.size = Pt(N)`, `run.font.bold = False`, `run.font.color.rgb = RGBColor.from_string(HEX)`.
- Also set defaults on `tf.paragraphs[0]` and apply to all runs to avoid inherited theme overrides.
- Checkpoint signal: re-read the shape and assert every run has the requested font name, size, color, and bold state.
- Step 3: Resize and position with a bounded fallback for one-line fit.
- Preferred path (reliable fit): set `tf.word_wrap = False` and set `shape.width = prs.slide_width - 2*margin` (e.g., margin ~ Inches(0.25)). This guarantees a single visual line regardless of font metric availability.
- Fallback A (fit-to-text): set `tf.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT` so PowerPoint resizes the box to the text at render time.
- Fallback B (measured width): only if a matching TTF is available via Pillow `ImageFont.truetype`, compute pixel width and convert to EMU with a safety pad; do not scale an unrelated font (e.g., DejaVuSans) as an Arial proxy.
- Position: compute `shape.left = (prs.slide_width - shape.width) // 2` and `shape.top = prs.slide_height - shape.height - bottom_margin`.
- Checkpoint signal: assertions on `word_wrap`, `width`, `left`, `top` for each edited shape.
- Step 4: Append a summary/reference slide with real auto-numbered bullets.
- Add a slide with a layout that has a title + body placeholder (e.g., `prs.slide_layouts[1]`); if unavailable, add a blank layout and insert a title text box and a body text box explicitly.
- Set the title placeholder text (e.g., "Reference").
- Deduplicate list items while preserving first-seen order before writing paragraphs.
- For the body placeholder, write one paragraph per unique item with plain text only (no "1. ", "2. ", "- " prefixes).
- Enable real auto-numbering by injecting `<a:buAutoNum type="arabicPeriod"/>` into each paragraph's `<a:pPr>` using lxml. Minimal recipe: ```python from pptx.oxml.ns import qn from lxml import etree for p in body_tf.paragraphs: pPr = p._pPr if p._pPr is not None else p._p.get_or_add_pPr() for child in pPr.findall(qn('a:buAutoNum')) + pPr.findall(qn('a:buChar')) + pPr.findall(qn('a:buNone')): pPr.remove(child) buAutoNum = etree.SubElement(pPr, qn('a:buAutoNum')) buAutoNum.set('type', 'arabicPeriod') ```
- Checkpoint signal: `p._pPr.find(qn('a:buAutoNum'))` is not None for every body paragraph, and no run text starts with a digit followed by a period.
- Step 5: Validate before saving.
- Structural assertions (always run): for each edited shape verify font name, size (in Pt), color hex, bold state, `word_wrap`, width, and position; for the appended slide verify buAutoNum presence and the dedup count.
- Visual validation (optional): `soffice --headless --convert-to pdf out.pptx` then `pdftoppm -jpeg -r 150` for thumbnails.
- Fallback when `soffice` or `pdftoppm` is missing: skip rendering and rely on the structural assertions; log a notice but do not block saving.
- Checkpoint signal: all assertions print PASS; otherwise fix and re-run Step 2-4 before writing.
- Step 6: Save to the requested output path with `prs.save(output_path)` and verify the file size is non-zero and re-openable by `Presentation(output_path)`.

## Constraints / Pitfalls
- Do not fake numbering by prefixing run text with "1.", "-", or similar. Real auto-numbered bullets require `<a:buAutoNum>` in `<a:pPr>`; otherwise the verifier can detect literal prefixes.
- Do not estimate Arial widths with an unrelated font and a fudge factor. Use `word_wrap=False` with a slide-width budget, or `MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT`, or a verified TTF measurement.
- Apply font/color/bold on every run, not just the first paragraph; theme-inherited formatting will otherwise reappear.
- Only mutate shapes that pass an explicit predicate; never restyle placeholders or master/layout shapes unless the task requires it.
- Do not hard-code script paths (e.g., `ooxml/scripts/...`). Prefer python-pptx; use OOXML unpack/pack only when an element has no python-pptx API, and discover script locations with a search rather than fixed literals.
- Do not block on missing LibreOffice/Poppler; downgrade to structural assertions and continue.
- Keep edits idempotent: re-running the procedure on the output must produce the same structure (helpful for debugging and regression checks).
- Do not include creation/design palette, HTML2PPTX, or template-based authoring content in this workflow; those belong to a separate skill.