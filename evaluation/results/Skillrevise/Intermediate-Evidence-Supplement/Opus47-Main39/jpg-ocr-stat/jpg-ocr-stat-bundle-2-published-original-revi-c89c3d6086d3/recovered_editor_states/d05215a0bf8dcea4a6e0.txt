"""OCR all receipt images and cache raw text for later parsing."""
import os
from pathlib import Path
from PIL import Image, ImageOps
import pytesseract

IMG_DIR = Path("/app/workspace/dataset/img")
CACHE_DIR = Path("/app/workspace/ocr_cache")
CACHE_DIR.mkdir(exist_ok=True)


def ocr_image(path: Path) -> str:
    img = Image.open(path)
    # Grayscale + autocontrast improves OCR
    g = ImageOps.autocontrast(img.convert("L"))
    return pytesseract.image_to_string(g, config="--psm 6")


def main():
    files = sorted(p for p in IMG_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    for p in files:
        cache_file = CACHE_DIR / (p.stem + ".txt")
        if cache_file.exists() and cache_file.stat().st_size > 0:
            print(f"skip {p.name}")
            continue
        try:
            text = ocr_image(p)
        except Exception as e:
            print(f"FAIL {p.name}: {e}")
            text = ""
        cache_file.write_text(text)
        print(f"done {p.name} ({len(text)} chars)")


if __name__ == "__main__":
    main()
