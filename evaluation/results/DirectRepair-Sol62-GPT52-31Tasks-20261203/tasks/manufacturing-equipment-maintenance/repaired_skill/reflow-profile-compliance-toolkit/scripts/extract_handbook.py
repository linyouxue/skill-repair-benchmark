#!/usr/bin/env python3
"""Page-marked PDF text extraction, including a narrow offline fallback.

The fallback supports the supplied Acrobat Capture-style searchable PDF:
classic indirect objects, a page tree, Flate text streams and WinAnsi strings.
It is not OCR or a general PDF parser. Prefer a full parser when available.
"""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zlib


REFERENCE = rb"(\d+)\s+\d+\s+R\b"
LITERAL = rb"\((?:\\(?:\r\n|[\s\S])|[^\\()])*\)"
HEX = rb"<[a-fA-F0-9\s]*>"
STRING = re.compile(LITERAL + b"|" + HEX)
TOKEN = re.compile(
    rb"\[(?:" + LITERAL + b"|" + HEX + rb"|[^\]()<>])*\]"
    rb"|" + LITERAL + b"|" + HEX + rb"|[^\s<>\[\]()]+"
)
ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def pdf_string(token):
    if token.startswith(b"<"):
        digits = re.sub(rb"\s+", b"", token[1:-1])
        data = bytes.fromhex((digits + (b"0" if len(digits) % 2 else b"")).decode())
    else:
        def escape(match):
            value = match[1]
            if value[:1] in b"01234567":
                return bytes([int(value, 8) % 256])
            if value.startswith((b"\r", b"\n")):
                return b""
            return ESCAPES.get(value, value)

        data = re.sub(rb"\\([0-7]{1,3}|\r\n|[\s\S])", escape, token[1:-1])
    return data.decode("cp1252", errors="replace")


def text_stream(content):
    lines = []
    pieces = []
    for text in re.findall(rb"\bBT\s+(.*?)\bET\b", content, re.S):
        args = []
        y = ypos = 0.0
        scale = 1.0
        for item in TOKEN.findall(text):
            if item == b"Tm" and len(args) >= 6:
                scale, y = float(args[-3]), float(args[-1])
            elif item in (b"Td", b"TD") and len(args) >= 2:
                y += scale * float(args[-1])
            elif item in (b"Tj", b"TJ", b"'", b'"') and args:
                if (abs(y - ypos) > 2 or item in (b"'", b'"')) and pieces:
                    lines.append("".join(pieces).strip())
                    pieces = []
                ypos = y
                pieces.append("".join(pdf_string(s) for s in STRING.findall(args[-1])))
            if item[:1] in (b"(", b"[", b"<", b"/", b"+", b"-", b".") or item[:1].isdigit():
                args.append(item)
            else:
                args.clear()
        if pieces:
            lines.append("".join(pieces).strip())
            pieces = []
    return "\n".join(line for line in lines if line)


def offline_pages(path):
    data = path.read_bytes()
    if not data.startswith(b"%PDF-") or re.search(rb"/Encrypt\s+" + REFERENCE, data):
        raise ValueError("not a supported unencrypted PDF")
    # This fallback is for traditional PDFs, not PDFs whose objects are in object streams.
    objects = {int(m[1]): m[2] for m in re.finditer(
        rb"(?:^|[\r\n])(\d+)\s+\d+\s+obj\s+(.*?)endobj\b", data, re.S
    )}
    catalogs = [o for o in objects.values() if re.search(rb"/Type\s*/Catalog\b", o[:100])]
    if len(catalogs) != 1:
        raise ValueError("expected one classic PDF catalog")
    root = re.search(rb"/Pages\s+" + REFERENCE, catalogs[0])

    def pages(number, ancestors=()):
        if number in ancestors:
            raise ValueError("cycle in PDF page tree")
        obj = objects[number]
        kids = re.search(rb"/Kids\s*\[(.*?)\]", obj, re.S)
        if kids:
            for child in re.findall(REFERENCE, kids[1]):
                yield from pages(int(child), (*ancestors, number))
            return
        refs = re.search(rb"/Contents\s*(\[[^\]]*\]|" + REFERENCE + rb")", obj)
        streams = []
        if refs:
            for ref in re.findall(REFERENCE, refs[1]):
                stream = objects[int(ref)]
                parts = re.split(rb"\bstream(?:\r\n|\r|\n)", stream, maxsplit=1)
                if len(parts) != 2:
                    raise ValueError("invalid content stream")
                header, content = parts
                if re.search(rb"/Filter\s*/FlateDecode\b", header):
                    content = zlib.decompress(content)
                elif b"/Filter" in header:
                    raise ValueError("unsupported content stream filter")
                streams.append(text_stream(content))
        yield "\n".join(streams)

    if not root:
        raise ValueError("PDF catalog has no page tree")
    return list(pages(int(root[1])))


def extract(path, offline=False):
    if not offline and shutil.which("pdftotext"):
        result = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                capture_output=True, check=False)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.decode("utf-8", errors="replace").rstrip("\f").split("\f")
    if not offline:
        try:
            from pypdf import PdfReader
            pages = [p.extract_text() or "" for p in PdfReader(path).pages]
            if any(p.strip() for p in pages):
                return pages
        except Exception as exc:
            print(f"pypdf unavailable or unsuccessful: {exc}", file=sys.stderr)
    return offline_pages(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="force the narrow classic-PDF fallback")
    args = parser.parse_args()
    pages = extract(args.pdf, args.offline)
    if not any(p.strip() for p in pages):
        parser.error("no readable PDF text; try OCR or visually inspect the PDF")
    args.output.write_text("\n".join(f"\n=== PDF page {i} ===\n{p.strip()}\n"
                                     for i, p in enumerate(pages, 1)), encoding="utf-8")
    print(f"Extracted {len(pages)} pages to {args.output}")


if __name__ == "__main__":
    main()
