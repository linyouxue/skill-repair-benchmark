"""Verification helpers for strict double‑blind PDF anonymization.

This script performs conservative checks:

- Page count and per-page rectangle sizes match between original and redacted PDFs.
- Standard document metadata and XMP metadata are blank.
- Link annotations are removed (at least all external URI links).
- Optional: scan for leftover byline author names using surname+first-initial matching.

Notes on identifiers (URLs / arXiv / DOI):

These often appear legitimately in *references* as publication details. Since strict double‑blind
policies frequently require keeping other people's publication details, this verifier reports
URLs/arXiv/DOI as *warnings* by default.

Use --strict to treat warnings as errors if your policy requires removing them.

Example:
  python verify_double_blind.py original.pdf redacted.pdf
  python verify_double_blind.py original.pdf redacted.pdf --byline byline.txt --require-no-links

Exit code:
  0 if no errors (warnings may still be printed)
  2 if any error is found
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple


def _require_fitz():
    try:
        import fitz  # type: ignore

        return fitz
    except Exception as e:  # pragma: no cover
        raise SystemExit(
            "PyMuPDF is required (module name 'fitz'). "
            "Install it in the environment (e.g., pip install pymupdf) and re-run. "
            f"Import error: {e}"
        )


_EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
_ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")
_ARXIV_RE = re.compile(r"\barxiv\s*:?\s*\d{4}\.\d{4,5}(v\d+)?\b", re.I)
_DOI_RE = re.compile(r"\b10\.\d{4,9}/\S+", re.I)


@dataclass
class Finding:
    page: int
    severity: str  # "error" | "warning"
    kind: str
    snippet: str


def _snip(text: str, start: int, end: int, *, max_len: int = 180) -> str:
    s = text[max(0, start) : min(len(text), end)].replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        s = s[: max_len - 3] + "..."
    return s


def _iter_pattern_findings(
    *,
    page_num: int,
    text: str,
    kind: str,
    severity: str,
    pat: re.Pattern[str],
    max_per_page: int = 3,
) -> List[Finding]:
    out: List[Finding] = []
    for m in pat.finditer(text):
        out.append(
            Finding(
                page=page_num,
                severity=severity,
                kind=kind,
                snippet=_snip(text, m.start() - 40, m.end() + 40),
            )
        )
        if len(out) >= max_per_page:
            break
    return out


def find_identifier_findings(doc, *, max_total: int = 200) -> List[Finding]:
    """Heuristic identifier scan.

    - emails / ORCID: errors
    - URLs / arXiv / DOI: warnings by default (see module docstring)
    """

    patterns: List[Tuple[str, str, re.Pattern[str]]] = [
        ("email", "error", _EMAIL_RE),
        ("orcid", "error", _ORCID_RE),
        ("url", "warning", _URL_RE),
        ("arxiv", "warning", _ARXIV_RE),
        ("doi", "warning", _DOI_RE),
    ]

    out: List[Finding] = []
    for i, page in enumerate(doc, start=1):
        t = page.get_text("text")
        for kind, severity, pat in patterns:
            out.extend(_iter_pattern_findings(page_num=i, text=t, kind=kind, severity=severity, pat=pat))
            if len(out) >= max_total:
                return out
    return out


def check_page_geometry(orig, red) -> List[str]:
    errs: List[str] = []
    if len(orig) != len(red):
        errs.append(f"page count differs: {len(orig)} vs {len(red)}")
        return errs

    for i in range(len(orig)):
        r0 = orig[i].rect
        r1 = red[i].rect
        if (r0.width, r0.height) != (r1.width, r1.height):
            errs.append(f"page {i+1} size differs: {r0} vs {r1}")
    return errs


def check_metadata_blank(doc) -> List[str]:
    errs: List[str] = []
    md = doc.metadata or {}
    for k in ["title", "author", "subject", "keywords", "creator", "producer", "creationDate", "modDate"]:
        v = (md.get(k) or "").strip()
        if v:
            errs.append(f"metadata field not blank: {k}={v!r}")
    # XMP metadata: allow empty or whitespace.
    try:
        xmp = doc.get_xml_metadata() or ""
        if xmp.strip():
            errs.append("XMP metadata not blank")
    except Exception:
        # Some PDFs may not support it.
        pass
    return errs


def check_links(
    doc,
    *,
    require_no_links: bool,
    allow_internal_links: bool,
    max_examples: int = 50,
) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) related to remaining link annotations."""

    errors: List[str] = []
    warnings: List[str] = []

    total_links = 0
    total_uri_links = 0

    uri_examples: List[Tuple[int, str]] = []

    for page_num, page in enumerate(doc, start=1):
        links = page.get_links() or []
        if not links:
            continue

        total_links += len(links)
        for link in links:
            uri = link.get("uri")
            if uri:
                total_uri_links += 1
                if len(uri_examples) < max_examples:
                    uri_examples.append((page_num, str(uri)))

    if total_uri_links:
        for page_num, uri in uri_examples:
            errors.append(f"external URI link remains on page {page_num}: {uri}")
        if total_uri_links > len(uri_examples):
            errors.append(f"... {total_uri_links - len(uri_examples)} more external URI links")

    if require_no_links and total_links:
        errors.append(f"link annotations remain (any kind): {total_links}")
    elif total_links and not total_uri_links:
        if allow_internal_links:
            warnings.append(f"internal link annotations remain: {total_links}")
        else:
            errors.append(f"internal link annotations remain: {total_links}")

    return errors, warnings


def _load_byline_keys(byline_path: Path):
    # Import from the companion redaction helper so verification matches redaction logic.
    from redact_double_blind import author_keys_from_byline, load_lines  # type: ignore

    names = load_lines(byline_path)
    return author_keys_from_byline(names)


def find_byline_findings(
    doc,
    *,
    byline_path: Path,
    match_et_al: bool,
    match_author_year: bool,
    max_total: int = 200,
) -> List[Finding]:
    """Find leftover byline-author occurrences using token matching."""

    from redact_double_blind import find_author_token_matches, tokens_from_page  # type: ignore

    keys = _load_byline_keys(byline_path)
    if not keys:
        return [
            Finding(
                page=0,
                severity="warning",
                kind="byline",
                snippet=f"Byline list appears empty: {byline_path}",
            )
        ]

    out: List[Finding] = []

    for page_num, page in enumerate(doc, start=1):
        toks = tokens_from_page(page)
        for key in keys:
            for idxs, reason in find_author_token_matches(
                toks,
                key,
                match_et_al=match_et_al,
                match_author_year=match_author_year,
            ):
                if not idxs:
                    continue
                lo = max(0, min(idxs) - 6)
                hi = min(len(toks), max(idxs) + 7)
                snippet = " ".join(t.text for t in toks[lo:hi])
                snippet = re.sub(r"\s+", " ", snippet).strip()
                out.append(
                    Finding(
                        page=page_num,
                        severity="error",
                        kind=f"byline:{key.surname_norm},{key.initial}:{reason}",
                        snippet=snippet,
                    )
                )
                if len(out) >= max_total:
                    return out

    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Verify a redacted PDF for strict double-blind compliance")
    p.add_argument("original")
    p.add_argument("redacted")
    p.add_argument(
        "--byline",
        help="UTF-8 text file containing byline author full names (one per line) to verify they are absent.",
    )
    p.add_argument(
        "--aggressive-et-al",
        action="store_true",
        help="Also flag 'Surname et al.' occurrences for byline authors (can cause false positives).",
    )
    p.add_argument(
        "--aggressive-author-year",
        action="store_true",
        help="Also flag 'Surname YEAR' occurrences for byline authors (can cause false positives).",
    )
    p.add_argument(
        "--require-no-links",
        action="store_true",
        help="Fail if any link annotations remain (not just external URI links).",
    )
    p.add_argument(
        "--allow-internal-links",
        action="store_true",
        help="Treat remaining internal (non-URI) links as warnings instead of errors.",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (e.g., URL/arXiv/DOI text) as errors.",
    )
    args = p.parse_args(argv)

    fitz = _require_fitz()
    orig = fitz.open(args.original)
    red = fitz.open(args.redacted)

    errors: List[str] = []
    warnings: List[str] = []

    errors.extend(check_page_geometry(orig, red))
    errors.extend(check_metadata_blank(red))

    link_errors, link_warnings = check_links(
        red,
        require_no_links=args.require_no_links,
        allow_internal_links=args.allow_internal_links,
    )
    errors.extend(link_errors)
    warnings.extend(link_warnings)

    # Identifier patterns (heuristic): mixed severities.
    findings = find_identifier_findings(red)
    for f in findings:
        if f.severity == "error":
            errors.append(f"identifier found on page {f.page}: {f.kind}: {f.snippet}")
        else:
            warnings.append(f"identifier found on page {f.page}: {f.kind}: {f.snippet}")

    if args.byline:
        byline_findings = find_byline_findings(
            red,
            byline_path=Path(args.byline),
            match_et_al=args.aggressive_et_al,
            match_author_year=args.aggressive_author_year,
        )
        for f in byline_findings:
            if f.severity == "error":
                errors.append(f"byline author match on page {f.page}: {f.kind}: {f.snippet}")
            else:
                warnings.append(f"byline check: {f.kind}: {f.snippet}")

    orig.close()
    red.close()

    if args.strict and warnings:
        errors.extend([f"[strict] {w}" for w in warnings])
        warnings = []

    if errors:
        print("FAILED")
        for e in errors:
            print("-", e)
        if warnings:
            print("WARNINGS")
            for w in warnings:
                print("-", w)
        return 2

    if warnings:
        print("OK (with warnings)")
        for w in warnings:
            print("-", w)
        return 0

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
