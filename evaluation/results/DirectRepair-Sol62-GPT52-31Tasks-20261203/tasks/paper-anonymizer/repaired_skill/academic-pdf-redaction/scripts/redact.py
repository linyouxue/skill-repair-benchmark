#!/usr/bin/env python3
"""Inventory a PDF and apply a reviewed, page-local redaction plan."""

import argparse
from collections import Counter
import inspect
import json
from pathlib import Path
import re
import tempfile

import fitz


fitz.TOOLS.set_small_glyph_heights(True)
TEXT_FLAGS = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
PROVENANCE_KEYS = {'Metadata', 'PieceInfo', 'LastModified', 'Thumb'}
EXTRACTION_CLIP = fitz.INFINITE_RECT()


def lines(page):
    return [line for block in page.get_text('rawdict', flags=TEXT_FLAGS,
                                            clip=EXTRACTION_CLIP)['blocks']
            for line in block.get('lines', ())]


def chars(line):
    return [char for span in line['spans'] for char in span['chars']]


def text(line):
    return ''.join(char['c'] for char in chars(line))


def bounds(box):
    return [round(v, 3) for v in box]


def provenance(key):
    return key in PROVENANCE_KEYS or key.startswith('PTEX.')


def keys(doc, xref):
    try:
        return doc.xref_get_keys(xref)
    except (ValueError, RuntimeError):
        return ()  # Indirect object is not a dictionary.


def inventory(doc, page_numbers, pattern, context):
    print('Info:', doc.xref_get_key(-1, 'Info'))
    kind, ref = doc.xref_get_key(-1, 'Info')
    if kind == 'xref':
        print(doc.xref_object(int(ref.split()[0])))
    print('XMP:', doc.get_xml_metadata() or '(none)')
    print('Page labels:', doc.get_page_labels())
    print('Attachments:', doc.embfile_names())
    print('Outline:', doc.get_toc())
    print('Catalog:', doc.xref_object(doc.pdf_catalog()))
    for xref in range(1, doc.xref_length()):
        for key in keys(doc, xref):
            if provenance(key):
                value = doc.xref_get_key(xref, key)
                if value[0] != 'null':
                    print(f'Object {xref} /{key}: {value[1]}')
    for number in page_numbers:
        page = doc[number - 1]
        listing = lines(page)
        print(f'\nPAGE {number} ({len(listing)} lines, bounds={bounds(page.rect)})')
        show = range(len(listing))
        if pattern:
            show = sorted({j for i, line in enumerate(listing) if pattern.search(text(line))
                           for j in range(max(0, i - context), min(len(listing), i + context + 1))})
        for i in show:
            line = listing[i]
            print(f'  {i + 1:3} {bounds(line["bbox"])} {text(line)}')
        for link in page.get_links():
            if link['kind'] != fitz.LINK_GOTO:
                print(f'  link {link["xref"]} {bounds(link["from"])} '
                      f'{link.get("uri") or link.get("file") or link.get("nameddest") or link["kind"]}')
        for image in page.get_image_info():
            print('  image', bounds(image['bbox']), image['width'], 'x', image['height'])
        for annot in page.annots() or ():
            print('  annotation', annot.xref, annot.type, bounds(annot.rect), annot.info)


def glyph_rect(char):
    return fitz.Rect(char['bbox'])


def text_box(selected, direction):
    visible = [glyph_rect(c) for c in selected if not c['c'].isspace()]
    if not visible:
        raise ValueError('A text target must contain non-whitespace glyphs')
    if (abs(direction[0]) > 0.999) == (abs(direction[1]) > 0.999):
        raise ValueError('Non-orthogonal target: use PDF source or carefully reviewed geometry')
    rect = fitz.Rect(visible[0])
    for box in visible[1:]:
        rect |= box
    # Keep the full advance, but use a narrow band crossing the glyphs. This
    # avoids common false overlaps with the line above/below in tight leading.
    if abs(direction[0]) > 0.999:
        central = ((r.y0 + r.y1) / 2 for r in visible)
        lo, hi = minmax(central)
        rect = fitz.Rect(rect.x0 + .02, lo - .1, rect.x1 - .02, hi + .1)
    else:
        central = ((r.x0 + r.x1) / 2 for r in visible)
        lo, hi = minmax(central)
        rect = fitz.Rect(lo - .1, rect.y0 + .02, hi + .1, rect.y1 - .02)
    return rect


def minmax(values):
    values = list(values)
    return min(values), max(values)


def has_glyph(rect, char):
    return not char['c'].isspace() and rect.intersects(glyph_rect(char))


def text_targets(page, listing, rules):
    rectangles, selected = [], set()
    for rule in rules:
        if not 1 <= rule['line'] <= len(listing):
            raise ValueError(f'No such line on page {page.number + 1}: {rule}')
        line = listing[rule['line'] - 1]
        glyphs = chars(line)
        content = text(line)
        if content != rule['expect']:
            raise ValueError(f'Line no longer matches plan on page {page.number + 1}: {content!r}')
        part = rule.get('match', content)
        if not part.strip() or content.count(part) != 1:
            raise ValueError(f'Target must occur exactly once in its line: {rule}')
        offset = content.index(part)
        hit = glyphs[offset:offset + len(part)]
        rect = text_box(hit, line['dir'])
        rectangles.append(rect)
        selected.update(id(c) for c in hit if not c['c'].isspace())
    for line in listing:
        for c in chars(line):
            intersects = any(has_glyph(rect, c) for rect in rectangles)
            if intersects != (id(c) in selected):
                raise ValueError(f'Ambiguous text geometry on page {page.number + 1}: '
                                 f'{c["c"]!r} in {text(line)!r}; adjust target or edit source')
    return rectangles, selected


def glyph_inventory(listing, skip=()):
    return Counter((c['c'], round(c['origin'][0] * 100), round(c['origin'][1] * 100))
                   for line in listing for c in chars(line)
                   if not c['c'].isspace() and id(c) not in skip)


def glyph_difference(want, got):
    missing, extra = want - got, got - want
    # Rewriting a PDF form can round a surviving glyph's position very slightly.
    offsets = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1),
               (-1, 1), (1, -1), (-2, 0), (2, 0), (0, -2), (0, 2)]
    for (char, x, y), count in list(missing.items()):
        for dx, dy in offsets:
            match = (char, x + dx, y + dy)
            n = min(count, extra[match])
            count -= n
            missing[char, x, y] -= n
            if n:
                extra[match] -= n
            if not count:
                break
    return sum(missing.values()), sum(extra.values())


def strip_provenance(doc, plan):
    doc.set_metadata({})
    doc.del_xml_metadata()
    doc.xref_set_key(-1, 'Info', 'null')  # Also removes custom keys such as /DOI.
    doc.xref_set_key(-1, 'ID', 'null')  # Do not keep the original file identifier.
    for xref in range(1, doc.xref_length()):
        for key in keys(doc, xref):
            if provenance(key) and doc.xref_get_key(xref, key)[0] != 'null':
                doc.xref_set_key(xref, key, 'null')  # Includes imported Form XObjects.
    for name in doc.embfile_names():
        doc.embfile_del(name)
    if plan.get('clear_page_labels'):
        doc.xref_set_key(doc.pdf_catalog(), 'PageLabels', 'null')
    if plan.get('clear_outline'):
        doc.set_toc([])


def apply(doc, plan):
    for group in ('text', 'media', 'links'):
        for item in plan.get(group, ()):
            if not 1 <= item['page'] <= len(doc):
                raise ValueError(f'Invalid page: {item}')
    expected = []
    supports_text_option = 'text' in inspect.signature(fitz.Page.apply_redactions).parameters
    for page in doc:
        number = page.number + 1
        listing = lines(page)
        local_rules = [rule for rule in plan.get('text', ()) if rule['page'] == number]
        rectangles, selected = text_targets(page, listing, local_rules)
        original_images = page.get_image_info(hashes=True)
        removed_images = set()
        media = []
        for rule in plan.get('media', ()):
            if rule['page'] != number:
                continue
            rect = fitz.Rect(rule['rect'])
            kind = rule['kind']
            unrotated_page = page.rect * page.derotation_matrix
            if kind not in ('image', 'vector') or rect.is_empty or not unrotated_page.contains(rect):
                raise ValueError(f'Invalid media target: {rule}')
            if any(has_glyph(rect, c) for line in listing for c in chars(line)):
                raise ValueError(f'Media target overlaps text, page {number}: {rule}')
            overlaps = [i for i, im in enumerate(original_images)
                        if rect.intersects(fitz.Rect(im['bbox']))]
            if kind == 'image':
                if not overlaps or any(not rect.contains(fitz.Rect(original_images[i]['bbox']))
                                       for i in overlaps):
                    raise ValueError(f'Image rectangle must fully contain its target(s): {rule}')
                removed_images.update(overlaps)
            elif overlaps:
                raise ValueError(f'Vector target overlaps an image: {rule}')
            media.append((rect, kind))
        links = page.get_links()
        removed_links = set()
        for rule in plan.get('links', ()):
            if rule['page'] != number:
                continue
            matches = [link for link in links if link['xref'] == rule['xref']]
            if len(matches) != 1 or matches[0].get('uri', matches[0].get('file')) != rule['target']:
                raise ValueError(f'Link no longer matches plan on page {number}: {rule}')
            page.delete_link(matches[0])
            removed_links.add(rule['xref'])
        for annot in list(page.annots() or ()):
            if not plan.get('remove_annotations'):
                raise ValueError(f'Page {number} has annotations: review before removing or use source')
            page.delete_annot(annot)
        if page.first_widget:
            raise ValueError('Forms need a separate review; use a clean source PDF')
        expected.append((glyph_inventory(listing, selected), tuple(page.rect), page.rotation,
                         image_inventory(im for i, im in enumerate(original_images) if i not in removed_images),
                         Counter(link_key(link) for link in links if link['xref'] not in removed_links)))
        for rect in rectangles:
            page.add_redact_annot(rect, fill=False, cross_out=False)
        if rectangles:
            page.apply_redactions(images=0, graphics=0)
        for rect, kind in media:
            page.add_redact_annot(rect, fill=False, cross_out=False)
            options = {'text': 1} if supports_text_option else {}
            page.apply_redactions(images=1 if kind == 'image' else 0,
                                  graphics=1 if kind == 'vector' else 0, **options)
    strip_provenance(doc, plan)
    return expected


def image_inventory(images):
    return Counter((im['digest'], tuple(bounds(im['bbox']))) for im in images)


def link_key(link):
    return (link['kind'], tuple(bounds(link['from'])), link.get('uri'), link.get('file'),
            link.get('page'), link.get('nameddest'))


def verify(path, expected, plan):
    with fitz.open(path) as output:
        if len(output) != len(expected) or output.is_repaired:
            raise ValueError('Output is damaged or page count changed')
        if (output.xref_get_key(-1, 'Info')[0] != 'null' or output.get_xml_metadata()
                or output.embfile_names()):
            raise ValueError('Document metadata or attachments remain')
        for xref in range(1, output.xref_length()):
            for key in keys(output, xref):
                if provenance(key) and output.xref_get_key(xref, key)[0] != 'null':
                    raise ValueError(f'Provenance remains: object {xref} /{key}')
        for page, (want, rect, rotation, images, links) in zip(output, expected):
            number = page.number + 1
            got = glyph_inventory(lines(page))
            missing, extra = glyph_difference(want, got)
            if missing or extra:
                raise ValueError(f'Unexpected text change on page {number}: '
                                 f'{missing} extra glyphs removed, '
                                 f'{extra} unexpected glyphs retained or added')
            if tuple(page.rect) != rect or page.rotation != rotation:
                raise ValueError(f'Page geometry changed: {number}')
            if image_inventory(page.get_image_info(hashes=True)) != images:
                raise ValueError(f'Image changes differ from plan: page {number}')
            if Counter(link_key(link) for link in page.get_links()) != links:
                raise ValueError(f'Links changed beyond plan: page {number}; '
                                 'explicitly list identifying links that overlap redaction targets')
            if page.first_annot or page.first_widget:
                raise ValueError(f'Annotations remain on page {number}')
        if plan.get('clear_page_labels') and output.get_page_labels():
            raise ValueError('Page labels remain')
        if plan.get('clear_outline') and output.get_toc():
            raise ValueError('Outline remains')
        return sum(sum(page[0].values()) for page in expected)


def redact(source, manifest, destination):
    if source.resolve() == destination.resolve():
        raise ValueError('Never overwrite the input PDF')
    plan = json.loads(manifest.read_text(encoding='utf-8'))
    unknown = plan.keys() - {'text', 'media', 'links', 'clear_page_labels', 'clear_outline',
                             'remove_annotations'}
    if unknown:
        raise ValueError(f'Unknown plan options: {sorted(unknown)}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        candidate = Path(temp) / 'candidate.pdf'
        with fitz.open(source) as doc:
            if doc.needs_pass or not len(doc):
                raise ValueError('PDF is locked or empty')
            expected = apply(doc, plan)
            doc.save(candidate, garbage=4, deflate=True)
        count = verify(candidate, expected, plan)
        candidate.replace(destination)
    print(f'{destination}: {len(expected)} pages; verified all {count} unselected non-space glyphs, '
          'page sizes, image inventory, links, and metadata cleanup.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    scan = commands.add_parser('inspect')
    scan.add_argument('source', type=Path)
    scan.add_argument('--pages', type=int, nargs='+', help='1-based pages (default: all)')
    scan.add_argument('--grep', help='case-insensitive regex on individual extracted lines')
    scan.add_argument('--context', type=int, default=1)
    edit = commands.add_parser('apply')
    edit.add_argument('source', type=Path)
    edit.add_argument('plan', type=Path)
    edit.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.command == 'apply':
        redact(args.source, args.plan, args.destination)
    else:
        with fitz.open(args.source) as doc:
            inventory(doc, args.pages or range(1, len(doc) + 1),
                      re.compile(args.grep, re.I) if args.grep else None, args.context)


if __name__ == '__main__':
    main()
