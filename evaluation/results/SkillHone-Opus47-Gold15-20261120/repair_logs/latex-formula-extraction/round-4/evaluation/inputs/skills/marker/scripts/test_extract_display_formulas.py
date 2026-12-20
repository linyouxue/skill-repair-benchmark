"""Tests for extract_display_formulas. Run: python3 -m pytest skills/marker/scripts -q"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from extract_display_formulas import (  # noqa: E402
    build_report,
    canonical_formula,
    delimiter_problems,
    split_display_formulas,
    write_formula_file,
)

SAMPLE = r"""
# Title

Inline math $a+b$ is not a displayed formula.

$$
\frac{d^2 x_i}{dt^2} = -\omega_0^2 x_i ,
$$

\[
a+b
\]

$$
\rho_c(\tau) = \rho_1(\tau)\,\rho_2(\tau+\delta T) . \tag{2}
$$

$$
H = \frac{\hbar}{2}\,\Omega^{(i)}\,\sigma_x^{(i)}
$$

$$
x = 1
$$
"""


def test_split_finds_only_double_dollar_blocks():
    bodies = split_display_formulas(SAMPLE)
    assert len(bodies) == 4
    assert all("a+b" not in b or b != "a+b" for b in bodies)
    assert bodies[0].startswith(r"\frac{d^2 x_i}{dt^2}")


def test_multiline_block_is_collapsed():
    bodies = split_display_formulas(SAMPLE)
    assert "\n" not in bodies[2]
    assert bodies[2] == r"H = \frac{\hbar}{2}\,\Omega^{(i)}\,\sigma_x^{(i)}"


def test_trailing_punctuation_and_tag_removed():
    assert canonical_formula(r"a = b ,") == "a = b"
    assert canonical_formula(r"a = b.") == "a = b"
    assert canonical_formula(r"a = b . \tag{2}") == "a = b"
    assert canonical_formula(r"a = b \tag*{7}") == "a = b"
    assert canonical_formula(r"a = b \quad (12)") == "a = b"


def test_semicolon_and_colon_removed_only_at_end():
    assert canonical_formula(r"a: b; c") == "a: b; c"
    assert canonical_formula(r"a: b;") == "a: b"


def test_bracket_imbalance_reported():
    report = build_report("$$\n{(a+b\n$$\n$$\n\\left( x \\right)\n$$")
    assert 0 in report["structural_problems"]
    assert 1 not in report["structural_problems"]


def test_left_right_mismatch_reported():
    report = build_report("$$\\left( x $$")
    assert any("left" in p for p in report["structural_problems"][0])


def test_delimiter_mismatch_reported():
    problems = delimiter_problems(r"x=\left[a+\left(b\right)\right)")
    assert len(problems) == 1
    assert r"\left[" in problems[0] and r"\right)" in problems[0]


def test_matching_delimiters_are_clean():
    assert delimiter_problems(r"x=\left[a+\left(b\right)\right]") == []
    assert delimiter_problems(r"x=\left\{a\right\}+\left(b\right)") == []
    assert delimiter_problems(r"x=[a+b](c)") == []


def test_bare_bracket_mismatch_reported():
    problems = delimiter_problems(r"x=\exp[i\theta[u+v)]")
    assert len(problems) == 1
    assert "bare '['" in problems[0] and "closed by ')'" in problems[0]


def test_unmatched_bare_delimiters_reported():
    assert delimiter_problems(r"x=(a+b") == ["bare '(' at position 2 has no matching closing delimiter"]
    assert delimiter_problems(r"x=a+b)") == ["bare ')' at position 5 has no matching opening delimiter"]


def test_sizing_command_mismatch_reported():
    problems = delimiter_problems(r"x=\bigl( a \bigr]")
    assert len(problems) == 1
    assert "\\bigl(" in problems[0] and "\\bigr]" in problems[0]


def test_escaped_delimiters_are_not_bare_brackets():
    assert delimiter_problems(r"x=\{a+b\}") == []
    assert delimiter_problems(r"x=\(a+b\)") == []


def test_build_report_exposes_delimiter_mismatches():
    report = build_report(r"$$\left[a+\left(b\right)\right)$$")
    assert 0 in report["delimiter_problems"]
    assert len(report["delimiter_problems"][0]) == 1

    bare = build_report(r"$$[a+b)$$")
    assert 0 in bare["delimiter_problems"]
    assert any("bare '['" in problem for problem in bare["delimiter_problems"][0])


def test_duplicates_collapse_and_empty_markdown():
    report = build_report("$$ a=b $$\n$$ a=b $$\n$$ a = b $$")
    assert report["formulas"] == ["a=b", "a = b"]
    assert report["duplicates_removed"] == [1]
    empty = build_report("")
    assert empty["count"] == 0 and empty["formulas"] == []


def test_write_formula_file_two_blocks(tmp_path: Path):
    out = tmp_path / "f.md"
    write_formula_file(["a=b"], [r"a = b\!"], str(out))
    assert out.read_text().splitlines() == ["$$a=b$$", "", "$$a = b\\!$$"]


def test_write_formula_file_no_fixed(tmp_path: Path):
    out = tmp_path / "f.md"
    write_formula_file(["a=b", "c=d"], [], str(out))
    assert out.read_text() == "$$a=b$$\n$$c=d$$\n"
