#!/usr/bin/env python3
"""Small, shape-safe edits of a .pptx that python-pptx makes awkward.

python-pptx exposes most text formatting through its object model, but three
edits either have no API at all or silently damage the file:

* **Auto-numbered lists.** A numbered list is an ``<a:buAutoNum>`` child of the
  paragraph properties, not the characters "1. " pasted into the text. Writing
  literal number prefixes leaves no numbering, so the bullet style forgotten,
  and editing mid-list never renumbers. ``set-bullets --bullet autounum`` writes
  a real auto-numbered list instead.
* **Removing a paragraph.** ``TextFrame.clear()`` and manual ``<a:p>`` deletion
  routinely leave an empty ``<a:p>`` behind (an extra blank bullet) or make the
  ``txBody`` invalid (a ``<a:endParaRPr>`` with no ``<a:p>``). ``delete-para``
  and ``clear`` rebuild ``txBody`` in schema order.
* **Shorthand hex colors.** ``#989596`` is not a valid ``<a:srgbClr val>``;
  every color this script writes is normalized to six upper/lower-case hex
  digits without the ``#``.

Soup-free by design: this uses ``lxml`` directly so callers only need
python-pptx (which already depends on lxml).

Locating shapes
---------------
``inventory.py`` numbers shapes by *visual position*. Anything scripted by
hand should locate shapes by their real ``@id``/``@name`` instead, so edits do
not move to a different shape when the visual order shifts. ``list-shapes``
prints them with both.

Usage
-----
    python fix_ooxml.py list-shapes deck.pptx [--slide N]
    python fix_ooxml.py set-bullets deck.pptx out.pptx --select 5,6 --bullet autounum
    python fix_ooxml.py set-bullets deck.pptx out.pptx --select 6 --bullet none
    python fix_ooxml.py delete-para deck.pptx out.pptx --shape 17 --para 0,2-4
    python fix_ooxml.py clear deck.pptx out.pptx --shape 17
    python fix_ooxml.py check deck.pptx

``--select``/``--shape`` accept shape ids (as printed by ``list-shapes``) and
also ``slideN/shapeM`` (0-based, as in inventory.py) for convenience. ``--para``
accepts indexes, ``A-B`` ranges, and ``all``.

Every command except ``list-shapes``/``check`` writes a new file, so the input
is never modified in place by accident.
"""

import argparse
import re
import sys

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"

# Children of <a:p> in the order the schema requires. Used to place pPr first
# and a run/endParaRPr group second, whatever order edits introduced.
P_CHILD_ORDER = {
    qn("a:pPr"): 0,
    qn("a:r"): 1,
    qn("a:br"): 1,
    qn("a:fld"): 1,
    qn("a:endParaRPr"): 2,
}

# Children of <a:pPr> whose order the schema fixes, for bullet-bearing cases.
PPR_BULLET_CHILDREN = ("a:buClr", "a:buSzPct", "a:buFont", "a:buChar", "a:buAutoNum", "a:buNone")


def normalize_hex(value):
    """Return a bare 6-digit hex rgb string; accept '#989596', '989596', 0x""."""
    s = str(value).strip()
    if s.startswith("#"):
        s = s[1:]
    if s.lower().startswith("0x"):
        s = s[2:]
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ValueError(f"not a 6-digit hex color: {value!r}")
    return s.upper()


def _iter_slides(prs):
    """Yield (slide_index, slide_part) for every slide, in presentation order."""
    for idx, slide in enumerate(prs.slides):
        yield idx, slide


def _shape_key(shape):
    """(id, name) for a shape's <p:cNvPr>; ids are the stable handle."""
    cNvPr = shape._element.find(".//" + qn("p:cNvPr"))
    if cNvPr is None:
        return None, None
    return cNvPr.get("id"), cNvPr.get("name")


def find_shape(prs, selector):
    """Resolve a user selector to a shape.

    Accepted: a shape id ("17"), a cNvPr name ("TextBox 4"), or
    "slideN/shapeM" using 0-based indexes. Returns (slide_index, shape).
    """
    sel = selector.strip()
    # "slideN/shapeM": 0-based indexes as used by inventory.py.
    m = re.fullmatch(r"(?:slide)?(\d+)/(?:shape)?(\d+)", sel, flags=re.I)
    if m:
        s_idx, m_idx = int(m.group(1)), int(m.group(2))
        if s_idx >= len(prs.slides):
            raise SystemExit(f"slide {s_idx} does not exist (deck has {len(prs.slides)} slides)")
        shapes = list(prs.slides[s_idx].shapes)
        if m_idx >= len(shapes):
            raise SystemExit(f"slide {s_idx} has {len(shapes)} shapes; shape {m_idx} does not exist")
        return s_idx, shapes[m_idx]

    matches = []
    for s_idx, slide in _iter_slides(prs):
        for shape in slide.shapes:
            sid, name = _shape_key(shape)
            if sid == sel or name == sel:
                matches.append((s_idx, shape))
    if not matches:
        raise SystemExit(f"no shape matches {selector!r}; run list-shapes to see ids and names")
    if len(matches) > 1:
        where = ", ".join(f"slide {i}" for i, _ in matches)
        raise SystemExit(f"{selector!r} is ambiguous ({where}); use slideN/shapeM")
    return matches[0]


def text_frame_of(shape):
    """Return the <p:txBody>/<a:txBody> element of a shape, or None."""
    body = shape._element.find(qn("p:txBody"))
    if body is None:
        body = shape._element.find(qn("a:txBody"))
    return body


def paragraphs_of(shape):
    """Return the list of <a:p> elements, or [] when the shape has no text."""
    body = text_frame_of(shape)
    if body is None:
        return []
    return body.findall(qn("a:p"))


def para_text(p):
    """Concatenate every <a:t> in a paragraph."""
    return "".join(t.text or "" for t in p.iter(qn("a:t")))


def require_text(shape, selector):
    if not shape.has_text_frame or text_frame_of(shape) is None:
        raise SystemExit(f"shape {selector!r} has no text body")
    return text_frame_of(shape)


def parse_index_list(spec, count):
    """Parse 'all', '0,2-4' into a sorted list of in-range indexes."""
    spec = spec.strip()
    if spec.lower() == "all":
        return list(range(count))
    out = []
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            lo, hi = chunk.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        else:
            out.append(int(chunk))
    for i in out:
        if not 0 <= i < count:
            raise SystemExit(f"paragraph index {i} out of range (0..{count - 1})")
    return sorted(set(out))


def _sort_p_children(p):
    """Reorder a paragraph's children into schema order (stable for ties)."""
    kids = list(p)
    kids.sort(key=lambda el: P_CHILD_ORDER.get(el.tag, 1))
    for el in kids:
        p.append(el)


def get_or_add_ppr(p):
    pPr = p.find(qn("a:pPr"))
    if pPr is None:
        pPr = etree.SubElement(p, qn("a:pPr"))
        _sort_p_children(p)
    return pPr


def set_bullet(p, kind, level=None, char=None, start_at=None):
    """Set a paragraph's bullet: 'none', 'char', or 'autounum'.

    ``kind='autounum'`` writes <a:buAutoNum> so PowerPoint numbers the list
    itself; the paragraph text must NOT contain the number. ``start_at``
    restarts numbering (type + startAt) when a slide has two lists.
    """
    pPr = get_or_add_ppr(p)
    # Remove any existing bullet-bearing children first, so we never leave
    # <a:buChar> and <a:buAutoNum> next to each other.
    for tag in PPR_BULLET_CHILDREN:
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)

    kind = kind.lower()
    if kind == "none":
        etree.SubElement(pPr, qn("a:buNone"))
    else:
        if kind not in ("char", "autounum"):
            raise SystemExit(f"unknown bullet kind {kind!r} (use char, autounum, none)")
        if char is not None and kind == "char":
            buFont = etree.SubElement(pPr, qn("a:buFont"))
            buFont.set("typeface", "Arial")
        if kind == "char":
            buChar = etree.SubElement(pPr, qn("a:buChar"))
            buChar.set("char", char or "\u2022")
        else:
            buAutoNum = etree.SubElement(pPr, qn("a:buAutoNum"))
            buAutoNum.set("type", "arabicPeriod")
            if start_at is not None:
                buAutoNum.set("startAt", str(int(start_at)))

    if level is not None:
        pPr.set("lvl", str(int(level)))
    _sort_ppr_bullets(pPr)
    return pPr


def _sort_ppr_bullets(pPr):
    """Keep pPr's known children in schema order without disturbing others."""
    known = {qn(t): i for i, t in enumerate(PPR_BULLET_CHILDREN)}
    bullet_kids = [el for el in pPr if el.tag in known]
    if not bullet_kids:
        return
    others = [el for el in pPr if el.tag not in known]
    ordered = sorted(bullet_kids, key=lambda el: known[el.tag])
    for el in list(pPr):
        pPr.remove(el)
    for el in others + ordered:
        pPr.append(el)


def delete_paragraphs(shape, indexes):
    """Delete whole <a:p> elements; never leave a text body with zero paragraphs."""
    body = require_text(shape, "shape")
    paras = body.findall(qn("a:p"))
    keep = [p for i, p in enumerate(paras) if i not in indexes]
    if not keep:
        # A txBody must keep at least one <a:p>; blank the survivor instead of
        # deleting it so the slide still has a (empty) text frame.
        paras[0].clear()
        keep = [paras[0]]
    for p in paras:
        if p not in keep:
            body.remove(p)
    for p in keep:
        _sort_p_children(p)
    return len(paras) - len(keep)


def clear_text_frame(shape):
    """Blank a text body down to a single empty <a:p> in schema order."""
    body = require_text(shape, "shape")
    for p in body.findall(qn("a:p")):
        body.remove(p)
    etree.SubElement(body, qn("a:p"))
    return 1


def check_presentation(prs):
    """Cheap structural checks; returns a list of human-readable problems."""
    problems = []
    for s_idx, slide in _iter_slides(prs):
        for shape in slide.shapes:
            body = text_frame_of(shape) if shape.has_text_frame else None
            if body is None:
                continue
            sid, name = _shape_key(shape)
            label = f"slide {s_idx} shape id={sid} name={name!r}"
            paras = body.findall(qn("a:p"))
            if not paras:
                problems.append(f"{label}: text body has no <a:p>")
                continue
            tx_children = [el.tag for el in body]
            # <a:bodyPr>, <a:lstStyle>, then paragraphs.
            if tx_children[0] != qn("a:bodyPr"):
                problems.append(f"{label}: first txBody child is not a:bodyPr")
            for p in paras:
                tags = [el.tag for el in p]
                if qn("a:pPr") in tags and tags.index(qn("a:pPr")) != 0:
                    problems.append(f"{label}: a:pPr is not the first child of a paragraph")
                bullets = [t for t in tags if t in {qn(t2) for t2 in PPR_BULLET_CHILDREN}]
                if len(bullets) > 1:
                    problems.append(f"{label}: paragraph has {len(bullets)} bullet-defining children")
    return problems


def cmd_list_shapes(args):
    prs = Presentation(args.input)
    for s_idx, slide in _iter_slides(prs):
        if args.slide is not None and s_idx != args.slide:
            continue
        print(f"slide {s_idx}")
        for m_idx, shape in enumerate(slide.shapes):
            sid, name = _shape_key(shape)
            ph = shape.placeholder_format.type if shape.is_placeholder else None
            line = f"  shape {s_idx}/{m_idx} id={sid} name={name!r} type={shape.shape_type} ph={ph}"
            if shape.has_text_frame:
                n = len(paragraphs_of(shape))
                preview = shape.text_frame.text.strip().replace("\n", " | ")
                if len(preview) > 60:
                    preview = preview[:57] + "..."
                line += f" paras={n} text={preview!r}"
            print(line)
    return 0


def _load_and_select(args):
    prs = Presentation(args.input)
    out = []
    for sel in args.select.split(","):
        out.append((sel.strip(),) + find_shape(prs, sel))
    return prs, out


def cmd_set_bullets(args):
    prs, targets = _load_and_select(args)
    for sel, s_idx, shape in targets:
        body = require_text(shape, sel)
        paras = body.findall(qn("a:p"))
        # Drop trailing paragraphs that hold no text: a text body left with
        # empty trailing <a:p> shows blank bullets in PowerPoint.
        for p in reversed(paras):
            if para_text(p).strip():
                break
            if len(paras) == 1:
                break
            body.remove(p)
            paras.remove(p)
        idxs = parse_index_list(args.para, len(paras))
        if not idxs:
            print(f"  WARNING: shape {sel} has no paragraphs; nothing bulleted", file=sys.stderr)
            continue
        for n, i in enumerate(idxs):
            set_bullet(
                paras[i],
                args.bullet,
                level=0 if args.level is not None else None,
                char=args.char,
                start_at=(args.start_at if args.bullet.lower() == "autounum" else None),
            )
        print(f"  slide {s_idx} shape {sel}: {args.bullet} applied to {len(idxs)} paragraph(s)")
    prs.save(args.output)
    print(f"wrote {args.output}")
    return 0


def cmd_delete_para(args):
    prs = Presentation(args.input)
    removed_total = 0
    for sel in args.shape.split(","):
        s_idx, shape = find_shape(prs, sel.strip())
        body = require_text(shape, sel)
        n = len(body.findall(qn("a:p")))
        idxs = parse_index_list(args.para, n)
        removed = delete_paragraphs(shape, set(idxs))
        removed_total += removed
        print(f"  slide {s_idx} shape {sel}: removed {removed} of {n} paragraph(s)")
    prs.save(args.output)
    print(f"wrote {args.output} (removed {removed_total})")
    return 0


def cmd_clear(args):
    prs = Presentation(args.input)
    for sel in args.shape.split(","):
        s_idx, shape = find_shape(prs, sel.strip())
        clear_text_frame(shape)
        print(f"  slide {s_idx} shape {sel}: cleared to one empty paragraph")
    prs.save(args.output)
    print(f"wrote {args.output}")
    return 0


def cmd_check(args):
    prs = Presentation(args.input)
    problems = check_presentation(prs)
    if problems:
        for p in problems:
            print(f"PROBLEM: {p}")
        return 1
    print(f"OK: {len(prs.slides)} slide(s), text bodies are structurally valid")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list-shapes", help="print shape ids/names so edits can target them")
    p.add_argument("input")
    p.add_argument("--slide", type=int, default=None)
    p.set_defaults(func=cmd_list_shapes)

    p = sub.add_parser("set-bullets", help="set real bullets/numbering on paragraphs")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--select", required=True, help="shape id, name, or slideN/shapeM (comma separated)")
    p.add_argument("--bullet", required=True, choices=["autounum", "char", "none"])
    p.add_argument("--para", default="all", help="paragraph indexes (default: all)")
    p.add_argument("--char", default=None, help="bullet character for --bullet char (default: bullet dot)")
    p.add_argument("--level", type=int, default=None, help="paragraph level (lvl attr)")
    p.add_argument("--start-at", type=int, default=None, help="restart auto-numbering at this value")
    p.set_defaults(func=cmd_set_bullets)

    p = sub.add_parser("delete-para", help="delete whole paragraphs")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--shape", required=True)
    p.add_argument("--para", required=True, help="indexes, ranges ('1-3'), or 'all'")
    p.set_defaults(func=cmd_delete_para)

    p = sub.add_parser("clear", help="blank a text body to one empty paragraph")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--shape", required=True)
    p.set_defaults(func=cmd_clear)

    p = sub.add_parser("check", help="report structurally broken text bodies")
    p.add_argument("input")
    p.set_defaults(func=cmd_check)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
