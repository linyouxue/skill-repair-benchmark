"""Helpers for strict double‑blind PDF anonymization.

This module is intentionally conservative:
- It provides *true redaction* utilities (PyMuPDF / fitz) and safe token-based matching helpers.
- It does NOT try to fully auto-anonymize arbitrary papers end-to-end.
  Instead, it helps you reliably:
  - remove link annotations
  - clear metadata
  - redact exact strings (emails, org names, URLs)
  - redact byline author occurrences in references/citations with token logic

Usage patterns (examples):

  # 1) Remove all link annotations and clear metadata:
  python redact_double_blind.py links-and-metadata in.pdf out.pdf

  # 2) Redact exact strings listed in a text file (one per line):
  python redact_double_blind.py redact-strings in.pdf out.pdf --strings strings.txt

  # 3) Redact byline author names in citations/references using surname+initial keys:
  python redact_double_blind.py redact-byline in.pdf out.pdf --byline byline.txt --aggressive-et-al

Notes:
- Requires PyMuPDF (import name: fitz).
- This script should be run in the task environment (where PDFs exist).
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple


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


def strip_accents(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


_name_keep_re = re.compile(r"[a-z]+", re.I)


def norm_name_token(s: str) -> str:
    """Normalize a token for name comparisons.

    - casefold
    - strip accents
    - drop digits and punctuation

    Example: "Ellis14," -> "ellis"; "Smith," -> "smith".
    """

    s = strip_accents(s).casefold()
    parts = _name_keep_re.findall(s)
    return "".join(parts)


_year_re = re.compile(r"^(19\d{2}|20\d{2})$")

# Hyphen-like characters that frequently appear in PDFs.
_HYPHEN_CHARS = set("-‑–—−")


def is_year_token(tok: str) -> bool:
    return bool(_year_re.match(tok.strip("()[]{}.,;:")))


def initial_from_name(full_name: str) -> str:
    full_name = full_name.strip()
    if not full_name:
        return ""
    first = strip_accents(full_name)[0]
    return first.upper() if first else ""


@dataclasses.dataclass(frozen=True)
class Token:
    text: str
    rect: "object"  # fitz.Rect at runtime
    block: int
    line: int
    word: int

    @property
    def norm(self) -> str:
        return norm_name_token(self.text)


@dataclasses.dataclass(frozen=True)
class AuthorKey:
    """Byline author key used for reference/citation matching."""

    surname_norm: str
    initial: str


# Common surname particles that often appear as separate tokens in citations
# (e.g., "van der Waals", "de la Cruz").
#
# This is heuristic; you can always override by providing an explicit byline
# file and, if needed, manually editing names there.
_SURNAME_PARTICLES: Set[str] = {
    "de",
    "del",
    "della",
    "der",
    "den",
    "di",
    "da",
    "dos",
    "das",
    "du",
    "la",
    "le",
    "van",
    "von",
    "zu",
    "zur",
    "ter",
    "ten",
    "st",
    "saint",
    "al",
    "bin",
    "ibn",
    "ait",
}

# Common suffixes sometimes included in bylines.
_SURNAME_SUFFIXES: Set[str] = {"jr", "sr", "ii", "iii", "iv"}


def author_keys_from_byline(byline_names: Sequence[str]) -> List[AuthorKey]:
    """Build (surname, first-initial) keys from byline full names.

    The matching policy for citations/references uses:
      - surname + first given-name initial

    This function treats the surname as the last token plus any immediately
    preceding surname particles (heuristic), e.g.:
      - "Marie de la Cruz" -> "de la Cruz"

    If your paper uses a different citation style, provide an explicit byline
    list file tailored to that style.
    """

    keys: List[AuthorKey] = []

    for full in byline_names:
        full = full.strip()
        if not full:
            continue

        parts = [p for p in re.split(r"\s+", full) if p]
        if len(parts) < 2:
            continue

        initial = initial_from_name(parts[0])
        if not initial:
            continue

        # Drop common suffixes.
        last = parts[-1]
        if norm_name_token(last) in _SURNAME_SUFFIXES and len(parts) >= 3:
            parts = parts[:-1]

        # Include trailing surname particles (working backwards).
        surname_parts: List[str] = [parts[-1]]
        j = len(parts) - 2
        # Don't absorb the given-name token (index 0).
        while j >= 1:
            pj = norm_name_token(parts[j])
            if pj and pj in _SURNAME_PARTICLES:
                surname_parts.append(parts[j])
                j -= 1
                continue
            break

        surname_full = " ".join(reversed(surname_parts))
        surname_full_norm = norm_name_token(surname_full)
        surname_last_norm = norm_name_token(parts[-1])

        # Keep both the full surname (with particles) and the last-token surname.
        # Different citation styles may include or drop particles.
        for sn in [surname_full_norm, surname_last_norm]:
            if not sn:
                continue
            keys.append(AuthorKey(surname_norm=sn, initial=initial))

    # de-duplicate
    return sorted(set(keys), key=lambda k: (k.surname_norm, k.initial))


def load_lines(path: Path) -> List[str]:
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def tokens_from_page(page) -> List[Token]:
    """Extract word tokens from a page, with simple hyphen-join across line breaks."""

    words = list(page.get_text("words"))
    # word tuple: (x0, y0, x1, y1, text, block_no, line_no, word_no)
    words.sort(key=lambda w: (w[5], w[6], w[7], w[1], w[0]))

    fitz = _require_fitz()

    out: List[Token] = []
    i = 0
    while i < len(words):
        x0, y0, x1, y1, text, b, ln, wn = words[i]
        rect = fitz.Rect(x0, y0, x1, y1)

        # Join with next token when current ends with a hyphen-like char and the next token is
        # in the same block but the following line (common in PDF line-break hyphenation).
        if text and text[-1] in _HYPHEN_CHARS and i + 1 < len(words):
            x0b, y0b, x1b, y1b, text_b, b2, ln2, wn2 = words[i + 1]
            if b2 == b and ln2 == ln + 1:
                rect2 = fitz.Rect(x0b, y0b, x1b, y1b)
                merged_text = text + text_b
                merged_rect = rect | rect2
                out.append(Token(text=merged_text, rect=merged_rect, block=b, line=ln, word=wn))
                i += 2
                continue

        out.append(Token(text=text, rect=rect, block=b, line=ln, word=wn))
        i += 1

    return out


def delete_all_links(doc) -> int:
    """Delete all link annotations in the PDF.

    Returns number of deleted links.

    Note: Some PDFs contain malformed link dicts; those are skipped.
    """

    deleted = 0
    for page in doc:
        links = page.get_links() or []
        for link in links:
            try:
                page.delete_link(link)
                deleted += 1
            except Exception:
                continue
    return deleted


def delete_external_uri_links(doc) -> int:
    """Delete only *external* URI links, keeping internal navigation.

    This is useful when a policy says: "remove identifying hyperlinks even on
    ordinary words, keeping those words".

    Returns number of deleted links.
    """

    deleted = 0
    for page in doc:
        links = page.get_links() or []
        for link in links:
            try:
                if link.get("uri"):
                    page.delete_link(link)
                    deleted += 1
            except Exception:
                continue
    return deleted


def clear_metadata(doc) -> None:
    """Clear standard and XMP metadata.

    Important: Some PDF generators automatically populate /Producer and /Creator.
    Clearing doc metadata before saving usually removes these, but always verify
    in the output.
    """

    try:
        doc.set_metadata(
            {
                "title": "",
                "author": "",
                "subject": "",
                "keywords": "",
                "creator": "",
                "producer": "",
                "creationDate": "",
                "modDate": "",
                "trapped": "",
            }
        )
    except Exception:
        pass

    try:
        doc.set_xml_metadata("")
    except Exception:
        pass


def add_redactions(page, rects: Iterable["object"], *, fill_rgb: Tuple[float, float, float]) -> int:
    """Add redaction annotations for the given rectangles."""

    n = 0
    for r in rects:
        page.add_redact_annot(r, fill=fill_rgb)
        n += 1
    return n


def add_redactions_merged(
    page,
    rects: Sequence["object"],
    *,
    fill_rgb: Tuple[float, float, float],
    join_tol: float = 1.5,
) -> int:
    """Add redactions after merging overlapping/adjacent rectangles.

    Token-based matching can yield multiple rectangles for adjacent tokens.
    Merging reduces the number of redaction annots and avoids thin gaps.

    join_tol: how close rectangles may be (in points) to be merged.
    """

    fitz = _require_fitz()

    if not rects:
        return 0

    # Normalize to fitz.Rect and sort top-to-bottom, left-to-right.
    rs = [fitz.Rect(r) for r in rects]
    rs.sort(key=lambda r: (r.y0, r.x0, r.y1, r.x1))

    merged: List["object"] = []
    cur = rs[0]

    def _close(a, b) -> bool:
        # Overlap OR nearly-touching.
        if (a & b):
            return True
        a_exp = fitz.Rect(a)
        a_exp.x0 -= join_tol
        a_exp.y0 -= join_tol
        a_exp.x1 += join_tol
        a_exp.y1 += join_tol
        return bool(a_exp & b)

    for r0 in rs[1:]:
        if _close(cur, r0):
            cur |= r0
        else:
            merged.append(cur)
            cur = r0
    merged.append(cur)

    return add_redactions(page, merged, fill_rgb=fill_rgb)


def apply_redactions(page, *, images: int = 2, graphics: int = 1) -> None:
    """Apply redactions with safe defaults.

    images=2 removes images that intersect redactions; graphics=1 removes vector graphics.
    """

    page.apply_redactions(images=images, graphics=graphics)


def _union_rect(fitz, rects: Sequence["object"]) -> Optional["object"]:
    if not rects:
        return None
    r = fitz.Rect(rects[0])
    for rr in rects[1:]:
        r |= rr
    return r


def _topmost_rect(
    fitz,
    rects: Sequence["object"],
    *,
    y_tolerance: float = 20.0,
) -> Optional["object"]:
    """Return union of the topmost match(es).

    We frequently want the *topmost* occurrence of a string on a page
    (e.g., the paper title), and we must avoid unioning matches from later
    repeated headers/footers.

    If multiple rectangles are near the top (e.g., multi-part match), they are
    unioned.
    """

    if not rects:
        return None

    rects_sorted = sorted(rects, key=lambda r: (r.y0, r.x0))
    top_y0 = rects_sorted[0].y0
    near_top = [r for r in rects_sorted if r.y0 <= top_y0 + y_tolerance]
    return _union_rect(fitz, near_top)


def _first_rect_below(
    fitz,
    rects: Sequence["object"],
    *,
    y_after: float,
    y_tolerance: float = 20.0,
) -> Optional["object"]:
    """Return the first occurrence whose top is below y_after."""

    rects_sorted = sorted(rects, key=lambda r: (r.y0, r.x0))
    for r0 in rects_sorted:
        if r0.y0 <= y_after:
            continue
        band_y0 = r0.y0
        band = [r for r in rects_sorted if band_y0 <= r.y0 <= band_y0 + y_tolerance]
        return _union_rect(fitz, band)
    return None


def redact_full_width_between_anchors(
    doc,
    *,
    start_text: str,
    end_text: str,
    fill_rgb: Tuple[float, float, float],
    pad: float = 2.0,
    y_tolerance: float = 20.0,
    pages: Optional[Sequence[int]] = None,
) -> int:
    """Redact a full-width band between two anchor strings.

    Typical use: remove an author/affiliation block between the title and
    "Abstract" on page 1.

    pages are 1-based.
    """

    fitz = _require_fitz()

    total = 0
    page_set = set(pages) if pages else None

    for page_index, page in enumerate(doc, start=1):
        if page_set is not None and page_index not in page_set:
            continue

        start_rect = _topmost_rect(fitz, page.search_for(start_text), y_tolerance=y_tolerance)
        if not start_rect:
            continue

        end_rect = _first_rect_below(
            fitz,
            page.search_for(end_text),
            y_after=start_rect.y1,
            y_tolerance=y_tolerance,
        )
        if not end_rect:
            continue

        y0 = max(0.0, start_rect.y1 + pad)
        y1 = max(0.0, end_rect.y0 - pad)
        if y1 <= y0:
            continue

        band = fitz.Rect(page.rect.x0, y0, page.rect.x1, y1)
        total += add_redactions(page, [band], fill_rgb=fill_rgb)
        apply_redactions(page)

    return total


def redact_full_width_below_anchor(
    doc,
    *,
    anchor_text: str,
    fill_rgb: Tuple[float, float, float],
    pad: float = 2.0,
    y_tolerance: float = 20.0,
    pages: Optional[Sequence[int]] = None,
) -> int:
    """Redact full-width content below a text anchor (1-based pages)."""

    fitz = _require_fitz()

    total = 0
    page_set = set(pages) if pages else None

    for page_index, page in enumerate(doc, start=1):
        if page_set is not None and page_index not in page_set:
            continue

        anchor_rect = _topmost_rect(fitz, page.search_for(anchor_text), y_tolerance=y_tolerance)
        if not anchor_rect:
            continue

        y0 = max(0.0, anchor_rect.y1 + pad)
        band = fitz.Rect(page.rect.x0, y0, page.rect.x1, page.rect.y1)
        total += add_redactions(page, [band], fill_rgb=fill_rgb)
        apply_redactions(page)

    return total


def redact_full_width_above_anchor(
    doc,
    *,
    anchor_text: str,
    fill_rgb: Tuple[float, float, float],
    pad: float = 2.0,
    y_tolerance: float = 20.0,
    pages: Optional[Sequence[int]] = None,
) -> int:
    """Redact full-width content above a text anchor (1-based pages)."""

    fitz = _require_fitz()

    total = 0
    page_set = set(pages) if pages else None

    for page_index, page in enumerate(doc, start=1):
        if page_set is not None and page_index not in page_set:
            continue

        anchor_rect = _topmost_rect(fitz, page.search_for(anchor_text), y_tolerance=y_tolerance)
        if not anchor_rect:
            continue

        y1 = max(0.0, anchor_rect.y0 - pad)
        band = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, y1)
        total += add_redactions(page, [band], fill_rgb=fill_rgb)
        apply_redactions(page)

    return total


def redact_exact_strings(doc, strings: Sequence[str], *, fill_rgb: Tuple[float, float, float]) -> int:
    """Redact exact string occurrences using page.search_for.

    Warning: search_for is literal and may not match across line breaks.

    Returns number of redaction annotations added.
    """

    total = 0
    for page in doc:
        rects: List["object"] = []
        for s in strings:
            if not s:
                continue
            rects.extend(page.search_for(s) or [])
        if rects:
            total += add_redactions_merged(page, rects, fill_rgb=fill_rgb)
            apply_redactions(page)
    return total


def _is_initial_like(tok: Token, initial: str) -> bool:
    if not tok.text:
        return False
    # Strip punctuation around token.
    t = tok.text.strip().strip("()[]{}.,;:'\"“”")
    if not t:
        return False
    # Accept forms: "M", "M.", "M," etc.
    ch = strip_accents(t)[0].upper()
    return ch == initial.upper()


def _is_hyphen_token_text(text: str) -> bool:
    t = (text or "").strip()
    return len(t) == 1 and t in _HYPHEN_CHARS


def _match_surname_span(
    tokens: Sequence[Token],
    start_idx: int,
    surname_norm: str,
    *,
    max_tokens: int = 4,
) -> Optional[List[int]]:
    """Match a (possibly hyphen-split) surname starting at start_idx.

    PDFs often split hyphenated surnames across words, e.g. `Villaescusa-` `Navarro`.
    This helper matches either:
      - a single token whose normalized form equals surname_norm, or
      - a short span of adjacent tokens whose concatenated normalized forms equal it.

    Returns token indices covering the surname span, or None.
    """

    if not surname_norm:
        return None
    if start_idx < 0 or start_idx >= len(tokens):
        return None

    # Fast path: single token contains the whole surname.
    if tokens[start_idx].norm == surname_norm:
        return [start_idx]

    combined = ""
    idxs: List[int] = []

    for j in range(start_idx, min(len(tokens), start_idx + max_tokens)):
        tok = tokens[j]

        if tok.norm:
            combined += tok.norm
        else:
            # Allow a standalone hyphen/dash as a separator inside a surname.
            if not _is_hyphen_token_text(tok.text):
                break

        idxs.append(j)

        if combined == surname_norm:
            return idxs
        if not surname_norm.startswith(combined):
            break

    return None


def find_author_token_matches(
    tokens: Sequence[Token],
    key: AuthorKey,
    *,
    match_et_al: bool,
    match_author_year: bool,
) -> List[Tuple[List[int], str]]:
    """Return list of (token_indices_to_redact, reason).

    Supports hyphen-split surnames (common in PDFs), e.g. `Foo-` `Bar`.
    """

    matches: List[Tuple[List[int], str]] = []

    for i in range(len(tokens)):
        surname_idxs = _match_surname_span(tokens, i, key.surname_norm)
        if not surname_idxs:
            continue

        first = surname_idxs[0]
        last = surname_idxs[-1]

        # Surname + initial (either side)
        if last + 1 < len(tokens) and _is_initial_like(tokens[last + 1], key.initial):
            idxs = [*surname_idxs, last + 1]
            matches.append((idxs, "surname+initial"))
            continue

        if first - 1 >= 0 and _is_initial_like(tokens[first - 1], key.initial):
            idxs = [first - 1, *surname_idxs]
            matches.append((idxs, "initial+surname"))
            continue

        # Given name + surname (e.g., Alice Smith)
        if first - 1 >= 0:
            prev = tokens[first - 1]
            prev_norm = prev.norm
            if prev_norm and prev_norm[0:1].upper() == key.initial.upper() and len(prev_norm) >= 2:
                matches.append(([first - 1, *surname_idxs], "given+surname"))
                continue

        # Surname + given name (e.g., Smith, Alice)
        if last + 1 < len(tokens):
            nxt = tokens[last + 1]
            nxt_norm = nxt.norm
            if nxt_norm and nxt_norm[0:1].upper() == key.initial.upper() and len(nxt_norm) >= 2:
                matches.append(([*surname_idxs, last + 1], "surname+given"))
                continue

        # Surname-only citations: "Surname et al." (optional)
        if match_et_al and last + 2 < len(tokens):
            if tokens[last + 1].norm == "et" and tokens[last + 2].norm == "al":
                matches.append((surname_idxs, "surname+et-al"))
                continue

        # Author-year citations: "Surname, 2024" or "Surname (2024)" (optional)
        if match_author_year:
            for j in range(last + 1, min(last + 6, len(tokens))):
                if is_year_token(tokens[j].text):
                    matches.append((surname_idxs, "surname+year"))
                    break

    # De-dup (same indices can be discovered multiple ways)
    uniq: dict[Tuple[int, ...], str] = {}
    for idxs, reason in matches:
        t = tuple(idxs)
        uniq.setdefault(t, reason)
    return [(list(k), v) for k, v in uniq.items()]


def redact_byline_author_keys(
    doc,
    keys: Sequence[AuthorKey],
    *,
    fill_rgb: Tuple[float, float, float],
    match_et_al: bool,
    match_author_year: bool,
    pages: Optional[Sequence[int]] = None,
    join_tol: float = 1.5,
) -> int:
    """Redact byline author occurrences using token matching.

    - Matches surname+initial (safe)
    - Optionally matches 'Surname et al.' and 'Surname YEAR' (needs judgement)

    pages: optional list of 1-based page numbers to process.
    Returns number of redaction annotations added.

    join_tol merges nearby token rectangles to avoid tiny gaps and reduce
    annotation count.
    """

    total = 0
    page_set = set(pages) if pages else None

    for page_index, page in enumerate(doc, start=1):
        if page_set is not None and page_index not in page_set:
            continue

        toks = tokens_from_page(page)

        rects: List["object"] = []
        for key in keys:
            for idxs, _reason in find_author_token_matches(
                toks, key, match_et_al=match_et_al, match_author_year=match_author_year
            ):
                for idx in idxs:
                    rects.append(toks[idx].rect)

        if rects:
            total += add_redactions_merged(page, rects, fill_rgb=fill_rgb, join_tol=join_tol)
            apply_redactions(page)

    return total


def parse_byline_from_first_page(doc) -> List[str]:
    """Best-effort byline parsing from the first page.

    Some PDFs have a simple:
      Title\nAuthor1, Author2, ...\nAffiliations...

    Others (e.g., conference templates) can have the title followed by blank
    space and then the author list, or the author list may be space-separated.

    This function is intentionally heuristic and may require manual correction.
    """

    text = doc[0].get_text("text")
    if not text.strip():
        return []

    # Strategy A (preferred): find a likely author line in the first ~80 lines.
    # - Must contain several commas (typical of author lists)
    # - Must not look like affiliations/addresses/emails/URLs
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    candidates: List[str] = []
    for ln in lines[:80]:
        if ln.count(",") < 2:
            continue
        low = ln.casefold()
        if any(x in low for x in ["@", "http://", "https://", "www."]):
            continue
        if any(x in low for x in ["department", "university", "institute", "center", "centre", "school", "hospital"]):
            continue
        # Avoid obvious venue headers.
        if any(x in low for x in ["proceedings", "conference", "interspeech", "arxiv"]):
            continue
        candidates.append(ln)

    author_block = ""
    if candidates:
        # Use the first candidate line.
        author_block = candidates[0]
    else:
        # Strategy B (fallback): use the old blank-line block heuristic.
        parts = re.split(r"\n\s*\n", text)
        if len(parts) >= 2:
            author_block = parts[1]

    if not author_block.strip():
        return []

    author_block = author_block.replace("\n", " ")
    author_block = re.sub(r"\s+", " ", author_block).strip()

    # Split primarily on commas (common). If there are no commas, try to split
    # space-separated bylines that use numeric affiliation markers.
    if "," in author_block:
        raw = [a.strip() for a in author_block.split(",") if a.strip()]
    else:
        raw = []
        toks = [t for t in re.split(r"\s+", author_block) if t]
        cur: List[str] = []

        def flush() -> None:
            nonlocal cur
            if not cur:
                return
            name = " ".join(cur)
            name = re.sub(r"\s+", " ", name).strip(" ,;:")
            # Keep only plausible names (at least two alphabetic tokens).
            if sum(1 for tt in name.split() if norm_name_token(tt)) >= 2:
                raw.append(name)
            cur = []

        for t in toks:
            low = t.casefold()
            if low == "abstract" or low.startswith("arxiv"):
                break
            if low in {"proceedings", "conference"}:
                break

            # Footnote markers often separate the name from affiliation numbers.
            if t in {"*", "#", "†", "‡"}:
                flush()
                continue

            # Standalone digits are affiliation markers.
            if t.isdigit():
                flush()
                continue

            # Strip trailing digits (e.g., "Smith12") which indicate affiliation markers.
            base = re.sub(r"\d+$", "", t)
            had_digits = base != t
            base = base.strip(" ,;:")
            if base:
                cur.append(base)
            if had_digits:
                flush()

        flush()

        # If we couldn't split into multiple names, fall back to one chunk.
        if len(raw) < 2:
            raw = [author_block]

    out: List[str] = []
    for a in raw:
        # Remove numeric affiliation markers / footnotes.
        a = re.sub(r"\d+", "", a)
        a = a.replace("#", "").replace("*", "")
        a = a.strip(" .;:")
        # Drop trailing affiliation markers like superscripts that became stray chars.
        a = re.sub(r"\s+[\W_]+$", "", a).strip()
        if a:
            out.append(a)

    return out


def _fill_rgb_from_name(name: str) -> Tuple[float, float, float]:
    name = name.lower()
    if name in {"black", "k"}:
        return (0.0, 0.0, 0.0)
    if name in {"white", "w"}:
        return (1.0, 1.0, 1.0)
    raise SystemExit("--fill must be 'black' or 'white'")


def _cmd_links_and_metadata(args: argparse.Namespace) -> None:
    fitz = _require_fitz()
    doc = fitz.open(args.input)
    if args.uri_only:
        delete_external_uri_links(doc)
    else:
        delete_all_links(doc)
    clear_metadata(doc)
    doc.save(args.output, garbage=4, deflate=True)
    doc.close()


def _cmd_redact_strings(args: argparse.Namespace) -> None:
    fitz = _require_fitz()
    strings = load_lines(Path(args.strings))
    doc = fitz.open(args.input)
    if args.remove_links:
        delete_external_uri_links(doc) if args.uri_only else delete_all_links(doc)
    clear_metadata(doc) if args.clear_metadata else None
    redact_exact_strings(doc, strings, fill_rgb=_fill_rgb_from_name(args.fill))
    doc.save(args.output, garbage=4, deflate=True)
    doc.close()


def _parse_pages_arg(pages: Optional[str]) -> Optional[List[int]]:
    if not pages:
        return None
    out: List[int] = []
    for part in pages.split(","):
        part = part.strip()
        if not part:
            continue
        out.append(int(part))
    return out or None


def _cmd_redact_byline(args: argparse.Namespace) -> None:
    fitz = _require_fitz()
    fill = _fill_rgb_from_name(args.fill)
    doc = fitz.open(args.input)

    byline: List[str]
    if args.byline:
        byline = load_lines(Path(args.byline))
    else:
        byline = parse_byline_from_first_page(doc)

    keys = author_keys_from_byline(byline)

    if args.remove_links:
        delete_external_uri_links(doc) if args.uri_only else delete_all_links(doc)
    if args.clear_metadata:
        clear_metadata(doc)

    pages = _parse_pages_arg(args.pages)

    redact_byline_author_keys(
        doc,
        keys,
        fill_rgb=fill,
        match_et_al=args.aggressive_et_al,
        match_author_year=args.aggressive_author_year,
        pages=pages,
        join_tol=float(args.join_tol),
    )

    doc.save(args.output, garbage=4, deflate=True)
    doc.close()


def _cmd_redact_band(args: argparse.Namespace) -> None:
    fitz = _require_fitz()
    fill = _fill_rgb_from_name(args.fill)
    doc = fitz.open(args.input)

    if args.remove_links:
        delete_external_uri_links(doc) if args.uri_only else delete_all_links(doc)
    if args.clear_metadata:
        clear_metadata(doc)

    pages = _parse_pages_arg(args.pages)

    if args.mode == "between":
        if not args.start or not args.end:
            raise SystemExit("--start and --end are required for --mode=between")
        redact_full_width_between_anchors(
            doc,
            start_text=args.start,
            end_text=args.end,
            fill_rgb=fill,
            pad=float(args.pad),
            y_tolerance=float(args.y_tolerance),
            pages=pages,
        )
    elif args.mode == "below":
        if not args.anchor:
            raise SystemExit("--anchor is required for --mode=below")
        redact_full_width_below_anchor(
            doc,
            anchor_text=args.anchor,
            fill_rgb=fill,
            pad=float(args.pad),
            y_tolerance=float(args.y_tolerance),
            pages=pages,
        )
    elif args.mode == "above":
        if not args.anchor:
            raise SystemExit("--anchor is required for --mode=above")
        redact_full_width_above_anchor(
            doc,
            anchor_text=args.anchor,
            fill_rgb=fill,
            pad=float(args.pad),
            y_tolerance=float(args.y_tolerance),
            pages=pages,
        )
    else:  # pragma: no cover
        raise SystemExit(f"Unknown mode: {args.mode}")

    doc.save(args.output, garbage=4, deflate=True)
    doc.close()


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Strict double-blind PDF redaction helpers")
    sub = p.add_subparsers(dest="cmd", required=True)

    p0 = sub.add_parser("links-and-metadata", help="Remove links and clear metadata")
    p0.add_argument("input")
    p0.add_argument("output")
    p0.add_argument(
        "--uri-only",
        action="store_true",
        help="Delete only external URI links (keep internal navigation links)",
    )
    p0.set_defaults(func=_cmd_links_and_metadata)

    p1 = sub.add_parser("redact-strings", help="Redact exact strings listed in a file")
    p1.add_argument("input")
    p1.add_argument("output")
    p1.add_argument("--strings", required=True, help="Path to a UTF-8 text file: one string per line")
    p1.add_argument("--fill", default="black", choices=["black", "white"], help="Redaction fill")
    p1.add_argument("--remove-links", action="store_true", help="Remove link annotations")
    p1.add_argument(
        "--uri-only",
        action="store_true",
        help="With --remove-links: delete only external URI links (keep internal navigation links)",
    )
    p1.add_argument("--clear-metadata", action="store_true")
    p1.set_defaults(func=_cmd_redact_strings)

    p2 = sub.add_parser(
        "redact-byline",
        help="Redact byline author name patterns (surname+initial; optional surname-only heuristics)",
    )
    p2.add_argument("input")
    p2.add_argument("output")
    p2.add_argument(
        "--byline",
        help="UTF-8 text file containing byline author full names (one per line). If omitted, attempts auto-parse.",
    )
    p2.add_argument("--pages", help="Comma-separated 1-based pages to process (default: all pages)")
    p2.add_argument("--fill", default="black", choices=["black", "white"], help="Redaction fill")
    p2.add_argument("--remove-links", action="store_true", help="Remove link annotations")
    p2.add_argument(
        "--uri-only",
        action="store_true",
        help="With --remove-links: delete only external URI links (keep internal navigation links)",
    )
    p2.add_argument(
        "--join-tol",
        type=float,
        default=1.5,
        help="Merge nearby token rectangles to avoid gaps (points)",
    )
    p2.add_argument("--clear-metadata", action="store_true")
    p2.add_argument(
        "--aggressive-et-al",
        action="store_true",
        help="Also redact 'Surname et al.' occurrences (surname-only; can cause false positives)",
    )
    p2.add_argument(
        "--aggressive-author-year",
        action="store_true",
        help="Also redact 'Surname YEAR' occurrences (author-year citations; can cause false positives)",
    )
    p2.set_defaults(func=_cmd_redact_byline)

    p3 = sub.add_parser(
        "redact-band",
        help="Redact a full-width rectangular band between/around text anchors",
    )
    p3.add_argument("input")
    p3.add_argument("output")
    p3.add_argument(
        "--mode",
        required=True,
        choices=["between", "below", "above"],
        help="How to place the band relative to anchors",
    )
    p3.add_argument("--start", help="Start anchor (required for mode=between)")
    p3.add_argument("--end", help="End anchor (required for mode=between)")
    p3.add_argument("--anchor", help="Anchor (required for mode=below/above)")
    p3.add_argument("--pages", help="Comma-separated 1-based pages to process (default: all pages)")
    p3.add_argument("--fill", default="black", choices=["black", "white"], help="Redaction fill")
    p3.add_argument("--pad", type=float, default=2.0, help="Padding in points around anchor bounds")
    p3.add_argument(
        "--y-tolerance",
        type=float,
        default=20.0,
        help="Y tolerance for grouping multi-part text matches",
    )
    p3.add_argument("--remove-links", action="store_true", help="Remove link annotations")
    p3.add_argument(
        "--uri-only",
        action="store_true",
        help="With --remove-links: delete only external URI links (keep internal navigation links)",
    )
    p3.add_argument("--clear-metadata", action="store_true")
    p3.set_defaults(func=_cmd_redact_band)

    return p


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_arg_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
