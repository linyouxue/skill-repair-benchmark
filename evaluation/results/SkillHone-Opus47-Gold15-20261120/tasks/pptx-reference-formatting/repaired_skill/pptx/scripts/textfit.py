#!/usr/bin/env python3
"""Size and centre a one-line text box in a .pptx.

The recurring request is "make this label fit on one line and put it at the
bottom centre of the slide". Two things break naive attempts:

1. **Guessing the text width.** A hand-picked multiplier ("DejaVu is ~0.9x
   Arial, add 0.4in") is off by 10-20% for mixed-case titles, which either
   wraps the line or leaves a visibly loose box. This script measures real
   glyph advances from a TTF when one is available (pick a font by *family
   name*, so an Arial-metric font such as Liberation Sans is preferred over
   whatever is merely installed) and only falls back to a calibrated
   per-character estimate when no font file exists at all.

2. **Word wrapping and autofit.** ``<a:bodyPr wrap="none">`` does not mean
   "no wrapping" in PowerPoint: with ``wrap="none"`` the box is expected to
   grow to the text, and text inside a fixed ``<a:ext>`` is still laid out per
   the anchor. Setting ``wrap="square"`` (the schema default) on a box that is
   wide enough, plus ``<a:normAutofit/>``/no autofit surprise, is what keeps a
   single line on one line. The script sets ``word_wrap=True`` and then makes
   the width genuinely large enough, and clears any inherited ``<a:spAutoFit>``
   that would otherwise resize the box on open.

It also receives the text box's *insets*: PowerPoint adds left+right
``lIns``/``rIns`` (0.1in each by default) on top of the text, so a box sized to
exactly the text width still wraps.

Usage
-----
    python textfit.py deck.pptx out.pptx --shape slide2/shape3 \
        --font Arial --size 16 --color 989596 --bold off \
        --align center --valign bottom --margin 0.35

    # fit every non-placeholder text box under a size threshold (dry run)
    python textfit.py deck.pptx --select-all-textboxes --dry-run

Options that matter
-------------------
``--shape``/``--select``  shape id, cNvPr name, or slideN/shapeM (see
                          fix_ooxml.py list-shapes).
``--height``              default: one line at the given font size plus insets.
``--max-width``           never exceed the slide width minus ``--side-margin``;
                          if the text still does not fit it is reported, not
                          silently wrapped.
``--report-only``         print measurements without saving.

Exit status is non-zero when a requested shape cannot be made to fit on one
line within ``--max-width``; that is a signal to reduce the font size or wrap
deliberately, not to widen past the slide edge.
"""

import argparse
import glob
import os
import re
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

# Reuse the shape-resolution and color helpers from fix_ooxml so the two
# scripts agree on how shapes are addressed.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_ooxml import find_shape, normalize_hex  # noqa: E402

EMU_PER_IN = 914400

FONT_DIRS = (
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.fonts"),
    os.path.expanduser("~/.local/share/fonts"),
    "/Library/Fonts",
    "/System/Library/Fonts",
    "C:\\Windows\\Fonts",
)

# Width per 1pt of font size for a plain-ASCII proportional face, as a
# fraction of the em. Used only when no TTF can be found. Calibrated against
# Arial/Helvetica advances (M=0.833, i=0.222, space=0.278 avg mixed case
# ~0.50); uppercase and digits are wider.
CHAR_WIDTH_EM = {
    "default": 0.50,
    "wide": 0.72,      # m, w, M, W
    "narrow": 0.28,    # i, l, j, t, f, r, space-ish
    "space": 0.28,
    "upper": 0.66,
    "digit": 0.556,
}
WIDE_CHARS = set("mwMW@%")
NARROW_CHARS = set("iljtfrI.,:;'!|()[]")


def find_font_file(family, bold=False, italic=False):
    """Locate a TTF/OTF whose family matches ``family``.

    Searched by family name across the usual font directories, because the
    interesting case is "the deck asks for Arial but only Liberation Sans is
    installed" - Liberation Sans is metrically identical to Arial, so
    measuring it gives the right width. Returns the path or None.
    """
    want = re.sub(r"[^a-z0-9]", "", family.lower())
    if not want:
        return None
    dirs = list(FONT_DIRS)
    env_dirs = os.environ.get("PPTX_FONT_DIRS", "")
    dirs = [d for d in env_dirs.split(os.pathsep) if d] + dirs
    candidates = []
    for root in dirs:
        if not os.path.isdir(root):
            continue
        for pattern in ("*.ttf", "*.otf", "*.TTF", "*.OTF", "*.ttc"):
            candidates.extend(glob.glob(os.path.join(root, "**", pattern), recursive=True))
    if not candidates:
        return None

    ranked = []
    for path in candidates:
        stem = re.sub(r"[^a-z0-9]", "", os.path.splitext(os.path.basename(path))[0].lower())
        if want not in stem:
            continue
        score = 0
        # Exact family, then metric-compatible aliases.
        if stem == want:
            score += 4
        for alias in ARIAL_ALIASES.get(want, ()):
            if stem.startswith(alias):
                score += 3
        if bold and "bold" in stem:
            score += 2
        if bold and "bold" not in stem:
            score -= 2
        if italic and "italic" in stem or italic and "oblique" in stem:
            score += 1
        if not italic and ("italic" in stem or "oblique" in stem):
            score -= 1
        if "mono" in stem:
            score -= 2
        ranked.append((score, path))
    if not ranked:
        return None
    ranked.sort(key=lambda t: (-t[0], len(t[1])))
    return ranked[0][1]


# Families whose metrics are interchangeable in practice.
ARIAL_ALIASES = {
    "arial": ("liberationsans", "arimo", "helvetica", "nimbussans", "freesans"),
    "helvetica": ("liberationsans", "arial", "arimo", "nimbussans"),
    "timesnewroman": ("liberationserif", "tinos", "nimbusroman"),
    "couriernew": ("liberationmono", "cousine", "nimbusmono"),
    "calibri": ("carlito",),
    "cambria": ("caladea",),
}


def _is_wide(ch):
    """True for East-Asian wide (full-width) characters, which occupy a full em."""
    o = ord(ch)
    return (
        0x1100 <= o <= 0x115F        # Hangul Jamo
        or 0x2E80 <= o <= 0xA4CF     # CJK radicals .. Yi
        or 0xAC00 <= o <= 0xD7A3     # Hangul syllables
        or 0xF900 <= o <= 0xFAFF     # CJK compatibility ideographs
        or 0xFE30 <= o <= 0xFE6F     # CJK compatibility forms
        or 0xFF00 <= o <= 0xFF60     # full-width forms
        or 0xFFE0 <= o <= 0xFFE6
        or 0x1F300 <= o <= 0x1FAFF   # emoji
        or 0x20000 <= o <= 0x3FFFD   # CJK extension planes
    )


def _pil_default_font():
    """Pillow's bundled default face at a 1000-unit em, or None."""
    try:
        from PIL import ImageFont

        return ImageFont.load_default(size=1000)
    except Exception:
        return None


class TextMeasurer:
    """Measure rendered text width, preferring real font metrics."""

    def __init__(self, family, size_pt, bold=False, italic=False):
        self.family = family
        self.size_pt = float(size_pt)
        self.bold = bold
        self.italic = italic
        self.font_path = find_font_file(family, bold, italic)
        self._pil_font = None
        self._load_error = None
        if self.font_path:
            try:
                from PIL import ImageFont

                # Measure at a 1000-unit em and scale: hinting makes small
                # pixel sizes inaccurate by several percent.
                self._pil_font = ImageFont.truetype(self.font_path, 1000)
            except Exception as exc:  # pragma: no cover - depends on host
                self._load_error = str(exc)
                self._pil_font = None
        if self._pil_font is None:
            # No matching file, but Pillow may still carry a default face that
            # gives real advances (its Aileron fallback is ~Arial-wide). Prefer
            # that over the hand-calibrated per-character table.
            self._pil_font = _pil_default_font()
            self.font_path = None

    @property
    def method(self):
        if self._pil_font is not None:
            name = os.path.basename(self.font_path) if self.font_path else "pillow-default"
            return f"ttf:{name}"
        return "estimate:per-character"

    @staticmethod
    def _wide_glyph_count(text):
        """Count full-width (CJK and similar) characters in ``text``."""
        return sum(1 for ch in text if _is_wide(ch))

    def width_pt(self, text):
        """Advance width of ``text`` in points at the configured size.

        CJK glyphs are a full em wide; a Latin fallback face often reports them
        as missing (zero-width) glyphs, which would badly under-size a box
        holding a Japanese or Chinese label. Those characters are therefore
        measured at one em each regardless of what the font reports.
        """
        if not text:
            return 0.0
        wide = self._wide_glyph_count(text)
        if self._pil_font is not None:
            # Measured at a 1000px em, so this is already in em units.
            em_units = self._pil_font.getlength(text)
            if wide:
                # Latin-centric fallback faces report CJK glyphs as missing or
                # half-width (commonly 500/1000); a real full-width glyph is a
                # whole em. Rather than trusting the face, measure the
                # non-wide remainder and charge a full em for each CJK glyph.
                narrow = "".join(ch for ch in text if not _is_wide(ch))
                measured_wide = em_units - (self._pil_font.getlength(narrow) if narrow else 0.0)
                if measured_wide / max(wide, 1) < 900.0:
                    em_units = wide * 1000.0 + (self._pil_font.getlength(narrow) if narrow else 0.0)
            return em_units / 1000.0 * self.size_pt
        total = 0.0
        for ch in text:
            if _is_wide(ch):
                total += 1.0
            elif ch == " ":
                total += CHAR_WIDTH_EM["space"]
            elif ch in WIDE_CHARS:
                total += CHAR_WIDTH_EM["wide"]
            elif ch in NARROW_CHARS:
                total += CHAR_WIDTH_EM["narrow"]
            elif ch.isdigit():
                total += CHAR_WIDTH_EM["digit"]
            elif ch.isupper():
                total += CHAR_WIDTH_EM["upper"]
            else:
                total += CHAR_WIDTH_EM["default"]
        return total * self.size_pt

    def width_in(self, text):
        return self.width_pt(text) / 72.0


def _runs_text(paragraph):
    return "".join(r.text for r in paragraph.runs) or paragraph.text


def restyle_runs(shape, family=None, size=None, color=None, bold=None):
    """Apply font attributes to *every* run in the shape.

    A paper-title box is often split into several runs (the acronym in one
    font, the rest in another), so styling only the first run leaves mixed
    formatting behind. Empty paragraphs get an ``endParaRPr``-free run only if
    they already have text.
    """
    changed = 0
    for paragraph in shape.text_frame.paragraphs:
        runs = paragraph.runs
        if not runs and paragraph.text:
            runs = [paragraph.add_run()]
        for run in runs:
            font = run.font
            if family is not None:
                # latin/ea/cs are separate attributes: a mixed CJK+Latin title
                # keeps its old look unless all three typefaces are set.
                set_typefaces(run, family)
            if size is not None:
                font.size = Pt(size)
            if bold is not None:
                font.bold = bold
            if color is not None:
                try:
                    rgb = normalize_hex(color)
                except ValueError as exc:
                    raise SystemExit(str(exc)) from None
                font.color.rgb = RGBColor.from_string(rgb)
            changed += 1
    return changed


def set_typefaces(run, family):
    """Set latin/ea/cs typefaces on a run in schema order."""
    from lxml import etree

    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    rPr = run._r.get_or_add_rPr()
    for tag in ("latin", "ea", "cs"):
        el = rPr.find(a + tag)
        if el is None:
            el = etree.Element(a + tag)
            rPr.append(el)
        el.set("typeface", family)
    _order_rpr(rPr)


# CT_TextCharacterProperties fixes child order: fill/effect elements first,
# then underline-ish line elements, then the latin/ea/cs typefaces, then
# hyperlinks. Everything from <a:latin> onward must stay at the end.
_RPR_LATE_TAGS = [
    "{http://schemas.openxmlformats.org/drawingml/2006/main}" + t
    for t in ("latin", "ea", "cs", "sym", "hlinkClick", "hlinkMouseOver")
]


def _order_rpr(rPr):
    """Move latin/ea/cs (in that order) after any fill elements."""
    present = [rPr.find(t) for t in _RPR_LATE_TAGS]
    late = []
    for t, el in zip(_RPR_LATE_TAGS, present):
        if el is not None and el not in late:
            late.append(el)
    if not late:
        return
    for el in late:
        rPr.remove(el)
    for el in late:
        rPr.append(el)


def set_box_geometry(shape, width, align="center", valign="bottom", slide_w=None, slide_h=None, margin=None):
    """Size the box and place it horizontally per ``align`` / vertically per ``valign``."""
    shape.width = width
    if slide_w is not None:
        if align == "center":
            shape.left = int((slide_w - width) / 2)
        elif align == "right":
            shape.left = int(slide_w - width - Inches(margin or 0))
        else:
            shape.left = int(Inches(margin or 0))
    if slide_h is not None and valign in ("bottom", "middle", "top"):
        h = shape.height
        if valign == "bottom":
            shape.top = int(slide_h - h - Inches(margin or 0))
        elif valign == "middle":
            shape.top = int((slide_h - h) / 2)
        else:
            shape.top = int(Inches(margin or 0))


def insets_in(shape):
    """(left+right inset, top+bottom inset) in inches, with PowerPoint defaults."""
    bodyPr = shape.text_frame._txBody.find(
        "{http://schemas.openxmlformats.org/drawingml/2006/main}bodyPr"
    )
    def num(attr, default):
        if bodyPr is not None and bodyPr.get(attr) is not None:
            return Emu(int(bodyPr.get(attr))).inches
        return default
    # DrawingML defaults: lIns=rIns=0.1in, tIns=bIns=0.05in.
    return num("lIns", 0.1) + num("rIns", 0.1), num("tIns", 0.05) + num("bIns", 0.05)


def prepare_single_line(shape):
    """Configure a text frame so PowerPoint keeps the text on one line.

    ``word_wrap=True`` (``wrap="square"``) plus a wide enough box is the
    reliable combination; ``wrap="none"`` triggers shape auto-growth and
    leaves a box whose stored width no longer matches what the user sees.
    ``<a:spAutoFit>``/``<a:normAutofit>`` are removed for the same reason.
    """
    tf = shape.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    bodyPr = tf._txBody.find("{http://schemas.openxmlformats.org/drawingml/2006/main}bodyPr")
    if bodyPr is not None:
        bodyPr.set("wrap", "square")


def fit_shape(
    shape,
    family=None,
    size=None,
    color=None,
    bold=None,
    align="center",
    valign="bottom",
    margin=0.35,
    padding=0.08,
    max_width_in=None,
    slide_w=None,
    slide_h=None,
    min_width_in=None,
):
    """Restyle, measure, resize and reposition one shape.

    Returns a dict of measurements. ``fits`` is False when the text needs more
    than ``max_width_in`` - the caller decides whether that is acceptable.
    """
    effective_size = size
    if effective_size is None:
        sizes = [r.font.size.pt for p in shape.text_frame.paragraphs for r in p.runs if r.font.size]
        effective_size = max(sizes) if sizes else 18.0
    effective_family = family
    if effective_family is None:
        names = [r.font.name for p in shape.text_frame.paragraphs for r in p.runs if r.font.name]
        effective_family = names[0] if names else "Arial"
    if bold is None:
        # Bold advances are ~2-5% wider; respect the run's existing weight
        # rather than assuming regular.
        flags = [r.font.bold for p in shape.text_frame.paragraphs for r in p.runs]
        is_bold = any(flags) is True
    else:
        is_bold = bool(bold)

    if family is not None or size is not None or color is not None or bold is not None:
        restyle_runs(shape, family=family, size=size, color=color, bold=bold)

    prepare_single_line(shape)
    text = shape.text_frame.text.replace("\n", " ")
    measurer = TextMeasurer(effective_family, effective_size, bold=is_bold)
    text_w = measurer.width_in(text)
    llr, _ttb = insets_in(shape)
    width_in = text_w + llr + padding
    if min_width_in:
        width_in = max(width_in, min_width_in)

    fits = True
    if max_width_in is not None and width_in > max_width_in:
        fits = False
        width_in = max_width_in

    line_h = effective_size * 1.2 / 72.0
    _, ttb = insets_in(shape)
    height_in = line_h + ttb

    shape.width = Inches(width_in)
    shape.height = Inches(height_in)
    set_box_geometry(shape, shape.width, align=align, valign=valign,
                     slide_w=slide_w, slide_h=slide_h, margin=margin)
    if shape.has_text_frame:
        tf = shape.text_frame
        tf.vertical_anchor = {"bottom": MSO_ANCHOR.BOTTOM, "middle": MSO_ANCHOR.MIDDLE, "top": MSO_ANCHOR.TOP}[valign]
        for p in tf.paragraphs:
            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align]

    return {
        "text": text,
        "width_in": round(width_in, 3),
        "text_width_in": round(text_w, 3),
        "needed_in": round(text_w + llr + padding, 3),
        "height_in": round(height_in, 3),
        "left_in": round(Emu(shape.left).inches, 3),
        "top_in": round(Emu(shape.top).inches, 3),
        "fits": fits,
        "measured_by": measurer.method,
    }


def can_have_text(shape):
    return shape.has_text_frame and shape.text_frame.text.strip() != ""


def cmd(args):
    prs = Presentation(args.input)
    slide_w = prs.slide_width
    slide_h = prs.slide_height
    max_width_in = args.max_width if args.max_width else Emu(slide_w).inches - 2 * args.side_margin

    selectors = []
    if args.shape:
        selectors.extend(s.strip() for s in args.shape.split(",") if s.strip())
    if args.select_all_textboxes:
        for s_idx, slide in enumerate(prs.slides):
            for m_idx, shape in enumerate(slide.shapes):
                if shape.is_placeholder or not can_have_text(shape):
                    continue
                selectors.append(f"slide{s_idx}/shape{m_idx}")

    if not selectors:
        print("nothing selected; pass --shape or --select-all-textboxes", file=sys.stderr)
        return 2

    results = []
    problems = []
    for sel in selectors:
        s_idx, shape = find_shape(prs, sel)
        if not can_have_text(shape):
            problems.append(f"{sel}: shape has no text")
            continue
        m = fit_shape(
            shape,
            family=args.font,
            size=args.size,
            color=args.color,
            bold=None if args.bold is None else (args.bold == "on"),
            align=args.align,
            valign=args.valign,
            margin=args.margin,
            padding=args.padding,
            max_width_in=max_width_in,
            slide_w=slide_w,
            slide_h=slide_h,
            min_width_in=args.min_width,
        )
        results.append((sel, s_idx, m))
        status = "ok" if m["fits"] else "TOO WIDE"
        print(
            f"slide {s_idx} {sel}: {status} text={m['text_width_in']:.2f}in "
            f"box={m['width_in']:.2f}in h={m['height_in']:.2f}in "
            f"left={m['left_in']:.2f} top={m['top_in']:.2f} ({m['measured_by']})"
        )
        if not m["fits"]:
            problems.append(
                f"{sel}: needs {m['needed_in']:.2f}in but the limit is {max_width_in:.2f}in; "
                f"reduce --size or allow wrapping"
            )

    if args.report_only or args.dry_run:
        print("(not saved)")
        return 1 if problems else 0

    prs.save(args.output)
    print(f"wrote {args.output} ({len(results)} shape(s) fitted)")
    if problems:
        for p in problems:
            print(f"WARNING: {p}", file=sys.stderr)
        return 1
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output", nargs="?", help="output .pptx (required unless --report-only)")
    ap.add_argument("--shape", default=None, help="shape id, name, or slideN/shapeM (comma separated)")
    ap.add_argument("--select-all-textboxes", action="store_true",
                    help="fit every non-placeholder text box on every slide")
    ap.add_argument("--font", default=None, help="typeface to apply and measure (default: keep)")
    ap.add_argument("--size", type=float, default=None, help="font size in points (default: keep largest)")
    ap.add_argument("--color", default=None, help="font color as 6-digit hex, with or without '#'")
    ap.add_argument("--bold", choices=["on", "off"], default=None, help="force bold on/off (default: keep)")
    ap.add_argument("--align", choices=["left", "center", "right"], default="center")
    ap.add_argument("--valign", choices=["top", "middle", "bottom"], default="bottom")
    ap.add_argument("--margin", type=float, default=0.35,
                    help="gap in inches from the slide edge for bottom/left/right placement")
    ap.add_argument("--padding", type=float, default=0.08,
                    help="slack in inches added beyond the measured text width")
    ap.add_argument("--min-width", type=float, default=None, help="never shrink below this width (inches)")
    ap.add_argument("--max-width", type=float, default=None,
                    help="hard limit in inches (default: slide width minus 2*--side-margin)")
    ap.add_argument("--side-margin", type=float, default=0.25)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.output and not (args.report_only or args.dry_run):
        print("output file is required unless --report-only/--dry-run", file=sys.stderr)
        return 2
    return cmd(args)


if __name__ == "__main__":
    sys.exit(main())
