from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

prs = Presentation('/root/Awesome-Agent-Papers.pptx')
print(f"Slides: {len(prs.slides)}")
print(f"Slide dims: {prs.slide_width} x {prs.slide_height}  ({Emu(prs.slide_width).inches}in x {Emu(prs.slide_height).inches}in)")
print()

for idx, slide in enumerate(prs.slides):
    print(f"=== Slide {idx} (layout={slide.slide_layout.name}) ===")
    for shp in slide.shapes:
        if not shp.has_text_frame:
            print(f"  [no-tf] type={shp.shape_type} name={shp.name}")
            continue
        text = shp.text_frame.text.strip().replace('\n', ' | ')
        is_ph = shp.is_placeholder
        ph_type = shp.placeholder_format.type if is_ph else None
        print(f"  shape_id={shp.shape_id} type={shp.shape_type} ph={is_ph}({ph_type}) "
              f"pos=({Emu(shp.left).inches:.2f},{Emu(shp.top).inches:.2f}) "
              f"size=({Emu(shp.width).inches:.2f}x{Emu(shp.height).inches:.2f}) "
              f"text={text[:120]!r}")
