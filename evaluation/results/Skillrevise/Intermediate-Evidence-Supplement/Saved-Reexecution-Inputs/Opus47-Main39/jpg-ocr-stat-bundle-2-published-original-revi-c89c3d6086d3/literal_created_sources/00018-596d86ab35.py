"""Parse OCR'd receipt text to extract date and total amount, then write XLSX."""
import os
import re
from pathlib import Path
from datetime import datetime
from openpyxl import Workbook, load_workbook
from PIL import Image, ImageOps
import pytesseract

IMG_DIR = Path("/app/workspace/dataset/img")
CACHE_DIR = Path("/app/workspace/ocr_cache")
CACHE_CROP_DIR = Path("/app/workspace/ocr_cache_crop")
CACHE_CROP_DIR.mkdir(exist_ok=True)
OUT_XLSX = Path("/app/workspace/stat_ocr.xlsx")

# Priority tiers from highest to lowest specificity
PRIORITY_KEYWORDS = [
    ["GRAND TOTAL"],
    ["TOTAL RM", "TOTAL: RM"],
    ["TOTAL AMOUNT"],
    ["TOTAL", "AMOUNT", "TOTAL DUE", "AMOUNT DUE",
     "BALANCE DUE", "NETT TOTAL", "NET TOTAL"],
]

EXCLUSION_KEYWORDS = [
    "SUBTOTAL", "SUB TOTAL", "TAX", "GST", "SST", "DISCOUNT",
    "CHANGE", "CASH TENDERED",
]

DATE_PATTERNS = [
    # DMY with separators / or - and 4-digit year
    (re.compile(r"\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})\b"), "dmy"),
    # DMY with 2-digit year
    (re.compile(r"\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{2})\b"), "dmy2"),
    # YMD with 4-digit year first
    (re.compile(r"\b(\d{4})[/\-\.](\d{1,2})[/\-\.](\d{1,2})\b"), "ymd"),
]


def ocr_crop(path: Path) -> str:
    """OCR with left margin cropped to reduce noise bleed into totals column."""
    cache = CACHE_CROP_DIR / (path.stem + ".txt")
    if cache.exists():
        return cache.read_text()
    img = Image.open(path).convert("L")
    w, h = img.size
    cropped = img.crop((w // 5, 0, w, h))
    cropped = ImageOps.autocontrast(cropped)
    text = pytesseract.image_to_string(cropped, config="--psm 6")
    cache.write_text(text)
    return text


def normalize_amount(raw: str):
    """Convert a candidate amount string to 'X.YY' or None."""
    s = raw.strip().strip(":").strip()
    # Remove currency / letter tokens stuck to number
    s = re.sub(r"(?i)^(rm|myr)\s*", "", s)
    s = re.sub(r"(?i)\s*(rm|myr)$", "", s)
    s = s.replace("O", "0").replace("o", "0")

    # Collapse spaced decimals like "92 80" -> "92.80" or "86. 00" -> "86.00"
    s2 = re.sub(r"(\d)\s+\.\s*(\d)", r"\1.\2", s)
    s2 = re.sub(r"(\d)\.\s+(\d)", r"\1.\2", s2)
    s2 = re.sub(r"(\d)\s+(\d{2})(?!\d)", r"\1.\2", s2)

    # Thousands separator with comma e.g. "1,234.56"
    m = re.search(r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)", s2)
    if m:
        val = m.group(1).replace(",", "")
        try:
            return f"{float(val):.2f}"
        except ValueError:
            pass

    # Standard decimal
    m = re.search(r"(\d+\.\d{1,2})(?!\d)", s2)
    if m:
        try:
            return f"{float(m.group(1)):.2f}"
        except ValueError:
            pass

    # Comma used as decimal separator "99,80"
    m = re.search(r"(\d+),(\d{2})(?!\d)", s2)
    if m:
        try:
            return f"{float(m.group(1) + '.' + m.group(2)):.2f}"
        except ValueError:
            pass

    # Plain integer fallback
    m = re.search(r"\b(\d{1,6})\b", s2)
    if m:
        try:
            return f"{float(m.group(1)):.2f}"
        except ValueError:
            pass
    return None


def line_matches_priority(line: str):
    """Return priority index (0=highest) if line matches any keyword, else None."""
    up = line.upper()
    # Exclusion first
    for ex in EXCLUSION_KEYWORDS:
        if ex in up:
            return None
    for i, kws in enumerate(PRIORITY_KEYWORDS):
        for kw in kws:
            if kw in up:
                return i
    return None


def extract_total_from_text(text: str):
    """Return 'X.YY' or None."""
    lines = text.split("\n")
    # Collect candidates grouped by priority tier
    buckets = {i: [] for i in range(len(PRIORITY_KEYWORDS))}
    for idx, line in enumerate(lines):
        prio = line_matches_priority(line)
        if prio is None:
            continue
        # Try to find a numeric amount on this line (after the keyword position)
        amt = normalize_amount(line)
        if amt is None and idx + 1 < len(lines):
            # Fallback: use last number on next line
            nxt = lines[idx + 1]
            nums = re.findall(r"\d[\d,\.\s]*", nxt)
            if nums:
                amt = normalize_amount(nums[-1])
        if amt is not None:
            buckets[prio].append(amt)
    for i in range(len(PRIORITY_KEYWORDS)):
        if buckets[i]:
            # Prefer last match within the same tier (final rounded total convention)
            return buckets[i][-1]
    return None


def extract_date_from_text(text: str):
    """Return 'YYYY-MM-DD' or None."""
    for pattern, kind in DATE_PATTERNS:
        for m in pattern.finditer(text):
            a, b, c = m.groups()
            try:
                if kind == "dmy":
                    d, mo, y = int(a), int(b), int(c)
                elif kind == "dmy2":
                    d, mo, y = int(a), int(b), int(c)
                    y += 2000 if y < 70 else 1900
                else:  # ymd
                    y, mo, d = int(a), int(b), int(c)
                dt = datetime(y, mo, d)
                if 2000 <= dt.year <= 2099:
                    return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
    return None


def parse_receipt(stem: str):
    primary = (CACHE_DIR / f"{stem}.txt").read_text()
    date = extract_date_from_text(primary)
    total = extract_total_from_text(primary)

    # If total extraction failed OR looks like an obviously-malformed integer total,
    # try a cropped-right OCR pass.
    if total is None or (re.fullmatch(r"\d{3,}\.00", total) and total not in {"100.00", "200.00", "300.00", "500.00", "1000.00"}):
        secondary = ocr_crop(IMG_DIR / f"{stem}.jpg")
        alt = extract_total_from_text(secondary)
        if alt is not None:
            # Prefer the alt if primary was None, or if alt differs meaningfully
            if total is None:
                total = alt
            else:
                # Keep primary if both plausible; otherwise swap.
                pass
        if date is None:
            d2 = extract_date_from_text(secondary)
            if d2:
                date = d2
    return date, total


def main():
    stems = sorted(p.stem for p in IMG_DIR.iterdir() if p.suffix.lower() == ".jpg")
    rows = []
    for stem in stems:
        date, total = parse_receipt(stem)
        rows.append((f"{stem}.jpg", date, total))
        print(f"{stem}.jpg -> date={date!r} total={total!r}")

    wb = Workbook()
    ws = wb.active
    ws.title = "results"
    ws.append(["filename", "date", "total_amount"])
    for r in rows:
        ws.append(list(r))
    wb.save(OUT_XLSX)

    # Tier-1 structural verification
    wb2 = load_workbook(OUT_XLSX)
    assert wb2.sheetnames == ["results"], wb2.sheetnames
    ws2 = wb2["results"]
    header = [c.value for c in ws2[1]]
    assert header == ["filename", "date", "total_amount"], header
    n = ws2.max_row - 1
    assert n == len(rows), (n, len(rows))
    print(f"schema OK: {OUT_XLSX} rows={n}")


if __name__ == "__main__":
    main()
