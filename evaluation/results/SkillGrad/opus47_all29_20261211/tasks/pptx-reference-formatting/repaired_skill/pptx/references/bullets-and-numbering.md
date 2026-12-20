# Bullets and numbering (OOXML paragraph properties)

Use this when a .pptx task asks for "numbered bullets", "auto-numbered list",
"bulleted list", or any paragraph-level list marker. The correct mechanism is
an OOXML paragraph-property element inside each paragraph's `<a:pPr>`. The
paragraph's text must be the raw content only — never prepend digits (`"1. "`)
or bullet glyphs (`"• "`, `"- "`) into `<a:t>`, because PowerPoint generates
the marker from `pPr` and a grader comparing paragraph text to the raw content
will see the extra prefix as wrong.

## The two paragraph-property elements

- `<a:buAutoNum type="arabicPeriod"/>` — auto-numbered list. `type` values
  include `arabicPeriod` (`1.`), `arabicParenR` (`1)`), `romanUcPeriod` (`I.`),
  `alphaLcPeriod` (`a.`), and others; inspect the deck for the expected form.
- `<a:buChar char="•"/>` — bulleted list with a literal character marker.
- `<a:buNone/>` — explicitly suppresses any inherited bullet from the layout.

Both sit **inside** `<a:pPr>`, which is the **first** child of `<a:p>`. If
`<a:pPr>` is missing, create it before `<a:r>`.

## Inspect the deck before writing

The layout/master may already define a numbered-bullet pattern on the body
placeholder. Copy that pattern instead of inventing one:

```bash
python ooxml/scripts/unpack.py input.pptx unpacked/
grep -rn "buAutoNum\|buChar\|buNone" unpacked/ppt/slides unpacked/ppt/slideLayouts unpacked/ppt/slideMasters
```

Branch on the result:
- **Grep returns `buAutoNum` on the target slide's layout/master body
  placeholder**: the placeholder already auto-numbers. Writing raw titles into
  that placeholder is sufficient — do not add a second `buAutoNum`.
- **Grep returns `buAutoNum` or `buChar` elsewhere in the deck but not on the
  target placeholder**: copy the exact element (including `type` / `char` /
  any `startAt` attribute) into each target paragraph's `<a:pPr>`.
- **Grep returns nothing**: no numbering pattern exists; emit a fresh
  `<a:buAutoNum type="arabicPeriod"/>` on each target paragraph.

## Worked example — raw OOXML

Three auto-numbered paragraphs. Paragraph text holds only the content:

```xml
<a:txBody>
  <a:bodyPr/>
  <a:lstStyle/>
  <a:p>
    <a:pPr><a:buAutoNum type="arabicPeriod"/></a:pPr>
    <a:r><a:t>First item raw text</a:t></a:r>
  </a:p>
  <a:p>
    <a:pPr><a:buAutoNum type="arabicPeriod"/></a:pPr>
    <a:r><a:t>Second item raw text</a:t></a:r>
  </a:p>
  <a:p>
    <a:pPr><a:buAutoNum type="arabicPeriod"/></a:pPr>
    <a:r><a:t>Third item raw text</a:t></a:r>
  </a:p>
</a:txBody>
```

## Worked example — python-pptx with explicit `pPr` manipulation

python-pptx does not expose `buAutoNum` as a high-level property, so reach
into the paragraph's XML element directly:

```python
from pptx import Presentation
from pptx.util import Pt
from lxml import etree

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
nsmap = {"a": A_NS}

def set_auto_number(paragraph, num_type="arabicPeriod"):
    pPr = paragraph._pPr
    if pPr is None:
        pPr = paragraph._p.get_or_add_pPr()
    # Remove any inherited bullet markers first
    for tag in ("a:buAutoNum", "a:buChar", "a:buNone"):
        for existing in pPr.findall(tag, nsmap):
            pPr.remove(existing)
    bu = etree.SubElement(pPr, f"{{{A_NS}}}buAutoNum")
    bu.set("type", num_type)

prs = Presentation("input.pptx")
tf = prs.slides[0].shapes[0].text_frame
tf.clear()
items = ["First item raw text", "Second item raw text", "Third item raw text"]
for i, title in enumerate(items):
    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
    p.text = title            # raw content only — no "1. " prefix
    set_auto_number(p, "arabicPeriod")
prs.save("output.pptx")
```

Key invariant: `p.text` is the clean content. The marker comes from
`buAutoNum`.

## Verification

After writing, re-open and check both the stored text and the structural
marker:

```python
from pptx import Presentation
import re

prs = Presentation("output.pptx")
tf = prs.slides[0].shapes[0].text_frame
for p in tf.paragraphs:
    assert not re.match(r"^\s*(\d+[.)]|[•\-\*])\s", p.text), (
        f"paragraph text has a manual marker prefix: {p.text!r}"
    )
    pPr = p._pPr
    assert pPr is not None and (
        pPr.find("a:buAutoNum", {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}) is not None
        or pPr.find("a:buChar", {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}) is not None
    ), f"paragraph has no structural bullet marker: {p.text!r}"
```

If the first assertion fires, strip the prefix with
`p.text = re.sub(r"^\s*\d+[.)]\s*", "", p.text)` and re-run, then re-apply
`set_auto_number`. If the second fires, the `pPr` edit did not stick —
confirm `pPr` is the first child of `<a:p>` and `buAutoNum` is a direct child
of `pPr`, not of `<a:p>`.

Also validate OOXML before packing:
`python ooxml/scripts/validate.py <dir> --original <input.pptx>`. On
schema errors citing `a:buAutoNum`, check that `pPr` appears before `a:r` in
each `<a:p>` — element order inside `<a:p>` is strict.
