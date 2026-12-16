from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt, Emu, Inches
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn

prs = Presentation('/root/Awesome-Agent-Papers_processed.pptx')
sw, sh = prs.slide_width, prs.slide_height
print(f"Slides: {len(prs.slides)}")

for sidx, slide in enumerate(prs.slides):
    print(f"\n--- Slide {sidx} ({slide.slide_layout.name}) ---")
    for shp in slide.shapes:
        if not shp.has_text_frame:
            continue
        txt = shp.text_frame.text.strip().replace('\n',' | ')[:100]
        kind = 'PH' if shp.is_placeholder else 'TB'
        print(f"  {kind} id={shp.shape_id} pos=({Emu(shp.left).inches:.2f},{Emu(shp.top).inches:.2f}) "
              f"size=({Emu(shp.width).inches:.2f}x{Emu(shp.height).inches:.2f}) "
              f"wrap={shp.text_frame.word_wrap} text={txt!r}")
        # for non-PH boxes (the dangling titles), show run props
        if not shp.is_placeholder and shp.shape_type == MSO_SHAPE_TYPE.TEXT_BOX:
            for p in shp.text_frame.paragraphs:
                for r in p.runs:
                    print(f"     run: font={r.font.name} size={r.font.size} bold={r.font.bold} "
                          f"color={r.font.color.rgb if r.font.color and r.font.color.type else '?'}")

# Last slide reference bullets check
print("\n--- Reference slide bullets ---")
ref = prs.slides[-1]
for shp in ref.shapes:
    if not shp.has_text_frame: continue
    for i, p in enumerate(shp.text_frame.paragraphs):
        pPr = p._p.find(qn('a:pPr'))
        buNum = pPr.find(qn('a:buAutoNum')) if pPr is not None else None
        txt = ''.join(r.text or '' for r in p.runs)
        if txt.strip():
            print(f"  p{i}: buAutoNum={buNum.get('type') if buNum is not None else None} text={txt!r}")
