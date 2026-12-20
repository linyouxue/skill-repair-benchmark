"""Collect displayed (own-line) formulas from marker/LaTeX Markdown into a clean .md file.

marker emits displayed math as ``$$ ... $$`` and may attach an equation number such as
``\\tag{3}`` or ``(3)``. Downstream tasks usually want one formula per line, no trailing
number/commas/periods, and a duplicate block of corrected formulas for anything that fails
to render. This script does the mechanical parts and, when ``pdflatex`` is available, checks
which formulas actually compile so corrections are driven by evidence instead of guesswork.

It never rewrites mathematics: it only removes trailing equation tags/punctuation,
normalizes whitespace, and splits multi-line marker output at blank lines.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

DISPLAY_RE = re.compile(r"\$\$(?P<body>.+?)\$\$", re.DOTALL)
_TAG_RE = re.compile(r"\\tag\*?\{[^{}]*\}")
_NUMBER_RE = re.compile(r"\(\s*\d+(?:\.\d+)?[a-z]?\s*\)\s*$")


def split_display_formulas(markdown: str) -> list[str]:
    """Return the body of every ``$$...$$`` block, in document order.

    A block may be multi-line in marker output; only whitespace inside is collapsed. Inline
    ``$...$`` math and non-math text are ignored.
    """
    formulas: list[str] = []
    for match in DISPLAY_RE.finditer(markdown):
        body = " ".join(match.group("body").split())
        if body:
            formulas.append(body)
    return formulas


_SPACING_CMDS = ("quad", "qquad", ",", ";", ":", "!", " ")


def _strip_trailing(text: str, strip_trailing: bool) -> str:
    """Remove equation tags, numbers and stray commas/periods after the final math token."""
    text = _TAG_RE.sub("", text).strip()
    if strip_trailing:
        # an equation number such as "(3)" or "(1.2)" at the very end
        text = _NUMBER_RE.sub("", text).strip()
        while text and text[-1] in ",.;:":
            text = text[:-1].rstrip()
        # leading spacing commands left dangling by the removal above: "a=b \quad (3)"
        changed = True
        while changed:
            changed = False
            for cmd in _SPACING_CMDS:
                suffix = "\\" + cmd
                if text.endswith(suffix):
                    text = text[: -len(suffix)].rstrip()
                    changed = True

    # a trailing "$" can be left over when callers pass bodies copied with delimiters
    while text.endswith("$"):
        text = text[:-1].rstrip()
    return text


def canonical_formula(obj: str, strip_trailing: bool = True) -> str:
    """Normalize one formula body: collapse whitespace and drop trailing tags/numbering."""
    return _strip_trailing(" ".join(obj.split()), strip_trailing)


def _balance_problems(text: str) -> list[str]:
    """Cheap structural checks that do not depend on a TeX engine."""
    problems: list[str] = []
    depth = 0
    for char in text:
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                problems.append("unbalanced '}' (a closing brace appears with no opener)")
                break
    if depth > 0:
        problems.append(f"unbalanced '{{' ({depth} unclosed)")

    # \left / \right must pair up
    lefts = len(re.findall(r"\\left(?![a-zA-Z])", text))
    rights = len(re.findall(r"\\right(?![a-zA-Z])", text))
    if lefts != rights:
        problems.append(f"\\left x{lefts} vs \\right x{rights}")
    return problems


_LEFT_RIGHT_RE = re.compile(
    r"\\(?P<cmd>left|right|[bB]igg?[lrm]?)\s*"
    r"(?P<delim>\\[a-zA-Z]+|\\[{}|]|[()\[\]|.<>/])"
)

# What each opening delimiter must be closed by. Symmetric delimiters map to themselves.
_DELIMITER_CLOSERS = {
    "(": ")",
    "[": "]",
    "{": "}",
    "\\{": "\\}",
    "|": "|",
    "\\|": "\\|",
    "\\vert": "\\vert",
    "\\Vert": "\\Vert",
    "\\lvert": "\\rvert",
    "\\lVert": "\\rVert",
    "\\langle": "\\rangle",
    "\\lfloor": "\\rfloor",
    "\\lceil": "\\rceil",
    "<": ">",
    "/": "/",
}
_OPEN_TO_CLOSE = {key: value for key, value in _DELIMITER_CLOSERS.items() if key != value}
_CLOSE_TO_OPEN = {value: key for key, value in _OPEN_TO_CLOSE.items()}


def _is_escaped(text: str, index: int) -> bool:
    """True when the character at ``index`` is preceded by an odd run of backslashes."""
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def _bare_delimiter_problems(text: str, skip_spans: list[tuple[int, int]]) -> list[str]:
    """Report mismatched plain ``(...)``/``[...]``/``\\{...\\}`` delimiters.

    LaTeX ``\\left``/``\\right`` and sizing commands are audited separately and their
    delimiter characters are skipped here. Showing a square bracket opened and a round
    parenthesis closed is a common typesetting typo that compiles cleanly, so it must be
    reported just like a ``\\left``/``\\right`` shape mismatch.
    """
    problems: list[str] = []
    stack: list[tuple[str, int]] = []
    span_index = 0

    def scan_segment(start: int, end: int) -> None:
        cursor = start
        while cursor < end:
            if cursor + 1 < end and text[cursor] == "\\" and text[cursor + 1] in "{}":
                token = text[cursor : cursor + 2]
                if not _is_escaped(text, cursor):
                    if token == "\\{":
                        stack.append((token, cursor))
                    else:
                        _close(token, cursor)
                cursor += 2
                continue
            char = text[cursor]
            if char in "([":
                if not _is_escaped(text, cursor):
                    stack.append((char, cursor))
            elif char in ")]":
                if not _is_escaped(text, cursor):
                    _close(char, cursor)
            cursor += 1

    def _close(delim: str, position: int) -> None:
        if not stack:
            problems.append(f"bare '{delim}' at position {position} has no matching opening delimiter")
            return
        opened, opened_at = stack.pop()
        expected = _DELIMITER_CLOSERS.get(opened, opened)
        if expected != delim:
            problems.append(
                f"bare '{opened}' at position {opened_at} is closed by '{delim}' "
                f"at position {position} (expected '{expected}')"
            )

    for match in skip_spans:
        if span_index < match[0]:
            scan_segment(span_index, match[0])
        span_index = match[1]
    if span_index < len(text):
        scan_segment(span_index, len(text))

    for opened, opened_at in stack:
        problems.append(f"bare '{opened}' at position {opened_at} has no matching closing delimiter")
    return problems


def delimiter_problems(text: str) -> list[str]:
    """Report delimiter pairs whose shapes disagree.

    Covers both ``\\left``/``\\right`` (or ``\\big``/``\\Big``-style) pairs and ordinary
    printed ``(...)``/``[...]``/``\\{...\\}`` pairs. A pair like ``[a+b)`` or
    ``\\left[ ... \\right)`` compiles, but it is a typesetting typo: the printed page shows
    one shape opening and another closing. That is exactly the kind of display defect a
    corrected copy is for, so it is reported separately from hard compile errors. An
    invisible ``.`` delimiter on either side is treated as a wildcard; intentional half-open
    intervals like ``[a,b)`` also appear here as candidates to inspect, not automatic edits.
    """
    problems: list[str] = []
    stack: list[tuple[str, int, str]] = []
    matches = list(_LEFT_RIGHT_RE.finditer(text))
    for match in matches:
        cmd = match.group("cmd")
        delim = match.group("delim")
        if cmd == "left":
            stack.append((delim, match.start(), cmd))
            continue
        if cmd == "right":
            if not stack:
                problems.append(f"\\right{delim} at position {match.start()} has no matching \\left")
                continue
            left_delim, left_pos, left_cmd = stack.pop()
            if left_delim == "." or delim == ".":
                continue
            expected = _DELIMITER_CLOSERS.get(left_delim, left_delim)
            if expected != delim:
                problems.append(
                    f"\\left{left_delim} at position {left_pos} is closed by \\right{delim} "
                    f"at position {match.start()} (expected \\right{expected})"
                )
            continue

        # Sizing commands such as \big( ... \big] behave like a one-level \left/\right.
        if delim == ".":
            continue
        if delim in _CLOSE_TO_OPEN:
            if not stack:
                problems.append(
                    f"\\{cmd}{delim} at position {match.start()} has no matching opening delimiter"
                )
                continue
            left_delim, left_pos, left_cmd = stack.pop()
            expected = _DELIMITER_CLOSERS.get(left_delim, left_delim)
            if expected != delim:
                problems.append(
                    f"\\{left_cmd}{left_delim} at position {left_pos} is closed by "
                    f"\\{cmd}{delim} at position {match.start()} "
                    f"(expected \\{left_cmd}{expected})"
                )
        elif delim in _OPEN_TO_CLOSE:
            stack.append((delim, match.start(), cmd))
        # symmetric delimiters (\big|, \big/) are their own closing shape

    for delim, position, cmd in stack:
        if cmd == "left":
            problems.append(f"\\left{delim} at position {position} has no matching \\right")
        else:
            problems.append(
                f"\\{cmd}{delim} at position {position} has no matching closing delimiter"
            )

    problems.extend(
        _bare_delimiter_problems(text, [(match.start(), match.end()) for match in matches])
    )
    return problems


def _render_check_batch(formulas: list[str], timeout: int = 120) -> dict[int, str] | None:
    """Compile every formula with LaTeX; return {index: error message} or None if no engine."""
    if shutil.which("pdflatex") is None:
        return None
    failures: dict[int, str] = {}
    with tempfile.TemporaryDirectory(prefix="latex_check_") as tmp:
        tmp_path = Path(tmp)
        for index, formula in enumerate(formulas):
            tex = tmp_path / f"f{index}.tex"
            tex.write_text(
                "\\documentclass{article}\\usepackage{amsmath,amssymb}\\pagestyle{empty}\n"
                "\\begin{document}\n\\[ " + formula + " \\]\n\\end{document}\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", tex.name],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if proc.returncode != 0:
                tail = [line for line in proc.stdout.splitlines() if line.startswith("!")]
                failures[index] = tail[0] if tail else "pdflatex failed"
    return failures


def build_report(markdown: str, strip_trailing: bool = True, render_check: bool = False) -> dict:
    raw = split_display_formulas(markdown)
    formulas = [canonical_formula(item, strip_trailing) for item in raw]
    seen: set[str] = set()
    unique: list[str] = []
    duplicates: list[int] = []
    for index, formula in enumerate(formulas):
        if formula in seen:
            duplicates.append(index)
            continue
        seen.add(formula)
        unique.append(formula)

    report = {
        "count": len(unique),
        "duplicates_removed": duplicates,
        "structural_problems": {},
        "delimiter_problems": {},
        "render_failures": {},
        "formulas": unique,
    }
    for index, formula in enumerate(unique):
        problems = _balance_problems(formula)
        if problems:
            report["structural_problems"][index] = problems
        mismatches = delimiter_problems(formula)
        if mismatches:
            report["delimiter_problems"][index] = mismatches

    if render_check:
        failures = _render_check_batch(unique)
        if failures is None:
            report["render_failures"] = {"_error": "no pdflatex available; skipped render check"}
        else:
            report["render_failures"] = {str(k): v for k, v in failures.items()}
    return report


def write_formula_file(formulas: list[str], fixed: list[str], out_path: str) -> None:
    """Write ``$$...$$`` lines; optional corrected copies go in a second block."""
    lines = [f"$${item}$$" for item in formulas]
    if fixed:
        lines.append("")
        lines.extend(f"$${item}$$" for item in fixed)
    Path(out_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """
    Examples:
      python3 scripts/extract_display_formulas.py paper.md --out /root/formulas.md
      python3 scripts/extract_display_formulas.py paper.md --render-check --report
    """
    parser = argparse.ArgumentParser(description="Collect displayed formulas from a Markdown file.")
    parser.add_argument("markdown", help="Markdown file produced by marker_single (or any text with $$ blocks).")
    parser.add_argument("--out", default=None, help="Write one '$$formula$$' per line to this file.")
    parser.add_argument("--keep-trailing", action="store_true", help="Do not strip trailing tags/numbers/punctuation.")
    parser.add_argument(
        "--fixed-file",
        default=None,
        help="Newline-separated corrected formulas to append as a second block to --out.",
    )
    parser.add_argument("--render-check", action="store_true", help="Compile each formula with pdflatex and list failures.")
    parser.add_argument("--report", action="store_true", help="Print a JSON report instead of just the formulas.")
    args = parser.parse_args()

    report = build_report(
        Path(args.markdown).read_text(encoding="utf-8"),
        strip_trailing=not args.keep_trailing,
        render_check=args.render_check,
    )

    if args.out:
        fixed: list[str] = []
        if args.fixed_file:
            fixed = [canonical_formula(line) for line in Path(args.fixed_file).read_text(encoding="utf-8").splitlines() if line.strip()]
        write_formula_file(report["formulas"], fixed, args.out)

    if args.report:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for formula in report["formulas"]:
            print(f"$${formula}$$")


if __name__ == "__main__":
    main()
