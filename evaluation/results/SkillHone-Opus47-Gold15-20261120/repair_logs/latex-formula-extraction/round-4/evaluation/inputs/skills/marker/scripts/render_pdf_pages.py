"""Render each PDF page to a PNG so displayed formulas can be read visually.

Uses pypdfium2 when available (fast, ships its own PDFium binary), otherwise falls back to
pdf2image + poppler. Rendering matters because text extraction linearizes two-column layouts
and mangles symbols, while a rendered page shows the formula exactly as printed.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def _render_pypdfium2(pdf_path: str, output_dir: Path, scale: float) -> list[Path]:
    import pypdfium2 as pdfium  # type: ignore

    saved: list[Path] = []
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        for i, page in enumerate(pdf, start=1):
            image = page.render(scale=scale).to_pil()
            path = output_dir / f"page_{i}.png"
            image.save(path)
            saved.append(path)
    finally:
        pdf.close()
    return saved


def _render_pdf2image(pdf_path: str, output_dir: Path, dpi: int) -> list[Path]:
    from pdf2image import convert_from_path  # type: ignore

    saved: list[Path] = []
    for i, image in enumerate(convert_from_path(pdf_path, dpi=dpi), start=1):
        path = output_dir / f"page_{i}.png"
        image.save(path)
        saved.append(path)
    return saved


def convert(pdf_path: str, output_dir: str, *, scale: float = 2.0, dpi: int = 200) -> list[Path]:
    """Render every page to ``<output_dir>/page_N.png`` and return the paths."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    try:
        saved = _render_pypdfium2(pdf_path, out, scale)
    except ImportError:
        try:
            saved = _render_pdf2image(pdf_path, out, dpi)
        except ImportError as exc:
            raise RuntimeError(
                "Need pypdfium2 (pip install pypdfium2) or pdf2image plus poppler to render pages"
            ) from exc

    for path in saved:
        print(f"Saved {path}")
    print(f"Converted {len(saved)} pages to PNG images")
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render a PDF's pages to PNG images.")
    parser.add_argument("pdf", help="Input PDF.")
    parser.add_argument("output_dir", help="Directory for page_N.png files.")
    parser.add_argument("--scale", type=float, default=2.0, help="pypdfium2 render scale (default 2.0).")
    parser.add_argument("--dpi", type=int, default=200, help="pdf2image DPI when pypdfium2 is unavailable.")
    args = parser.parse_args()
    convert(args.pdf, args.output_dir, scale=args.scale, dpi=args.dpi)
