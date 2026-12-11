# Textbox sizing and anchoring

Use this when a .pptx task specifies a text-fit requirement ("one line",
"fit to text", "no wrap", "shrink to fit") or a positional anchor
("bottom center", "flush left", "top right", "centered horizontally"). Use
the documented python-pptx / OOXML mechanisms — never estimate text width
with a font-rendering library (Pillow, PIL, cairo) and never pick a margin
constant out of the air.

## Sizing: three mechanisms

- `MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT` on the text frame — the shape grows or
  shrinks so its bounding box matches the rendered text. Use this when the
  shape's final width/height depends on text content.
- `MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` — the text's font size shrinks to fit a
  fixed shape. Use when the shape bounds are the constraint.
- `text_frame.word_wrap = False` — disables wrapping. Combine with
  `SHAPE_TO_FIT_TEXT` for a "single-line" or "one line" requirement.

Set internal margins explicitly (`margin_left`, `margin_right`, `margin_top`,
`margin_bottom`) so the shape's bounding box matches the text footprint;
leaving them at the python-pptx default leaves hidden padding that breaks
exact-positioning graders.

## Anchoring: derive, don't guess

Three sources for an anchor, in priority order:

1. **Task-dictated coordinates**: if the task gives an exact value, use it.
2. **Layout/master shape for the same semantic region**: if the task says
   "footer", "bottom center", "reference region", unpack the deck and find
   an existing shape on the slide's layout or master that occupies that
   region; copy its `off` (offset) and `ext` (extent) from the `<a:xfrm>`.
3. **Documented computation from slide dimensions**: when neither of the
   above applies, compute from `prs.slide_width` / `prs.slide_height`. Never
   hand-pick margins like "0.35 inches from the bottom".

### Finding the layout anchor

```bash
python ooxml/scripts/unpack.py input.pptx unpacked/
# List shapes on the layout that this slide uses, with their offsets
grep -A1 "nvSpPr\|<p:sp>" unpacked/ppt/slideLayouts/slideLayout1.xml | less
# Or search all layouts for a semantic hint
grep -B2 -A6 "Footer\|Reference\|Date\|Slide Number" unpacked/ppt/slideLayouts/*.xml
```

Branch on the result:
- **A layout shape matches the semantic region** (e.g., a Footer placeholder
  for "bottom center"): read its `<a:off x="…" y="…"/>` and
  `<a:ext cx="…" cy="…"/>` values (EMU; 914400 per inch) and use them as the
  new shape's position. The text baseline will align with existing footers.
- **No matching layout shape**: fall through to the computed anchor below.

### Computed anchor — small generic code

```python
from pptx import Presentation
from pptx.util import Inches, Emu
from pptx.enum.text import MSO_AUTO_SIZE

prs = Presentation("input.pptx")
slide = prs.slides[0]
slide_w, slide_h = prs.slide_width, prs.slide_height

# Add a text box; actual width will be reset by SHAPE_TO_FIT_TEXT below.
tb = slide.shapes.add_textbox(left=0, top=0, width=Inches(1), height=Inches(0.4))
tf = tb.text_frame
tf.word_wrap = False
tf.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
tf.margin_left = tf.margin_right = Emu(0)
tf.margin_top = tf.margin_bottom = Emu(0)
tf.paragraphs[0].text = "content that drives the width"

# After auto-size, the shape's width reflects actual rendered text.
# Center horizontally; anchor vertically from slide_height, not from a guess.
tb.left = (slide_w - tb.width) // 2
tb.top  = slide_h - tb.height    # flush bottom; adjust by task-specified offset if given
```

## Verification

Re-open the saved file and confirm the structural flags are present and the
box actually did not wrap:

```python
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE

prs = Presentation("output.pptx")
tb = prs.slides[0].shapes[-1]
tf = tb.text_frame
assert tf.word_wrap is False, "word_wrap flag not persisted"
assert tf.auto_size == MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT, "auto_size flag not persisted"

# Centering check against the slide
slide_w = prs.slide_width
assert abs((tb.left + tb.width // 2) - slide_w // 2) < 9144, (  # < 0.01"
    f"shape not centered: left={tb.left}, width={tb.width}"
)
```

If `word_wrap` or `auto_size` is not persisted, the enum import path is
wrong or the flag was set on the shape instead of the text_frame — re-apply
on `shape.text_frame`. If the centering assertion fails, recompute `left`
from the post-auto-size `tb.width` (python-pptx updates `width` lazily; a
save-reopen cycle makes the final width observable, as in the snippet above).

Then render a thumbnail
(`python scripts/thumbnail.py output.pptx workspace/thumb --cols 1`) and
visually confirm no wrap and the expected anchor; if wrap is visible, the
auto-size enum was not accepted — check that the shape is a textbox, not a
placeholder (placeholders ignore `SHAPE_TO_FIT_TEXT`).

## Anti-patterns (do not do these)

- `width = PIL.ImageFont.truetype("DejaVuSans.ttf", pt).getsize(text)[0] * 0.9`
  — font substitution and arbitrary scale factors ("× 0.9 for Arial
  approximation") do not match PowerPoint's renderer.
- `top = slide_height - Inches(0.35)` with a hand-picked `0.35` — pick either
  flush-bottom (`slide_height - shape_height`) or a value derived from a
  layout shape.
- Adding padding like `+ Inches(0.4)` to a width estimate to "cover" errors
  in the estimate — the estimate itself is the problem.
