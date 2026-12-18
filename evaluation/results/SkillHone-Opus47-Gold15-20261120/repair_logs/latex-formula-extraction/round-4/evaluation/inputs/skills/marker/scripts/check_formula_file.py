"""Validate a finished ``$$...$$`` formula file, with emphasis on fixed-copy discipline.

The common failure mode for formula-extraction tasks is not transcription, it is the
"fixed" block: agents append a corrected copy for a formula whose *physics* looks wrong.
That changes the formula's meaning and usually breaks the expected formula count. This
checker reports the counts, the formatting, and — for every fixed copy — which original it
matches and whether the diff touches only delimiters/commands or also letters and digits.

Usage:
    python3 scripts/check_formula_file.py /root/latex_formula_extraction.md --report
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from extract_display_formulas import _balance_problems, delimiter_problems

FORMULA_LINE_RE = re.compile(r"^\$\$(?P<body>.+)\$\$$")
_COMMAND_RE = re.compile(r"\\[a-zA-Z]+")
_ALNUM_RE = re.compile(r"[^A-Za-z0-9]+")

# Two formula strings this different are not a corrected copy of one another.
_MIN_FIXED_SIMILARITY = 0.5


def _parse_blocks(text: str) -> tuple[list[list[dict]], list[str]]:
    """Split the file into blank-line-separated blocks of formula lines."""
    blocks: list[list[dict]] = []
    problems: list[str] = []
    current: list[dict] = []

    def close_block() -> None:
        nonlocal current
        if current:
            blocks.append(current)
            current = []

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            close_block()
            continue
        match = FORMULA_LINE_RE.match(line)
        if match is None or "$$" in match.group("body"):
            problems.append(
                f"line {lineno} is not a single '$$...$$' formula: {raw[:120]!r}"
            )
            continue
        current.append(
            {"line": lineno, "formula": match.group("body"), "block": len(blocks)}
        )
    close_block()
    return blocks, problems


def _skeleton(formula: str) -> str:
    """Formula with LaTeX commands and punctuation removed; letters/digits survive."""
    without_commands = _COMMAND_RE.sub("", formula)
    return _ALNUM_RE.sub("", without_commands)


def _changed_characters(left: str, right: str) -> str:
    """Characters that differ between two formulas (for a compact diff note)."""
    changed: set[str] = set()
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, left, right).get_opcodes():
        if tag == "equal":
            continue
        changed.update(left[i1:i2])
        changed.update(right[j1:j2])
    return "".join(sorted(char for char in changed if not char.isspace()))


def validate_formula_file(text: str) -> dict:
    """Return counts, formatting errors and fixed-copy diagnostics for a formula file."""
    blocks, errors = _parse_blocks(text)
    originals = blocks[0] if blocks else []
    fixed = blocks[1] if len(blocks) > 1 else []
    extra_blocks = max(0, len(blocks) - 2)

    report: dict = {
        "original_count": len(originals),
        "fixed_count": len(fixed),
        "total_count": sum(len(block) for block in blocks),
        "extra_blocks": extra_blocks,
        "errors": errors,
        "warnings": [],
        "duplicates": {},
        "structural_problems": {},
        "delimiter_problems": {},
        "fixed_copies": [],
        "originals": [item["formula"] for item in originals],
        "fixed": [item["formula"] for item in fixed],
    }

    if extra_blocks:
        report["errors"].append(
            f"{extra_blocks} extra formula block(s) after the fixed block; the file must be "
            "originals, one blank line, then fixed copies (or no blank line when there are none)"
        )

    raw_lines = text.splitlines()
    nonblank = [index for index, line in enumerate(raw_lines) if line.strip()]
    for before, after in zip(nonblank, nonblank[1:]):
        blank_run = after - before - 1
        if blank_run > 1:
            report["errors"].append(
                f"lines {before + 2}-{after} contain {blank_run} blank lines; use exactly one "
                "blank line between the originals and fixed blocks"
            )

    all_items = [item for block in blocks for item in block]
    seen: dict[str, list[str]] = {}
    for item in all_items:
        seen.setdefault(item["formula"], []).append(f"line {item['line']}")
    for formula, where in seen.items():
        if len(where) > 1:
            report["duplicates"][formula] = where
            report["errors"].append(f"duplicate formula on {', '.join(where)}: {formula[:120]}")

    for index, item in enumerate(all_items):
        formula = item["formula"]
        if item["block"] == 0:
            label = f"original {index + 1}"
        elif item["block"] == 1:
            label = f"fixed copy {index - len(originals) + 1}"
        else:
            label = f"extra-block formula {index + 1}"
        structural = _balance_problems(formula)
        if structural:
            report["structural_problems"][label] = structural
            report["errors"].extend(f"{label}: {problem}" for problem in structural)
        mismatches = delimiter_problems(formula)
        if mismatches:
            report["delimiter_problems"][label] = mismatches

    fixed_per_original: dict[int, int] = {}
    for fixed_index, item in enumerate(fixed, start=1):
        formula = item["formula"]
        scored = [
            (SequenceMatcher(None, original["formula"], formula).ratio(), index, original)
            for index, original in enumerate(originals)
        ]
        best_ratio, best_index, best = max(scored, default=(0.0, -1, None))
        if best is None or best_ratio < _MIN_FIXED_SIMILARITY:
            report["errors"].append(
                f"fixed copy {fixed_index} has no matching original (best similarity "
                f"{best_ratio:.2f}); a corrected copy must be a near-identical copy of one "
                "original formula"
            )
            report["fixed_copies"].append(
                {
                    "fixed_index": fixed_index,
                    "original_index": None,
                    "similarity": round(best_ratio, 3),
                    "changes_symbols": None,
                    "notes": ["no matching original"],
                }
            )
            continue

        fixed_per_original[best_index] = fixed_per_original.get(best_index, 0) + 1
        changes_symbols = _skeleton(formula) != _skeleton(best["formula"])
        changed = _changed_characters(best["formula"], formula)
        notes: list[str] = []
        if formula == best["formula"]:
            report["errors"].append(
                f"fixed copy {fixed_index} is identical to original {best_index + 1}; remove it"
            )
            notes.append("identical to the original")
        elif not changes_symbols:
            notes.append("differs only in delimiters/braces/commands (allowed syntax repair)")
        else:
            report["errors"].append(
                f"fixed copy {fixed_index} changes symbols/numbers relative to original "
                f"{best_index + 1} (changed characters: {changed or 'unknown'!r}); that is a "
                "meaning edit, not a display repair. Keep the original as printed; if your "
                "own transcription was wrong, correct that original line in place instead."
            )
            notes.append("changes letters/digits (meaning edit)")
        report["fixed_copies"].append(
            {
                "fixed_index": fixed_index,
                "original_index": best_index,
                "similarity": round(best_ratio, 3),
                "changes_symbols": changes_symbols,
                "changed_characters": changed,
                "notes": notes,
            }
        )

    for original_index, count in sorted(fixed_per_original.items()):
        if count > 1:
            report["errors"].append(
                f"original {original_index + 1} has {count} fixed copies; emit at most one"
            )

    for label, mismatches in report["delimiter_problems"].items():
        if label.startswith("fixed copy"):
            report["errors"].extend(f"{label}: {problem}" for problem in mismatches)
        else:
            report["warnings"].extend(
                f"{label}: {problem} (keep the original as printed; add one fixed copy with "
                "the delimiters paired if the page shows a typo rather than an intentional "
                "half-open interval)"
                for problem in mismatches
            )

    report["ok"] = not report["errors"]
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate a finished formula file and audit fixed copies."
    )
    parser.add_argument("formula_file", help="File containing one '$$...$$' formula per line.")
    parser.add_argument("--report", action="store_true", help="Print the full JSON report.")
    args = parser.parse_args()

    report = validate_formula_file(Path(args.formula_file).read_text(encoding="utf-8"))
    if args.report:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(
            f"originals: {report['original_count']}  fixed: {report['fixed_count']}  "
            f"total lines: {report['total_count']}"
        )
        for error in report["errors"]:
            print(f"ERROR: {error}", file=sys.stderr)
        for warning in report["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
