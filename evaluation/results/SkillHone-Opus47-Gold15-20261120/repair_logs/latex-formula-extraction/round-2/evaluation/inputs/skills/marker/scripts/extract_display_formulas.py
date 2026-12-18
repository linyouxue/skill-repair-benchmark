"""Collect displayed (own-line) formulas from marker/LaTeX Markdown into a clean .md file.

marker emits displayed math as ``$$ ... $$`` and may attach an equation number such as
``\\tag{3}`` or ``(3)``. Downstream tasks usually want one formula per line, no trailing
number/commas/periods, and a duplicate block of corrected formulas for anything that fails
to render. This script does the mechanical parts and, when a TeX engine (latex/dvipng) or
matplotlib is available, checks which formulas actually compile so corrections are driven by
evidence instead of guesswork.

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
        "render_failures": {},
        "formulas": unique,
    }
    for index, formula in enumerate(unique):
        problems = _balance_problems(formula)
        if problems:
            report["structural_problems"][index] = problems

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
