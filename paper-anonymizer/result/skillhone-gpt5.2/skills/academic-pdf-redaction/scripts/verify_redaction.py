"""Verification utilities for redacted PDFs.

Goals:
- Ensure the PDF is still readable and has the same page count.
- Ensure most text remains (avoid accidentally blanking pages).
- Detect obvious authorship leaks in extracted text (best-effort).
- Detect leaks in PDF *bytes* from metadata / named destinations / link URLs.

This is a *generic* leak checker: you must provide expected leak terms.

Usage:
  python verify_redaction.py --original in.pdf --redacted out.pdf --terms-file terms.txt

terms.txt: one term per line (e.g., author full name, affiliation, email domain, DOI string, venue name).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure we can import the local bootstrap when executed from any CWD.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _bootstrap_pymupdf import ensure_fitz_importable


def _load_terms(path: Path) -> list[str]:
    terms: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        terms.append(line)
    return terms


def _extract_all_text(pdf_path: Path) -> str:
    ensure_fitz_importable()
    import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    text = []
    for i in range(doc.page_count):
        text.append(doc.load_page(i).get_text("text") or "")
    doc.close()
    return "\n".join(text)


def _page_count(pdf_path: Path) -> int:
    ensure_fitz_importable()
    import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    n = doc.page_count
    doc.close()
    return n


def _text_len(pdf_path: Path) -> int:
    return len(_extract_all_text(pdf_path))


def _find_terms_in_text(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    found = []
    for t in terms:
        if t.lower() in low:
            found.append(t)
    return found


def _find_terms_in_bytes(data: bytes, terms: list[str]) -> list[str]:
    low = data.lower()
    found = []
    for t in terms:
        tb = t.encode("utf-8", errors="ignore").lower()
        if tb and tb in low:
            found.append(t)
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True, type=Path)
    ap.add_argument("--redacted", required=True, type=Path)
    ap.add_argument("--terms-file", required=True, type=Path)
    ap.add_argument("--min-retain", type=float, default=0.70, help="Minimum fraction of extracted text to retain")

    args = ap.parse_args()
    terms = _load_terms(args.terms_file)
    if not terms:
        raise SystemExit("No terms loaded; terms file is empty?")

    orig_pages = _page_count(args.original)
    red_pages = _page_count(args.redacted)
    if orig_pages != red_pages:
        raise SystemExit(f"FAIL: page count changed {orig_pages} -> {red_pages}")

    orig_len = _text_len(args.original)
    red_len = _text_len(args.redacted)

    if orig_len <= 0:
        raise SystemExit("FAIL: original has no extractable text (unexpected for this workflow)")

    ratio = red_len / orig_len
    print(f"Original text chars: {orig_len}")
    print(f"Redacted text chars: {red_len}")
    print(f"Retained ratio: {ratio:.1%}")

    if ratio < args.min_retain:
        raise SystemExit(f"FAIL: too much text removed; kept {ratio:.1%}")

    red_text = _extract_all_text(args.redacted)
    text_hits = _find_terms_in_text(red_text, terms)
    if text_hits:
        raise SystemExit("FAIL: leak terms present in extracted text: " + ", ".join(text_hits[:25]))

    b = args.redacted.read_bytes()
    byte_hits = _find_terms_in_bytes(b, terms)
    if byte_hits:
        raise SystemExit("FAIL: leak terms present in PDF bytes (metadata / links / names tree): " + ", ".join(byte_hits[:25]))

    print("OK: verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
