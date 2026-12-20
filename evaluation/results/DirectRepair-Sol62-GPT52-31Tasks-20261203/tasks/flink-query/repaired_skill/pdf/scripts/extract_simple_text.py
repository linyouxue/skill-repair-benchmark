#!/usr/bin/env python3
"""Offline fallback for simple PDFs with inline fonts, ToUnicode maps and hex Tj text.

This is not a general PDF parser, a layout renderer, or OCR. It ignores images
and vector graphics. Use a full extractor when available and spot-check results.
"""

import argparse
import re
import sys
import zlib
from pathlib import Path


class UnsupportedPDF(ValueError):
    pass


NUMBER = rb'[-+]?(?:\d+(?:\.\d*)?|\.\d+)'
FONT = re.compile(rb'/(\S+)\s+' + NUMBER + rb'\s+Tf')
POSITION = re.compile(rb'(?:' + NUMBER + rb'\s+){4}(' + NUMBER + rb')\s+(' + NUMBER + rb')\s+Tm')
HEX_SHOW = re.compile(rb'<([0-9A-Fa-f\s]+)>\s+Tj')


def extract(data):
    if not data.startswith(b'%PDF-'):
        raise UnsupportedPDF('not a PDF')
    if re.search(rb'/Encrypt\b|/Type\s*/ObjStm\b', data):
        raise UnsupportedPDF('encrypted PDFs and compressed object tables are not supported')
    objects = {int(n): body for n, body in
               re.findall(rb'(?m)^(\d+)\s+0\s+obj\s*\r?\n(.*?)\r?\nendobj\b', data, re.S)}

    def page_nodes(number):
        body = objects[number]
        if re.search(rb'/Type\s*/Page\b', body):
            yield body
        else:
            kids = re.search(rb'/Kids\s*\[(.*?)\]', body, re.S)
            if not kids:
                raise UnsupportedPDF('missing or indirect page children')
            for child in re.findall(rb'(\d+)\s+0\s+R', kids[1]):
                yield from page_nodes(int(child))

    def stream(number):
        parts = re.split(rb'\bstream\r?\n', objects[number], maxsplit=1)
        if len(parts) != 2:
            raise UnsupportedPDF('expected stream object')
        header, payload = parts
        length = re.search(rb'/Length\s+(\d+)(?!\d)(?!\s+\d+\s+R)', header)
        if not length:
            raise UnsupportedPDF('missing or indirect stream length')
        raw = payload[:int(length[1])]
        if re.search(rb'/Filter\s*/FlateDecode\b', header):
            return zlib.decompress(raw)
        if b'/Filter' in header:
            raise UnsupportedPDF('unsupported stream filter')
        return raw

    maps = {}

    def unicode_map(font_number):
        if font_number in maps:
            return maps[font_number]
        mapping = {}
        number = re.search(rb'/ToUnicode\s+(\d+)\s+0\s+R', objects[font_number])
        if not number:
            raise UnsupportedPDF('font has no ToUnicode map')
        contents = stream(int(number[1]))
        if not re.search(rb'begincodespacerange\s*<[\da-fA-F]{4}>\s*<[\da-fA-F]{4}>\s*endcodespacerange', contents):
            raise UnsupportedPDF('only fixed two-byte font codes are supported')
        for op, table in re.findall(rb'begin(bfchar|bfrange)\s*(.*?)end\1\b', contents, re.S):
            for line in table.splitlines():
                if not line.strip():
                    continue
                vals = re.findall(rb'<([\da-fA-F]+)>', line)
                if op == b'bfchar' and len(vals) == 2:
                    mapping[int(vals[0], 16)] = bytes.fromhex(vals[1].decode()).decode('utf-16-be')
                elif op == b'bfrange' and len(vals) == 3 and b'[' not in line:
                    a, b, start = (int(v, 16) for v in vals)
                    width = len(vals[2]) // 2
                    for code in range(a, b + 1):
                        mapping[code] = (start + code - a).to_bytes(width, 'big').decode('utf-16-be')
                else:
                    raise UnsupportedPDF('unsupported ToUnicode mapping')
        maps[font_number] = mapping
        return mapping

    catalogs = [body for body in objects.values() if re.search(rb'/Type\s*/Catalog\b', body)]
    if len(catalogs) != 1:
        raise UnsupportedPDF('expected one catalog')
    pages = re.search(rb'/Pages\s+(\d+)\s+0\s+R', catalogs[0])
    if not pages:
        raise UnsupportedPDF('cannot locate page tree')
    for body in page_nodes(int(pages[1])):
        contents = re.search(rb'/Contents\s+(\d+)\s+0\s+R', body)
        fonts = re.search(rb'/Font\s*<<(.*?)>>', body, re.S)
        if not contents or not fonts:
            raise UnsupportedPDF('expected a single content stream and inline font resources')
        font_ids = {f: int(n) for f, n in re.findall(rb'/(\S+)\s+(\d+)\s+0\s+R', fonts[1])}
        lines = []
        chunks = []
        font, x, y, old_x, old_y = None, 0, 0, 0, None
        for line in stream(int(contents[1])).splitlines():
            line = line.strip()
            match = FONT.fullmatch(line)
            if match:
                font = unicode_map(font_ids[match[1]])
            elif (match := POSITION.fullmatch(line)):
                x, y = float(match[1]), float(match[2])
            elif (match := HEX_SHOW.fullmatch(line)):
                codes = bytes.fromhex(match[1].decode())
                if not font or len(codes) % 2:
                    raise UnsupportedPDF('expected two-byte glyphs in selected font')
                text = ''.join(font[int.from_bytes(codes[i:i+2], 'big')] for i in range(0, len(codes), 2))
                if old_y is not None and (abs(y - old_y) > 8 or y != old_y and x < old_x):
                    lines.append(''.join(chunks).strip())
                    chunks = []
                elif old_y is not None and x - old_x > 24:
                    chunks.append('   ')
                chunks.append(text)
                old_x, old_y = x, y
            elif re.search(rb"(?:\b(?:Tj|TJ|Tf|Tm|Td|TD)|T\*|['\"])\s*$", line):
                raise UnsupportedPDF('unsupported text operator; use a full PDF tool')
        lines.append(''.join(chunks).strip())
        if not any(lines):
            raise UnsupportedPDF('no extractable text on page; try a full PDF tool or OCR')
        yield '\n'.join(line for line in lines if line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    args = parser.parse_args()
    try:
        pages = list(extract(args.pdf.read_bytes()))
        if not pages:
            raise UnsupportedPDF('no pages')
        for number, text in enumerate(pages, 1):
            print(f'\n--- Page {number} ---\n{text}')
    except (ValueError, KeyError, OverflowError, RecursionError, zlib.error, OSError) as exc:
        print(f'Cannot extract with the simple PDF fallback: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
