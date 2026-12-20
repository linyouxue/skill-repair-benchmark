#!/usr/bin/env python3
"""Patch selected numeric inputs and formula caches in an XLSX (optionally in a PPTX)."""

import argparse
from copy import copy
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from posixpath import join, normpath
import re
from zipfile import BadZipFile, ZipFile

from lxml import etree

S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def parse_xml(data):
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    if root.getroottree().docinfo.doctype:
        raise ValueError('Unexpected DTD in Office XML')
    return root


def worksheet_part(book, name):
    sheets = parse_xml(book.read('xl/workbook.xml')).findall(f'{S}sheets/{S}sheet')
    matches = [s for s in sheets if s.get('name') == name]
    if len(matches) != 1:
        raise ValueError(f'Worksheet {name!r} not found uniquely')
    rid = matches[0].get(f'{R}id')
    rels = parse_xml(book.read('xl/_rels/workbook.xml.rels'))
    matches = [r for r in rels if r.get('Id') == rid]
    if (len(matches) != 1 or matches[0].get('TargetMode') == 'External'
            or not matches[0].get('Type', '').endswith('/worksheet')):
        raise ValueError(f'No internal worksheet relationship for {name!r}')
    target = matches[0].get('Target')
    if not target:
        raise ValueError(f'Missing worksheet target for {name!r}')
    return normpath(target.lstrip('/') if target.startswith('/') else join('xl', target))


def patch_sheet(data, edits):
    root = parse_xml(data)
    cells = {}
    for cell in root.findall(f'{S}sheetData/{S}row/{S}c'):
        cells.setdefault(cell.get('r'), []).append(cell)
    seen = set()
    for address, number, is_cache in edits:
        address = address.upper()
        if address in seen or len(cells.get(address, [])) != 1:
            raise ValueError(f'Duplicate edit or missing/non-unique cell: {address}')
        seen.add(address)
        if (not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?', number)
                or not Decimal(number).is_finite()):
            raise ValueError(f'{address} needs a finite numeric value')
        cell, = cells[address]
        formula, value = cell.find(f'{S}f'), cell.find(f'{S}v')
        if cell.get('t', 'n') != 'n' or is_cache != (formula is not None):
            kind = 'a numeric formula cell' if is_cache else 'a numeric input (not a formula)'
            raise ValueError(f'{address} must be {kind}')
        if value is None:
            if not is_cache:
                raise ValueError(f'{address} has no existing numeric value')
            value = etree.Element(f'{S}v')
            formula.addnext(value)
        value.text = number
    doc = root.getroottree()
    return etree.tostring(doc, encoding='UTF-8', xml_declaration=True,
                          standalone=doc.docinfo.standalone)


def replace_member(source, part, data):
    names = source.namelist()
    if len(set(names)) != len(names) or part not in names:
        raise ValueError(f'Archive contains duplicate members or is missing {part!r}')
    out = BytesIO()
    with ZipFile(out, 'w') as archive:
        archive.comment = source.comment
        for member in source.infolist():
            payload = data if member.filename == part else source.read(member)
            archive.writestr(copy(member), payload)
    return out.getvalue()


def patch_workbook(book, sheet, edits):
    part = worksheet_part(book, sheet)
    return replace_member(book, part, patch_sheet(book.read(part), edits))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--embedding', metavar='ZIP_MEMBER',
                        help='member of the input PPTX containing a directly embedded .xlsx')
    parser.add_argument('--sheet', required=True, help='Excel worksheet tab name')
    parser.add_argument('--value', nargs=2, action='append', default=[], metavar=('CELL', 'NUMBER'),
                        help='update an existing non-formula numeric cell (repeatable)')
    parser.add_argument('--cache', nargs=2, action='append', default=[], metavar=('CELL', 'NUMBER'),
                        help='store an independently verified numeric formula result without changing its formula')
    args = parser.parse_args()
    edits = [(addr, num, False) for addr, num in args.value]
    edits += [(addr, num, True) for addr, num in args.cache]
    if not edits:
        parser.error('specify at least one --value or --cache')
    if (args.input.resolve() == args.output.resolve()
            or (args.output.exists() and args.input.exists() and args.input.samefile(args.output))):
        parser.error('choose a separate output file')
    try:
        with ZipFile(args.input) as source:
            if args.embedding:
                with ZipFile(BytesIO(source.read(args.embedding))) as book:
                    updated = patch_workbook(book, args.sheet, edits)
                result = replace_member(source, args.embedding, updated)
            else:
                result = patch_workbook(source, args.sheet, edits)
        args.output.write_bytes(result)
    except (OSError, KeyError, ValueError, InvalidOperation, BadZipFile, etree.XMLSyntaxError) as exc:
        parser.exit(1, f'{parser.prog}: {exc}\n')


if __name__ == '__main__':
    main()
