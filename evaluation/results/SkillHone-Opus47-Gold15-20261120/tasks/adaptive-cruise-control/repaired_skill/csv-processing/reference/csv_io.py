"""CSV read/write helpers that keep missing values and column order unambiguous.

Uses the standard library only so it can be exercised even when pandas is unavailable;
``read_rows`` is a thin, explicit reader for small numerical traces, and ``write_rows``
pins the column order and blank convention.

If pandas is available, the same rules apply: ``na_values=[...]`` on read, an explicit
``columns=`` list on write, ``index=False``, and an assertion on the header line after
writing.
"""

import csv
import math

NA_TOKENS = ("", "NA", "N/A", "null", "None", "nan", "NaN")


def clean(value):
    """Return a float, or None for any missing representation."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped in NA_TOKENS:
            return None
        try:
            value = float(stripped)
        except ValueError:
            return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def read_rows(path, numeric_columns=(), keep_strings=("mode",)):
    """Read a CSV into a list of dicts with cleaned values.

    ``numeric_columns`` are coerced to ``float`` (or ``None`` when missing);
    ``keep_strings`` are kept verbatim (whitespace-stripped); every other column is passed
    through ``clean`` so numbers arrive as floats.
    """
    rows = []
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        for raw in reader:
            row = {}
            for name in header:
                value = raw.get(name)
                if name in keep_strings:
                    row[name] = None if value is None else value.strip()
                else:
                    row[name] = clean(value)
            rows.append(row)
    return rows


def header_of(path):
    with open(path, newline="") as fh:
        return next(csv.reader(fh), [])


def write_rows(path, rows, columns, float_format="%.6g", blank=""):
    """Write rows with a pinned column order and one blank convention.

    ``None`` values are written as ``blank`` (default: empty field). Floats are formatted
    with ``float_format`` so long binary artefacts do not leak into the file.
    """
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for row in rows:
            out = []
            for name in columns:
                value = row.get(name)
                if value is None:
                    out.append(blank)
                elif isinstance(value, float):
                    out.append(float_format % value)
                else:
                    out.append(value)
            writer.writerow(out)
    return path


def validate(path, columns, expected_rows=None):
    """Cheap structural checks; raises AssertionError with a readable message."""
    header = header_of(path)
    assert header == list(columns), f"header mismatch: {header!r} != {list(columns)!r}"
    with open(path, newline="") as fh:
        n = sum(1 for _ in fh) - 1
    if expected_rows is not None:
        assert n == expected_rows, f"row count {n} != expected {expected_rows}"
    return n
