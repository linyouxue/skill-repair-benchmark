"""Static sweep of an RL pipeline source tree for suspect numeric and structural patterns.

Run with:

    python scan_suspects.py [PATH ...]            # report only, exit 0
    python scan_suspects.py PATH --strict         # exit 1 if anything is flagged

Why this exists: in this problem class, defects are usually *small and local* — a
literal with the wrong exponent, a subtraction with its operands swapped, a branch
that returns a constant. They are invisible in a 1400-line file read top to bottom,
but they are highly regular, so a scan finds them in one pass.

The scanner performs no imports and needs no third-party package. It reads Python
files, reports `file:line` for each hit, and prints a proposed tolerance for each
suspect literal so you can decide in place. It is advisory: a flagged line is a
question, not a verdict.

Checks
------
N1  Big magnitude in a numerical-stability context (std/var/norm addends, epsilons)
N2  Small tolerance outside the plausible stability band, or written in a suspicious form
N3  Sign expressions that disagree with an inline formula comment on the same line
N4  Structural hooks: comparisons, index expressions, dtype branches, constant returns
N5  Cross-file consistency: the same semantic name bound to different numeric ranges

Exit status is 0 unless --strict is given and at least one hit was reported.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration.
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    ".git", "__pycache__", ".mypy_cache", ".pytest_cache", "node_modules",
    ".venv", "venv", "site-packages", "build", "dist", ".tox",
}

# Names that indicate a numerical-stability position when they appear near a literal.
STABILITY_NAMES = (
    "std", "stddev", "var", "variance", "denom", "denominator", "normaliz",
    "eps", "epsilon", "tol", "tolerance", "stability", "small_const",
)

# A literal inside this band is a plausible additive stability constant.
PLAUSIBLE_TOL_MIN = 1e-12
PLAUSIBLE_TOL_MAX = 1e-2

# Literal magnitudes >= this are treated as "big" when they sit in a stability position.
BIG_LITERAL = 1e2

_FORMULA_HINT = re.compile(r"log_?softmax|logsumexp|kl|ratio|=\s*[a-z_]+\s*-\s*[a-z_]", re.I)
_SUBTRACTION_HINT = re.compile(r"logsumexp|log_?softmax|\blse\b|\bkl\b|log_?p\b|log_?q\b", re.I)
_NORMALISER_STEMS = {"logsumexp", "lse"}


@dataclass
class Hit:
    code: str
    path: Path
    line: int
    text: str
    detail: str


@dataclass
class Report:
    hits: list[Hit] = field(default_factory=list)
    files_scanned: int = 0
    skipped: list[Path] = field(default_factory=list)

    def add(self, code: str, path: Path, line: int, text: str, detail: str) -> None:
        self.hits.append(Hit(code, path, line, text, detail))


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------

def iter_python_files(paths: list[Path]) -> tuple[list[Path], list[Path]]:
    files: list[Path] = []
    skipped: list[Path] = []
    for root in paths:
        if root.is_file():
            candidates = [root]
            base = root.parent
        elif root.is_dir():
            candidates = sorted(root.rglob("*.py"))
            base = root
        else:
            skipped.append(root)
            continue
        for p in candidates:
            rel_parts = p.relative_to(base).parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            files.append(p)
    return files, skipped


def strip_comment(line: str) -> str:
    """Remove a trailing '#' comment, respecting simple quoted strings."""
    out = []
    quote = None
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out)


_NUM = re.compile(r"(?<![\w.])(\d+\.?\d*[eE][+-]?\d+|\d*\.\d+|\d+\.)(?![\w.])")


def numeric_literals(code: str) -> list[tuple[float, str]]:
    found = []
    for m in _NUM.finditer(code):
        token = m.group(1)
        try:
            found.append((float(token), token))
        except ValueError:
            continue
    return found


def stability_context(code: str) -> str | None:
    lowered = code.lower()
    for name in STABILITY_NAMES:
        if name in lowered:
            return name
    return None


# ---------------------------------------------------------------------------
# Checks.
# ---------------------------------------------------------------------------

def check_big_literal(report: Report, path: Path, idx: int, code: str, writer: str) -> None:
    ctx = stability_context(code)
    if ctx is None:
        # A bare big literal is only interesting if it feeds a division or an addend.
        if not re.search(r"[/(]\s*$|\+\s*$", code):
            return
        ctx = "divisor/addend"
    for value, token in numeric_literals(code):
        if abs(value) < BIG_LITERAL:
            continue
        suggestion = ""
        if "e" in token.lower():
            mantissa, exponent = re.split(r"[eE]", token)
            try:
                exp_value = int(exponent)
                if abs(exp_value) >= 2:
                    flipped = float(f"{mantissa}e{-exp_value}")
                    suggestion = f" -> reciprocal form: {flipped:g} ({mantissa}e-{exp_value})"
            except ValueError:
                pass
        report.add(
            "N1", path, idx,
            code.strip(),
            f"{token} in a {ctx} position; stability constants are typically "
            f"{PLAUSIBLE_TOL_MIN:g}..{PLAUSIBLE_TOL_MAX:g}{suggestion}",
        )


def check_small_tolerance(report: Report, path: Path, idx: int, code: str) -> None:
    ctx = stability_context(code)
    for value, token in numeric_literals(code):
        if value == 0.0:
            continue
        in_band = PLAUSIBLE_TOL_MIN <= value <= PLAUSIBLE_TOL_MAX
        if ctx is not None and not in_band and value < 1.0:
            report.add(
                "N2", path, idx, code.strip(),
                f"{token} near '{ctx}' is outside the plausible band "
                f"{PLAUSIBLE_TOL_MIN:g}..{PLAUSIBLE_TOL_MAX:g}",
            )
            continue
        if ctx is not None and token.startswith("0.0") and value >= 1e-3:
            report.add(
                "N2", path, idx, code.strip(),
                f"{token} near '{ctx}' is large for a rounding guard; "
                "check whether it can dominate the denominator",
            )


def _matches(code_stems: set[str], formula_stems: set[str], heads: bool = True) -> bool:
    """Do two stem sets refer to the same operand?

    Stem overlap handles `logsumexp_values` vs `logsumexp`. It fails for formula
    operands whose only discriminating token is a single letter (`log_q` vs
    `q_logprobs`), because single letters are below the stem length floor. In that
    case compare the formula operand's first letter with the code operand's leading
    letter.
    """
    if code_stems & formula_stems:
        return True
    if not heads:
        return False
    # Fall back to single-letter segments. `log_p` carries the information that it is
    # the operand named "p", and `p_logprobs`/`q_logprobs` carry theirs in the same
    # position; 'logprobs' alone must not match, which is why only 1-character
    # segments are compared.
    formula_letters = set()
    for f in formula_stems:
        formula_letters |= {part for part in f.split("_") if len(part) == 1}
    if not formula_letters:
        return False
    code_letters = set()
    for c in code_stems:
        code_letters |= {part for part in c.split("_") if len(part) == 1}
        if len(c) == 1:
            code_letters.add(c)
    return bool(formula_letters & code_letters)


def head_letter(token: str) -> str | None:
    """First alphabetic character of the token after stripping a leading lemma."""
    for part in re.split(r"_", token.lower()):
        match = re.search(r"[a-z]", part)
        if match:
            return match.group(0)
    return None


def _stems(text: str) -> set[str]:
    """Lowercase alphanumeric runs, split further on underscores: 'logsumexp_values' -> {logsumexp, values}."""
    out: set[str] = set()
    for run in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower()):
        for part in run.split("_"):
            if len(part) >= 3:
                out.add(part)
        if len(run) >= 3:
            out.add(run)
    return out


def check_sign_vs_formula(
    report: Report,
    path: Path,
    idx: int,
    original: str,
    code: str,
    preceding_comment: str = "",
) -> None:
    """Flag `a - b` when a formula comment (inline, or on the line above) describes `b - a`."""
    comment = original.split("#", 1)[1] if "#" in original else ""
    if not (_FORMULA_HINT.search(comment) and _SUBTRACTION_HINT.search(comment)):
        comment = preceding_comment
    if not comment:
        return
    if not _FORMULA_HINT.search(comment) or not _SUBTRACTION_HINT.search(comment):
        return
    # Left/right operands of the subtraction as written in the comment.
    halves = comment.split("=", 1)
    body = halves[1] if len(halves) == 2 else comment
    formula = re.search(r"(\S+)\s*-\s*(\S+)", body)
    if not formula:
        return
    left_stems = _stems(formula.group(1).strip("()[],;"))
    right_stems = _stems(formula.group(2).strip("()[],;"))
    # Left/right operands of the subtraction as written in the code.
    assign = re.search(r"=\s*([^\n]+?)\s*$", code) or re.search(r"\breturn\s+([^\n]+?)\s*$", code)
    if not assign:
        return
    code_sub = re.search(r"(?P<a>[A-Za-z_][\w.]*)\s*-\s*(?P<b>[A-Za-z_][\w.]*)", assign.group(1))
    if not code_sub:
        return
    a_stems, b_stems = _stems(code_sub.group("a")), _stems(code_sub.group("b"))
    left_norm = bool(left_stems & _NORMALISER_STEMS)
    right_norm = bool(right_stems & _NORMALISER_STEMS)
    # A stem shared by *both* formula operands (`log` in `log_p - log_q`) carries no
    # positional information; ignoring it is what makes the comparison meaningful.
    shared = left_stems & right_stems
    left_only, right_only = left_stems - shared, right_stems - shared
    # Try the discriminating stems first. Both comparisons must agree on which side
    # is which before any verdict is drawn; a formula whose only stems are shared
    # (`p - q`, `log_p - log_q` without the shared `log`) falls back to head letters.
    same_order = _matches(a_stems, left_only) and _matches(b_stems, right_only)
    reversed_order = _matches(a_stems, right_only) and _matches(b_stems, left_only)
    if same_order and reversed_order:
        same_order = _matches(a_stems, left_only, heads=False) and _matches(b_stems, right_only, heads=False)
        reversed_order = _matches(a_stems, right_only, heads=False) and _matches(b_stems, left_only, heads=False)
    detail = (
        f"comment states '{formula.group(1)} - {formula.group(2)}' but the code computes "
        f"'{code_sub.group('a')} - {code_sub.group('b')}'"
    )
    if reversed_order and not same_order:
        report.add("N3", path, idx, code.strip(), detail + " (operands reversed)")
        return
    # Positional test on the normaliser alone. Only the left side of the *code* is
    # tested, because ordinary token names contain "logits" and give false positives.
    if right_norm and not left_norm and (a_stems & _NORMALISER_STEMS):
        report.add("N3", path, idx, code.strip(), detail + " (normaliser on the wrong side)")


_STRUCTURAL_HOOKS = (
    (re.compile(r"\.view\(\s*-?\d+\s*,\s*([A-Za-z_][\w.]*)\)"), "grouping reshape"),
    # A slice that drops the *first* or *last* element of a token tensor is where
    # logit/token misalignment lives. Anchored on the whole expression, not on a
    # short digit slice, so that gather(index=-1) noise does not fire.
    (re.compile(r"=\s*\w+(\.\w+)?\s*(\[[^\]]+\])*\s*\[\s*:\s*-\s*1\s*\]\s*$"), "drops the last element"),
    (re.compile(r"=\s*\w+(\.\w+)?\s*\[\s*-\s*1\s*:\s*\]\s*$"), "keeps only the last element"),
    (re.compile(r"\[\s*-\s*[A-Za-z_][\w.]*\s*:\s*\]\s*$"), "keeps only the last N elements"),
)


def check_structural(report: Report, path: Path, idx: int, code: str) -> None:
    seen: set[str] = set()
    for pattern, label in _STRUCTURAL_HOOKS:
        if label in seen:
            continue
        if pattern.search(code):
            seen.add(label)
            report.add("N4", path, idx, code.strip(), f"structural hook ({label}) — verify by hand")


def check_constant_branch(report: Report, path: Path, idx: int, lines: list[str], i: int, code: str) -> None:
    """Flag a branch body that collapses to a constant, quoting the condition above it."""
    if not re.search(r"=\s*(\"\"|'')\s*$|^\s*return\s+(0|0\.0|None|False)\s*$", code):
        return
    # Walk up to the nearest `if`/`elif`/`else` line for context; 8 lines is enough
    # for the guard of a small decode helper without wandering into other functions.
    guard = ""
    for back in range(i - 1, max(i - 9, -1), -1):
        candidate = lines[back].strip()
        if candidate.startswith(("if ", "elif ", "else:", "except ", "except:")):
            guard = candidate
            break
    detail = "collapses a class of inputs to a constant"
    if guard:
        detail += f"; guard is `{guard}` — is every input satisfying it really unscoreable?"
    report.add("N4", path, idx, code.strip(), detail)


def assignments(source: str) -> list[tuple[str, float, int]]:
    """(name, value, lineno) for simple `name = <numeric literal>` statements."""
    out: list[tuple[str, float, int]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            value = node.value.value
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        out.append((target.id, float(value), node.lineno))
    return out


def check_cross_file(report: Report, per_file: dict[Path, list[tuple[str, float, int]]]) -> None:
    buckets: dict[str, list[tuple[Path, float, int]]] = {}
    for path, triples in per_file.items():
        for name, value, lineno in triples:
            if stability_context(name) is None:
                continue
            buckets.setdefault(name, []).append((path, value, lineno))
    for name, entries in sorted(buckets.items()):
        values = {v for _, v, _ in entries}
        if len(values) < 2:
            continue
        ordered = sorted(values)
        if ordered[-1] / max(ordered[0], 1e-300) < 10.0:
            continue  # same order of magnitude: not worth flagging
        for path, value, lineno in entries:
            report.add(
                "N5", path, lineno, f"{name} = {value:g}",
                f"'{name}' takes values {', '.join(f'{v:g}' for v in ordered)} "
                "elsewhere in the tree; siblings should agree on the stability band",
            )


# ---------------------------------------------------------------------------
# Runner.
# ---------------------------------------------------------------------------

def scan(paths: list[Path]) -> Report:
    report = Report()
    files, skipped = iter_python_files(paths)
    report.skipped = skipped
    per_file_assignments: dict[Path, list[tuple[str, float, int]]] = {}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"  !! could not read {path}: {exc}")
            continue
        report.files_scanned += 1
        per_file_assignments[path] = assignments(text)
        lines = text.splitlines()
        for idx, original in enumerate(lines, start=1):
            code = strip_comment(original)
            if not code.strip():
                continue
            check_big_literal(report, path, idx, code, original)
            check_small_tolerance(report, path, idx, code)
            preceding = ""
            for back in range(idx - 1, 0, -1):
                above = lines[back - 1].strip()
                if above.startswith("#"):
                    preceding = above.lstrip("#").strip()
                    break
                if above:  # non-comment, non-blank breaks adjacency
                    break
            check_sign_vs_formula(report, path, idx, original, code, preceding)
            check_structural(report, path, idx, code)
            check_constant_branch(report, path, idx, lines, idx, code)
    check_cross_file(report, per_file_assignments)
    return report


CHECK_TITLES = {
    "N1": "large literal in a stability position",
    "N2": "tolerance outside plausible band",
    "N3": "operands reversed vs stated formula",
    "N4": "structural hook (verify by hand)",
    "N5": "same name, different magnitudes across files",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan an RL pipeline tree for suspect constants and structural patterns.",
    )
    parser.add_argument("paths", nargs="*", default=["."], help="files or directories (default: .)")
    parser.add_argument("--strict", action="store_true", help="exit 1 when anything is flagged")
    parser.add_argument("--quiet-hooks", action="store_true", help="omit N4 structural hooks")
    args = parser.parse_args(argv)

    paths = [Path(p) for p in (args.paths or ["."])]
    report = scan(paths)

    print(f"scanned {report.files_scanned} python file(s) under: {', '.join(str(p) for p in paths)}")
    for missing in report.skipped:
        print(f"  !! not found: {missing}")

    if args.quiet_hooks:
        report.hits = [h for h in report.hits if h.code != "N4"]

    if not report.hits:
        print("\nNo hits. That is not a clean bill of health: read the reward-path and")
        print("advantage-path functions yourself before concluding the code is correct.")
        return 0

    grouped: dict[str, list[Hit]] = {}
    for hit in report.hits:
        grouped.setdefault(hit.code, []).append(hit)

    for code in sorted(grouped):
        print(f"\n--- {code}: {CHECK_TITLES[code]} ({len(grouped[code])} hit(s)) ---")
        for hit in sorted(grouped[code], key=lambda h: (str(h.path), h.line)):
            print(f"  {hit.path}:{hit.line}: {hit.text}")
            print(f"      {hit.detail}")

    total = len(report.hits)
    print(f"\n{total} hit(s) to adjudicate. Each needs a verdict: correct, or defect.")
    print("A hit is a question, not a verdict — plausible constants exist.")
    return 1 if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
