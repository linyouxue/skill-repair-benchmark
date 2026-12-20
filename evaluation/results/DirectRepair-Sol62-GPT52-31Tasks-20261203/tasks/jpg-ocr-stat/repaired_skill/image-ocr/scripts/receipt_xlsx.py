#!/usr/bin/env python3
"""Read printed receipts locally; save and verify the requested three-column XLSX."""
import argparse
import calendar
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from PIL import Image, ImageOps
from openpyxl import Workbook, load_workbook

HEADERS = ('filename', 'date', 'total_amount')
EXTENSIONS = {'.jpg', '.jpeg', '.jfif', '.png', '.webp', '.tif', '.tiff', '.bmp', '.gif'}
YEAR = r'(?:19\d{2}|20\d{2}|\d{2})'
SEP = r'\s*[-/.]\s*'
YMD = re.compile(rf'(?<![\w/.-])(19\d{{2}}|20\d{{2}}){SEP}(\d{{1,2}}){SEP}(\d{{1,2}})(?![\d/.-])')
DMY = re.compile(rf'(?<![\w/.-])(\d{{1,2}}){SEP}(\d{{1,2}}){SEP}({YEAR})(?![\d/.-])')
MONTHS = {m.upper(): n for names in (calendar.month_name, calendar.month_abbr)
          for n, m in enumerate(names) if m} | {'SEPT': 9}
MON = r'(?:' + '|'.join(sorted(MONTHS, key=len, reverse=True)) + ')'
DMON = re.compile(rf'\b(\d{{1,2}})(?:ST|ND|RD|TH)?[ ./-]*({MON})[ .,/\'-]*({YEAR})\b')
MOND = re.compile(rf'\b({MON})[ ./-]*(\d{{1,2}})(?:ST|ND|RD|TH)?[ ,./\'-]+({YEAR})\b')
DATE_LABEL = re.compile(r'\b(?:DATE|TARIKH)\b')
TIME = re.compile(r'\b\d{1,2}:\d{2}\b')
DATE_EXCLUDE = re.compile(r'\b(?:EXPIR\w*|VALID (?:UNTIL|THRU)|DUE DATE|REGISTRATION DATE)\b')

# Labels are classified before numeric parsing. Full words and anchored labels
# keep item headers, quantities, savings and tax-only lines out of the results.
EXCLUDE = re.compile(r'\b(?:SUB[\s-]*TOTAL|DISCOUNT\w*|SAVINGS?|CHANGE|CASH|QTY|QUANTITY|'
                     r'TOTAL\s+(?:ITEM\w*|TE?M\w*|NO\b|POINTS|UNITS)|(?:EXCL|EXCLUD)\w*)\b')
TAX = re.compile(r'\b(?:GST|SST|TAX)\b')
INCL_TAX = re.compile(r'\b(?:INCL\w*\.?|AFTER\s+ADJ\w*\.?)[^\d]*\b(?:GST|SST|TAX)\b')
SUMMARY = re.compile(r'\b(?:(?:GST|SST|TAX|[CG]ST)\s+)?SUM[MNH]\w*\s*(?:AMOUNT\b|$)')
PREFIX = r'^[^\w]*(?:[\w]{1,3}\s+){0,3}?'  # tolerate short scan artifacts before the label
LABELS = [(score, re.compile(PREFIX + p)) for score, p in (
    (100, r'GRAND\s*TOTAL\b'),
    (93, r'TOTAL\s*:?\s*\(?RM(?![A-Z])\)?'),
    (88, r'TOTAL\s*(?:AMOUNT|AMT)\b(?:\s+ROUNDED\b)?'),
    (86, r'(?:TOTAL\s+(?:DUE|PAYABLE|ROUNDED|AFTER\s+(?:ROUNDING|ADJ\w*))|'
         r'(?:AMOUNT|BALANCE)\s+DUE|NETT?\s+TOTAL|ROUNDED\s+TOTAL)\b'),
    (80, r'TOTAL\b'),
    (68, r'AMOUNT\b'),
)]
MONEY = re.compile(r'(?<![\d.,/])[-−]?(?:[0-9O]{1,3}(?:,\s*[0-9O]{3})+|[0-9O]+)'
                   r'\s*[.,:]\s*[0-9O]{2}(?![\d.,/%:])')
LOOSE_CENTS = re.compile(r'(?<![\d.,/])([-−]?\d+)\s+(\d{2})(?![\d.,/%:])[^\w]*$')
INTEGER = re.compile(r'[-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d)?')
NEXT_NUMBER = re.compile(r'(?<![\d.,])[-−]?(?:\d{1,3}(?:,\s*\d{3})+|\d+)'
                         r'(?:\s*[.,]\s*\d{1,2})?(?![\d.,])')
NUMERIC_ROW = re.compile(r'(?:[^\w%]|\d|RM\b|MYR\b|USD\b|EUR\b)+')


@dataclass(frozen=True)
class Hit:
    value: str
    score: int
    text: str
    mode: str


def clean_line(line):
    return ' '.join(unicodedata.normalize('NFKC', line).upper().split())


def date_hits(lines, mode, month_first=False):
    for i, line in enumerate(lines):
        if DATE_EXCLUDE.search(line):
            continue
        if re.match(r'^\W*(?:TEL|FAX|PHONE|INV(?:OICE)?\s*(?:NO\b|#))', line) and not DATE_LABEL.search(line):
            continue
        for fmt, pattern in [('ymd', YMD), ('dmy', DMY), ('dmon', DMON), ('mond', MOND)]:
            for m in pattern.finditer(line):
                a, b, c = m.groups()
                if fmt == 'ymd':
                    y, month, day = int(a), int(b), int(c)
                elif fmt == 'dmy':
                    day, month, y = int(a), int(b), int(c)
                    if (month_first and day <= 12) or (month > 12 and day <= 12):
                        day, month = month, day
                elif fmt == 'dmon':
                    day, month, y = int(a), MONTHS[b], int(c)
                else:
                    month, day, y = MONTHS[a], int(b), int(c)
                if y < 100:
                    y += 2000 if y < 70 else 1900
                try:
                    value = date(y, month, day).isoformat()
                except ValueError:
                    continue
                score = 45 + (4 if len(c) == 4 or fmt == 'ymd' else 0)
                if DATE_LABEL.search(line[:m.start()]):
                    score += 21
                elif i and DATE_LABEL.search(lines[i - 1]) and not re.search(r'\d', lines[i - 1]):
                    score += 14
                if TIME.search(line[m.end():]):
                    score += 8
                if re.search(r'\b(?:PRINT(?:ED)?|CLOSED|REPRINT)\b', line[:m.start()]):
                    score -= 12
                yield Hit(value, score, line, mode)


def amount_value(s):
    s = re.sub(r'\s+', '', s.replace('O', '0').replace('−', '-'))
    if (m := re.fullmatch(r'(.+)[.,:](\d{1,2})', s)):
        s = m[1].replace(',', '') + '.' + m[2]
    else:
        s = s.replace(',', '')
    return f'{Decimal(s):.2f}'


def money(text, allow_integer=False):
    matches = [m for m in MONEY.finditer(text) if any(c.isdigit() for c in m[0])]
    if matches:
        token = matches[-1][0]
        return amount_value(token), (0 if re.fullmatch(r'-?[0-9,]+\.\d{2}', token) else 4)
    m = LOOSE_CENTS.search(text)
    if m:
        return amount_value('.'.join(m.groups())), 9
    rest = re.sub(r'\b(?:RM|MYR|USD|EUR)\b|[$€£():=|]', ' ', text).strip()
    if allow_integer and INTEGER.fullmatch(rest) and len(rest.replace(',', '')) <= 12:
        return amount_value(rest), 22
    return None


def total_hits(lines, mode):
    in_summary = False
    for i, line in enumerate(lines):
        if SUMMARY.search(line) or TAX.search(line) and 'SUMMARY' in line:
            in_summary = True
            continue
        if EXCLUDE.search(line) or re.search(r'\b(?:DESCRIPTION|QTY|PRICE|ITEMS?|CODE)\b', line):
            continue
        taxed = bool(TAX.search(line))
        if taxed and not INCL_TAX.search(line):
            continue
        for score, pattern in LABELS:
            match = pattern.search(line)
            if match:
                break
        else:
            continue
        # Keep tax-inclusive totals as weak evidence only (some receipts have no
        # standalone total); never treat a tax-summary total as the transaction.
        if in_summary and (score <= 80 or len(list(MONEY.finditer(line))) > 1):
            continue
        if taxed:
            score -= 4 if re.search(r'\b(?:AFTER|ROUNDED)\b', line) else 13
        tail = line[match.end():]
        if re.search(r'\b(?:INCL\w*|GROSS|SALES)\b', tail) and not taxed:
            score -= 4
        # Counts, table headers, and advertising text cannot borrow a following price.
        amount = money(tail, allow_integer=True)
        context = line
        if amount is None and i + 1 < len(lines) and NUMERIC_ROW.fullmatch(lines[i + 1]):
            parts = list(NEXT_NUMBER.finditer(lines[i + 1]))
            if parts:
                token = parts[-1][0]
                amount = amount_value(token), (0 if MONEY.fullmatch(token) else 22)
            score -= 6
            context += ' ↵ ' + lines[i + 1]
        if amount:
            yield Hit(amount[0], score - amount[1], context, mode)


def corroboration(lines):
    # These are checks on labeled totals, never sources of a standalone total.
    result, cash, change = set(), None, None
    for line in lines:
        m = re.match(r'^\W*(PAYMENT|VISA|MASTERCARD|CASH\b(?:\s+(?:TENDERED|RECEIVED))?|'
                     r'(?:CASH\s+)?CHANGE\b(?:\s+(?:DUE|AMT))?)\s*', line)
        if not m:
            continue
        amount = money(line[m.end():])
        if amount is None:
            continue
        value = abs(Decimal(amount[0]))
        if 'CHANGE' in m[1]:
            change = value
        elif m[1].startswith('CASH'):
            cash = value
        else:
            result.add(f'{value:.2f}')
    if cash is not None and change is not None and cash >= change:
        result.add(f'{cash - change:.2f}')
    return result


def rank(hits, checks=None):
    checks = checks or {}
    grouped = defaultdict(dict)
    for h in hits:
        by_mode = grouped[h.value]
        if h.mode not in by_mode or by_mode[h.mode].score < h.score:
            by_mode[h.mode] = h
    ranking = []
    for value, modes in grouped.items():
        supporting = sorted(modes.values(), key=lambda h: h.score, reverse=True)
        base = supporting[0].score
        agreement = sum(5 if h.score >= base - 10 else 2 for h in supporting[1:])
        payment_checks = len(checks.get(value, ()))
        score = base + agreement + min(21, 7 * payment_checks)
        ranking.append({'value': value, 'score': score, 'payment_checks': payment_checks,
                        'evidence': [asdict(h) for h in supporting]})
    return sorted(ranking, key=lambda x: -x['score'])


def recognize(im, psm, lang, timeout):
    buff = BytesIO()
    im.save(buff, format='PNG', compress_level=1)
    env = {**os.environ, 'OMP_THREAD_LIMIT': '1'}
    proc = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', lang, '--psm', str(psm)],
                          input=buff.getvalue(), capture_output=True, timeout=timeout, env=env, check=True)
    return [clean_line(line) for line in proc.stdout.decode('utf-8', errors='replace').splitlines() if line.strip()]


def scaled(im, factor):
    factor = min(factor, 1550 / im.width, 3600 / im.height)
    return im.resize((max(1, round(im.width * factor)), max(1, round(im.height * factor))),
                     Image.Resampling.BICUBIC) if abs(factor - 1) > 0.05 else im


@dataclass
class Receipt:
    path: Path
    dates: list = field(default_factory=list)
    totals: list = field(default_factory=list)
    checks: dict = field(default_factory=lambda: defaultdict(set))
    errors: list = field(default_factory=list)
    unreadable: bool = False

    def scan(self, args, retry):
        if self.unreadable:
            return
        try:
            with Image.open(self.path) as source:
                gray = ImageOps.autocontrast(ImageOps.exif_transpose(source).convert('L'))
        except (OSError, ValueError, Image.DecompressionBombError) as err:
            self.unreadable = True
            self.errors.append(str(err))
            return
        passes = [('column', 1, 4), ('enhanced', 2, 6)] if retry else [('block', 1, 6)]
        for mode, factor, psm in passes:
            try:
                lines = recognize(scaled(gray, factor), psm, args.lang, args.timeout)
            except (OSError, subprocess.SubprocessError) as err:
                self.errors.append(f'{mode}: {err}')
                continue
            self.dates.extend(date_hits(lines, mode, args.date_order == 'mdy'))
            self.totals.extend(total_hits(lines, mode))
            for value in corroboration(lines):
                self.checks[value].add(mode)

    def report(self):
        return {'filename': self.path.name, 'date': rank(self.dates),
                'total_amount': rank(self.totals, self.checks), 'errors': self.errors}


def validate_override(field, value):
    if value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f'{field} override must be text or null')
    if field == 'date' and date.fromisoformat(value).isoformat() == value:
        return
    if field == 'total_amount' and re.fullmatch(r'-?\d+\.\d{2}', value):
        return
    raise ValueError(f'Invalid {field} override: {value!r}')


def pick(candidates):
    if not candidates or len(candidates) > 1 and candidates[0]['score'] == candidates[1]['score']:
        return None
    return candidates[0]['value']


def resolve(report, overrides):
    rows = [HEADERS]
    for entry in report:
        name = entry['filename']
        row = tuple(overrides.get(name, {}).get(field, pick(entry[field])) for field in HEADERS[1:])
        rows.append((name, *row))
        entry['selected'] = dict(zip(HEADERS[1:], row))
        entry['review_fields'] = [field for field in HEADERS[1:] if field not in overrides.get(name, {}) and (
            pick(entry[field]) is None or
            len(entry[field]) >= 2 and entry[field][0]['score'] - entry[field][1]['score'] <= 18 or
            field == 'total_amount' and entry[field][0]['evidence'][0]['score'] < 73)]
    return rows


def save_and_verify(output, rows):
    output.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = 'results'
    for row in rows:
        ws.append(row)
        for cell in ws[ws.max_row]:
            if cell.value is not None:
                cell.data_type = 's'  # no Excel type coercion, even for formula-looking filenames
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix='.xlsx', delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        wb.save(staging)
        with_workbook = load_workbook(staging, read_only=True)
        try:
            if (with_workbook.sheetnames != ['results'] or
                list(with_workbook['results'].values) != rows):
                raise RuntimeError('XLSX read-back did not match the requested layout and values')
        finally:
            with_workbook.close()
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('images', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--review', type=Path, help='optional separate evidence JSON for verification')
    cli.add_argument('--from-review', type=Path, help='reuse saved candidates without running OCR again')
    cli.add_argument('--overrides', type=Path, help='optional image-verified corrections JSON keyed by filename')
    cli.add_argument('--date-order', choices=['dmy', 'mdy'], default='dmy', help='for ambiguous numeric dates')
    cli.add_argument('--lang', default='eng')
    cli.add_argument('--workers', type=int, default=min(4, os.cpu_count() or 1))
    cli.add_argument('--timeout', type=float, default=12, help='seconds per Tesseract process')
    args = cli.parse_args()
    if not args.images.is_dir():
        cli.error('Input directory is required')
    if not args.from_review and not shutil.which('tesseract'):
        cli.error('Tesseract executable is required for OCR')
    if args.timeout <= 0 or args.workers < 1:
        cli.error('Timeout and worker count must be positive')
    if args.output.suffix.lower() != '.xlsx' or args.review and args.review.resolve() == args.output.resolve():
        cli.error('Output must be an .xlsx and the review file must be separate')
    files = sorted((p for p in args.images.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS),
                   key=lambda p: p.name)
    if not files:
        cli.error(f'No supported receipt images in {args.images}')
    names = {p.name for p in files}
    if len(names) != len(files):
        cli.error('Duplicate basenames in input; cannot use unique filename keys')
    overrides = json.loads(args.overrides.read_text()) if args.overrides else {}
    for name, changes in overrides.items():
        if name not in names or not isinstance(changes, dict) or set(changes) - set(HEADERS[1:]):
            cli.error(f'Invalid override key or fields: {name}')
        for field, value in changes.items():
            validate_override(field, value)

    receipts = [Receipt(p) for p in files]

    def collect(retry):
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda receipt: receipt.scan(args, retry), receipts))
        return [r.report() for r in receipts]

    def publish(report):
        rows = resolve(report, overrides)
        save_and_verify(args.output, rows)
        if args.review:
            args.review.parent.mkdir(parents=True, exist_ok=True)
            args.review.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        return rows

    if args.from_review:
        report = json.loads(args.from_review.read_text())
        if [r['filename'] for r in report] != [p.name for p in files]:
            cli.error('Saved candidate filenames do not match the sorted input images')
    else:
        if args.lang:
            languages = subprocess.run(['tesseract', '--list-langs'], capture_output=True,
                                       text=True, timeout=args.timeout, check=True).stdout.splitlines()[1:]
            if set(args.lang.split('+')) - set(languages):
                cli.error(f'OCR language not installed: {args.lang}')
        publish(collect(False))
        print(f'First pass: saved {len(files)} rows to {args.output}. Checking alternate readings.', flush=True)
        report = collect(True)
    rows = publish(report)
    print(f'Final: verified {len(files)} rows in {args.output}; '
          f'{sum(r[1] is None for r in rows[1:])} blank dates, '
          f'{sum(r[2] is None for r in rows[1:])} blank totals.', flush=True)
    for entry in report:
        if entry['review_fields'] or entry['errors']:
            print(f'Review {entry["filename"]}: {", ".join(entry["review_fields"] + entry["errors"])}', file=sys.stderr)


if __name__ == '__main__':
    main()
