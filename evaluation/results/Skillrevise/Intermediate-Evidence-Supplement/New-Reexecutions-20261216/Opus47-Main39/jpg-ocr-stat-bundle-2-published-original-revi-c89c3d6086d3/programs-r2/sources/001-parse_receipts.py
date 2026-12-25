"""Parse OCR'd receipt text to extract date and total amount, then write XLSX."""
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
    (re.compile(r"\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{2})\b"), "dmy2"),
    (re.compile(r"\b(\d{4})[/\-\.](\d{1,2})[/\-\.](\d{1,2})\b"), "ymd"),
]


def ocr_crop(path: Path) -> str:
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
    s = raw.strip().strip(":").strip()
    s = re.sub(r"(?i)^(rm|myr)\s*", "", s)
    s = re.sub(r"(?i)\s*(rm|myr)$", "", s)
    s = s.replace("O", "0").replace("o", "0")

    s2 = re.sub(r"(\d)\s+\.\s*(\d)", r"\1.\2", s)
    s2 = re.sub(r"(\d)\.\s+(\d)", r"\1.\2", s2)
    s2 = re.sub(r"(\d)\s+(\d{2})(?!\d)", r"\1.\2", s2)

    m = re.search(r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)", s2)
    if m:
        try:
            return f"{float(m.group(1).replace(',', '')):.2f}"
        except ValueError:
            pass

    m = re.search(r"(\d+\.\d{1,2})(?!\d)", s2)
    if m:
        try:
            return f"{float(m.group(1)):.2f}"
        except ValueError:
            pass

    m = re.search(r"(\d+),(\d{2})(?!\d)", s2)
    if m:
        try:
            return f"{float(m.group(1) + '.' + m.group(2)):.2f}"
        except ValueError:
            pass
    return None


def find_total_keyword(line_up: str):
    """Return (priority_tier, position) of earliest total keyword in the line, or None."""
    best = None
    for i, kws in enumerate(PRIORITY_KEYWORDS):
        for kw in kws:
            pos = line_up.find(kw)
            if pos >= 0:
                if best is None or i < best[0]:
                    best = (i, pos, kw)
    return best


def is_line_excluded(line_up: str, total_kw_pos: int):
    """A line is excluded if an exclusion keyword appears at/before the total keyword
    (i.e. forms part of the label). Exclusions appearing after (as a qualifier) are ignored."""
    for ex in EXCLUSION_KEYWORDS:
        pos = line_up.find(ex)
        if pos < 0:
            continue
        # SUBTOTAL / SUB TOTAL embed TOTAL at pos+3/+4 -> treat as subtotal
        if ex in ("SUBTOTAL", "SUB TOTAL"):
            return True
        # For TAX/GST/SST/DISCOUNT/CHANGE/CASH TENDERED: exclude only if before total kw
        if pos <= total_kw_pos:
            return True
    return False


def truncate_at_gst_summary(text: str) -> str:
    """Cut text at the start of a GST SUMMARY section to avoid matching
    summary-row "Total" or column header "Amount"."""
    pattern = re.compile(r"GST\s*SUM", re.IGNORECASE)
    m = pattern.search(text)
    if m:
        return text[:m.start()]
    return text


def extract_total_from_text(text: str):
    text = truncate_at_gst_summary(text)
    lines = text.split("\n")
    buckets = {i: [] for i in range(len(PRIORITY_KEYWORDS))}
    for idx, line in enumerate(lines):
        up = re.sub(r"[-_]", " ", line.upper())
        kw = find_total_keyword(up)
        if kw is None:
            continue
        tier, pos, _ = kw
        if is_line_excluded(up, pos):
            continue
        after = line[pos:]
        amt = normalize_amount(after)
        if amt is None and idx + 1 < len(lines):
            nxt = lines[idx + 1]
            nums = re.findall(r"\d[\d,\.]*", nxt)
            if nums and len(nums) <= 2:
                amt = normalize_amount(nums[-1])
        if amt is not None:
            buckets[tier].append(amt)
    for i in range(len(PRIORITY_KEYWORDS)):
        if not buckets[i]:
            continue
        candidates = buckets[i]
        if len(set(candidates)) == 1:
            return candidates[0]
        # Tiebreak: prefer the candidate that appears most often as a decimal
        # amount anywhere in the (truncated) text.
        all_decimals = re.findall(r"\d+\.\d{2}", text)
        best = max(candidates, key=lambda a: (all_decimals.count(a), candidates[::-1].index(a) * -1))
        return best
    return None


def extract_date_from_text(text: str):
    for pattern, kind in DATE_PATTERNS:
        for m in pattern.finditer(text):
            a, b, c = m.groups()
            try:
                if kind == "dmy":
                    d, mo, y = int(a), int(b), int(c)
                elif kind == "dmy2":
                    d, mo, y = int(a), int(b), int(c)
                    y += 2000 if y < 70 else 1900
                else:
                    y, mo, d = int(a), int(b), int(c)
                dt = datetime(y, mo, d)
                if 2000 <= dt.year <= 2099:
                    return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
    # Fallback: look for a YYYYMMDD or YYMMDD block embedded in a long invoice
    # number such as "2018021951320026157".
    for m in re.finditer(r"\b(20\d{2})(\d{2})(\d{2})\d{4,}\b", text):
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_receipt(stem: str):
    primary = (CACHE_DIR / f"{stem}.txt").read_text()
    date = extract_date_from_text(primary)
    total = extract_total_from_text(primary)

    if total is None or date is None:
        secondary = ocr_crop(IMG_DIR / f"{stem}.jpg")
        if total is None:
            total = extract_total_from_text(secondary)
        if date is None:
            date = extract_date_from_text(secondary)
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
