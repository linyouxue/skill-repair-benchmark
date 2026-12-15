from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt, Emu, Inches
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from lxml import etree

IN_PATH = '/root/Awesome-Agent-Papers.pptx'
OUT_PATH = '/root/Awesome-Agent-Papers_processed.pptx'

FONT_NAME = 'Arial'
FONT_SIZE_PT = 16
FONT_HEX = '989596'

prs = Presentation(IN_PATH)
sw, sh = prs.slide_width, prs.slide_height

# -------- Step 1: identify dangling paper titles --------
# Predicate: non-placeholder TEXT_BOX with a non-empty single-line text.
candidates = []  # list of (slide_idx, shape)
for sidx, slide in enumerate(prs.slides):
    for shp in slide.shapes:
        if shp.is_placeholder:
            continue
        if not shp.has_text_frame:
            continue
        if shp.shape_type != MSO_SHAPE_TYPE.TEXT_BOX:
            continue
        text = shp.text_frame.text.strip()
        if not text:
            continue
        candidates.append((sidx, shp))
        print(f"[match] slide={sidx} shape_id={shp.shape_id} text={text!r}")

assert candidates, "No dangling paper-title text boxes found"

# -------- Step 2: restyle every run --------
def restyle_tf(tf):
    for p in tf.paragraphs:
        # also set paragraph-level defaults where possible
        for run in p.runs:
            run.font.name = FONT_NAME
            run.font.size = Pt(FONT_SIZE_PT)
            run.font.bold = False
            run.font.color.rgb = RGBColor.from_string(FONT_HEX)

for _, shp in candidates:
    restyle_tf(shp.text_frame)

# -------- Step 3: resize to one line + bottom-center position --------
MARGIN_SIDE = Inches(0.25)
BOTTOM_MARGIN = Inches(0.3)

for _, shp in candidates:
    tf = shp.text_frame
    tf.word_wrap = False
    # Give full slide width (minus side margins) so single line is guaranteed
    new_w = sw - 2 * MARGIN_SIDE
    shp.width = new_w
    # Keep existing height (it's already single-line sized ~0.4in); if larger, shrink
    # Shape left centered
    shp.left = (sw - shp.width) // 2
    shp.top = sh - shp.height - BOTTOM_MARGIN

# Verify structural assertions
for sidx, shp in candidates:
    for p in shp.text_frame.paragraphs:
        for r in p.runs:
            assert r.font.name == FONT_NAME, (sidx, r.font.name)
            assert r.font.size == Pt(FONT_SIZE_PT), (sidx, r.font.size)
            assert r.font.bold is False, (sidx, r.font.bold)
            assert r.font.color.rgb == RGBColor.from_string(FONT_HEX), (sidx, r.font.color.rgb)
    assert shp.text_frame.word_wrap is False
    assert shp.width == sw - 2 * MARGIN_SIDE
    assert shp.left == (sw - shp.width) // 2
    assert shp.top == sh - shp.height - BOTTOM_MARGIN
print("[ok] styling + positioning assertions passed")

# -------- Step 4: append Reference slide with auto-numbered bullets --------
# Collect unique titles preserving first-seen order
seen = set()
unique_titles = []
for _, shp in candidates:
    t = shp.text_frame.text.strip()
    if t not in seen:
        seen.add(t)
        unique_titles.append(t)
print(f"[ref] {len(unique_titles)} unique titles out of {len(candidates)}")

# Pick a layout with title + body placeholder
layout = None
for lay in prs.slide_layouts:
    if lay.name.lower() in ('title and content',):
        layout = lay
        break
if layout is None:
    layout = prs.slide_layouts[1]

ref_slide = prs.slides.add_slide(layout)

# Set title
title_ph = None
body_ph = None
for ph in ref_slide.placeholders:
    if ph.placeholder_format.idx == 0:
        title_ph = ph
    elif ph.has_text_frame and body_ph is None and ph.placeholder_format.idx != 0:
        body_ph = ph

assert title_ph is not None, "No title placeholder"
title_ph.text = "Reference"

# If no body placeholder found, add a text box
if body_ph is None:
    body_ph = ref_slide.shapes.add_textbox(Inches(0.92), Inches(2.0), Inches(11.5), Inches(4.76))

body_tf = body_ph.text_frame
body_tf.clear()
# First paragraph already exists after clear
for i, title in enumerate(unique_titles):
    p = body_tf.paragraphs[0] if i == 0 else body_tf.add_paragraph()
    p.text = title

# Inject real auto-numbering <a:buAutoNum type="arabicPeriod"/> into each paragraph's pPr
for p in body_tf.paragraphs:
    pPr = p._p.get_or_add_pPr()
    for child in list(pPr.findall(qn('a:buAutoNum'))) + list(pPr.findall(qn('a:buChar'))) + list(pPr.findall(qn('a:buNone'))):
        pPr.remove(child)
    buAutoNum = etree.SubElement(pPr, qn('a:buAutoNum'))
    buAutoNum.set('type', 'arabicPeriod')

# Verify
for p in body_tf.paragraphs:
    assert p._p.find(qn('a:pPr')).find(qn('a:buAutoNum')) is not None
    # No literal "1. " prefix
    text = ''.join(r.text or '' for r in p.runs)
    import re
    assert not re.match(r'^\s*\d+\.\s', text), f"literal numbering in: {text!r}"
print("[ok] reference slide bullets have buAutoNum")

# -------- Step 6: save --------
prs.save(OUT_PATH)

# Reopen to verify
prs2 = Presentation(OUT_PATH)
assert len(prs2.slides) == 7
import os
print(f"[saved] {OUT_PATH} size={os.path.getsize(OUT_PATH)} slides={len(prs2.slides)}")
