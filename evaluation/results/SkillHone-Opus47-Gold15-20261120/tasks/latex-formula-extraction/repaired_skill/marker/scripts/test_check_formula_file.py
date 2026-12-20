"""Tests for check_formula_file. Run: python3 -m pytest skills/marker/scripts -q"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from check_formula_file import validate_formula_file  # noqa: E402

ORIGINAL_BRACKET = r"Q=\left(\alpha+\beta\right]"
FIXED_BRACKET = ORIGINAL_BRACKET.replace(r"\right]", r"\right)")

ORIGINAL_BARE = r"Z=\exp\left[i\theta[u+v)\right]"
FIXED_BARE = ORIGINAL_BARE.replace("[u+v)", "(u+v)")  # ordinary grouping -> parentheses
FIXED_BARE_OPENER = ORIGINAL_BARE.replace("[u+v)", "[u+v]")

ORIGINAL_SUM = r"G=\frac{1}{2}\left[1-\sum_{k=0}^{K}q_k\right]"
FIXED_SUM = ORIGINAL_SUM.replace("k=0", "k=1")


def _file(*formulas: str, fixed: tuple[str, ...] = ()) -> str:
    lines = [f"$${item}$$" for item in formulas]
    if fixed:
        lines.append("")
        lines.extend(f"$${item}$$" for item in fixed)
    return "\n".join(lines) + "\n"


def test_counts_originals_and_fixed_block():
    report = validate_formula_file(_file(ORIGINAL_BRACKET, ORIGINAL_SUM, fixed=(FIXED_BRACKET,)))
    assert report["original_count"] == 2
    assert report["fixed_count"] == 1
    assert report["total_count"] == 3
    assert report["errors"] == []
    assert report["fixed_copies"][0]["original_index"] == 0
    assert report["fixed_copies"][0]["changes_symbols"] is False


def test_delimiter_only_fixed_copy_is_accepted():
    report = validate_formula_file(_file(ORIGINAL_BRACKET, fixed=(FIXED_BRACKET,)))
    assert report["errors"] == []
    assert any("delimiter" in note for note in report["fixed_copies"][0]["notes"])


def test_bare_bracket_fixed_copy_is_accepted():
    report = validate_formula_file(_file(ORIGINAL_BARE, fixed=(FIXED_BARE,)))
    assert report["errors"] == []
    assert report["fixed_copies"][0]["changes_symbols"] is False


def test_both_delimiter_repair_sides_are_format_valid():
    report = validate_formula_file(_file(ORIGINAL_BARE, fixed=(FIXED_BARE_OPENER,)))
    assert report["errors"] == []
    assert report["fixed_copies"][0]["changes_symbols"] is False


def test_original_bare_bracket_mismatch_is_warned():
    report = validate_formula_file(_file(ORIGINAL_BARE))
    assert report["warnings"]
    assert any("bare" in warning for warning in report["warnings"])


def test_fixed_copy_that_still_mismatches_is_an_error():
    report = validate_formula_file(_file(ORIGINAL_BARE, fixed=(ORIGINAL_BARE + "\\)",)))
    assert report["errors"]


def test_semantic_fixed_copy_changing_digits_is_an_error():
    report = validate_formula_file(_file(ORIGINAL_SUM, fixed=(FIXED_SUM,)))
    assert report["fixed_copies"][0]["changes_symbols"] is True
    assert any("meaning" in error or "symbol" in error for error in report["errors"])


def test_unwrapped_line_is_a_formatting_error():
    report = validate_formula_file("$$a=b$$\nnot a formula\n")
    assert report["original_count"] == 1
    assert any("not a single" in error for error in report["errors"])


def test_duplicate_formula_is_an_error():
    report = validate_formula_file(_file("a=b", "a=b"))
    assert any("duplicate" in error for error in report["errors"])


def test_identical_fixed_copy_is_an_error():
    report = validate_formula_file(_file("a=b", fixed=("a=b",)))
    assert any("identical" in error for error in report["errors"])


def test_orphan_fixed_copy_is_an_error():
    report = validate_formula_file(_file("a=b", fixed=(r"\zeta=\xi^2+1",)))
    assert any("no matching original" in error for error in report["errors"])


def test_extra_block_is_an_error():
    report = validate_formula_file("$$a=b$$\n\n$$c=d$$\n\n$$e=f$$\n")
    assert report["extra_blocks"] == 1
    assert any("block" in error for error in report["errors"])


def test_multiple_blank_lines_between_blocks_is_an_error():
    report = validate_formula_file("$$a=b$$\n\n\n$$a = b\\!$$\n")
    assert any("blank lines" in error for error in report["errors"])


def test_empty_file_is_valid_but_empty():
    report = validate_formula_file("")
    assert report["original_count"] == 0 and report["errors"] == []
