"""Convert a PDF to Markdown/LaTeX text, preferring marker_single and falling back to
lighter extractors when marker cannot run in the current environment.

Why the fallbacks: ``marker_single`` needs model weights (surya/texify) and a writable
Hugging Face cache. In sandboxed task images that cache is frequently read-only for the
current user, or model downloads are not permitted, so marker either fails immediately
(``PermissionError`` under ``/opt/huggingface``) or hangs for many minutes. This module
never lets that consume an unbounded amount of time: a quick marker preflight, a capped
attempt, and then deterministic text extraction so the caller still gets the document.

Text extractors do NOT reconstruct LaTeX for displayed equations; they return Unicode
math that still has to be transcribed by hand (see SKILL.md).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKENDS = ("marker", "pypdfium2", "pdfplumber", "pdftotext")

# Seconds marker_single gets inside backend="auto" before the text fallback takes over.
AUTO_MARKER_TIMEOUT = 300

_MARKER_HINT = (
    "marker_single could not run in this environment (missing model weights, a read-only "
    "Hugging Face cache, or no network access). Do not retry marker with a longer timeout; "
    "switch to text extraction with --backend pypdfium2 (or pdfplumber / pdftotext) and "
    "transcribe the displayed equations yourself."
)


# --------------------------------------------------------------------------- helpers


def _find_markdown_files(folder: Path) -> list[Path]:
    """Return all markdown files beneath folder, sorted for deterministic selection."""
    return sorted(path for path in folder.rglob("*.md") if path.is_file())


def _select_markdown(output_dir: Path, pdf_stem: str, stdout: str) -> Path:
    """Pick the primary markdown output; prefer file matching the PDF stem."""
    preferred = output_dir / pdf_stem / f"{pdf_stem}.md"
    if preferred.exists():
        return preferred

    candidates = _find_markdown_files(output_dir)
    if candidates:
        return candidates[0]

    raise FileNotFoundError(f"No markdown output found in {output_dir}; marker_single stdout:\n{stdout}")


def _marker_env() -> dict[str, str]:
    """Environment for marker_single that keeps the model cache local and writable.

    A read-only, pre-populated cache (e.g. a root-owned /opt/huggingface) makes marker fail
    with PermissionError while it tries to create model folders. Pointing HF_HOME at a
    user-writable directory avoids that failure mode.
    """
    env = os.environ.copy()
    if not env.get("HF_HOME"):
        env["HF_HOME"] = str(Path(tempfile.gettempdir()) / "marker_hf_cache")
    try:
        Path(env["HF_HOME"]).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return env


def _probe_marker(timeout: int = 90) -> str | None:
    """Return None when marker_single looks usable, otherwise a short diagnostic string.

    ``marker_single --help`` returns immediately without loading models, so it cheaply
    catches a missing binary or a broken entry point. Model loading is what actually fails
    or stalls on a real conversion, so a short conversion is attempted by the caller with a
    bounded timeout rather than probed here.
    """
    if shutil.which("marker_single") is None:
        return "marker_single not on PATH"

    env = _marker_env()
    try:
        proc = subprocess.run(
            ["marker_single", "--help"],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return "marker_single --help did not return (hung startup)"
    except OSError as exc:  # missing binary despite which(), permission problems
        return f"marker_single could not be executed: {exc}"

    blob = f"{proc.stdout}\n{proc.stderr}".lower()
    if "permission denied" in blob or "permissionerror" in blob:
        return "marker_single cannot write its model cache (read-only HF cache)"
    return None


def _run_marker(source: Path, output_dir: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    cmd = [
        "marker_single",
        str(source),
        "--output_format",
        "markdown",
        "--disable_image_extraction",
        "--output_dir",
        str(output_dir),
    ]

    try:
        return subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_marker_env(),
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"marker_single failed with code {exc.returncode}\nstdout:\n{exc.stdout}\n\nstderr:\n{exc.stderr}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"marker_single timed out after {timeout}s") from exc


# --------------------------------------------------------------- text fallback backends


def _pages_pypdfium2(pdf_path: str) -> list[str]:
    import pypdfium2 as pdfium  # type: ignore

    pages: list[str] = []
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        for page in pdf:
            pages.append(page.get_textpage().get_text_bounded())
    finally:
        pdf.close()
    return pages


def _pages_pdfplumber(pdf_path: str) -> list[str]:
    import pdfplumber  # type: ignore

    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return pages


def _pages_pdftotext(pdf_path: str) -> list[str]:
    if shutil.which("pdftotext") is None:
        raise RuntimeError("pdftotext not on PATH")
    proc = subprocess.run(
        ["pdftotext", "-layout", pdf_path, "-"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"pdftotext failed with code {proc.returncode}:\n{proc.stderr}")
    # pdftotext separates pages with a form feed
    return [chunk for chunk in proc.stdout.split("\f") if chunk.strip()]


def _pages_for_backend(backend: str, pdf_path: str) -> list[str]:
    if backend == "pypdfium2":
        return _pages_pypdfium2(pdf_path)
    if backend == "pdfplumber":
        return _pages_pdfplumber(pdf_path)
    if backend == "pdftotext":
        return _pages_pdftotext(pdf_path)
    raise ValueError(f"Unknown text backend: {backend}")


def _text_to_markdown(pdf_path: str, backend: str, page_breaks: bool) -> str:
    pages = _pages_for_backend(backend, pdf_path)
    chunks: list[str] = []
    for index, page_text in enumerate(pages, start=1):
        body = page_text.rstrip("\n")
        if page_breaks:
            chunks.append(f"<!-- page {index} -->\n\n{body}\n")
        else:
            chunks.append(f"{body}\n")
    return "\n".join(chunks)


def _available_text_backend() -> str | None:
    for backend, module in (("pypdfium2", "pypdfium2"), ("pdfplumber", "pdfplumber")):
        try:
            __import__(module)
            return backend
        except ImportError:
            continue
    if shutil.which("pdftotext") is not None:
        return "pdftotext"
    return None


# ------------------------------------------------------------------------- public API


def pdf_to_markdown(
    pdf_path: str,
    *,
    timeout: int | None = None,
    cleanup: bool = True,
    backend: str = "auto",
    page_breaks: bool = False,
) -> str:
    """
    Convert a PDF to Markdown text and return it as a string.

    backend="auto" (default) tries marker_single after a fast preflight and, when marker is
    unavailable or fails, falls back to the best installed text extractor. Pass backend=
    "pypdfium2" | "pdfplumber" | "pdftotext" to skip marker entirely, or backend="marker"
    to require marker_single (raising on failure).

    timeout is in seconds and defaults to 600; it only applies to marker. With
    cleanup=False the marker output is kept in a folder named "<pdf_stem>_marker" next to
    the PDF; text backends produce no intermediate files.

    Exceptions: FileNotFoundError if the PDF is missing (or when no extractor is installed
    at all — the message lists the install commands); RuntimeError/TimeoutError for marker
    failures when backend="marker"; ValueError for an unknown backend.
    """
    source = Path(pdf_path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"PDF not found: {source}")

    if backend not in ("auto",) + BACKENDS:
        raise ValueError(f"backend must be one of {('auto',) + BACKENDS}, got {backend!r}")

    if backend == "auto":
        problem = _probe_marker()
        fallback = _available_text_backend()
        if problem is None:
            # marker can still stall on model loading, so try it with a hard cap and keep
            # the text extractor as the safety net instead of burning the whole time budget
            try:
                return _marker_to_markdown(
                    source,
                    timeout=min(AUTO_MARKER_TIMEOUT, timeout or AUTO_MARKER_TIMEOUT),
                    cleanup=cleanup,
                )
            except (RuntimeError, TimeoutError, FileNotFoundError, OSError) as exc:
                first_line = str(exc).strip().splitlines()[0]
                problem = f"marker_single failed ({first_line})"
        print(f"note: {problem}; using text extraction instead", file=sys.stderr)
        if fallback is None:
            raise FileNotFoundError(
                f"{problem}, and no text extractor is installed. Install pypdfium2 "
                "(pip install pypdfium2) or poppler-utils (pdftotext)."
            )
        return _text_to_markdown(str(source), fallback, page_breaks)

    if backend != "marker":
        return _text_to_markdown(str(source), backend, page_breaks)

    if shutil.which("marker_single") is None:
        raise RuntimeError("marker_single CLI not found. Install marker-pdf to proceed.")

    try:
        return _marker_to_markdown(source, timeout=600 if timeout is None else timeout, cleanup=cleanup)
    except (RuntimeError, TimeoutError, FileNotFoundError) as exc:
        raise type(exc)(f"{exc}\n\n{_MARKER_HINT}") from exc


def _marker_to_markdown(source: Path, *, timeout: int, cleanup: bool) -> str:
    """Run marker_single on ``source`` and return the generated Markdown."""

    def convert(output_dir: Path) -> str:
        result = _run_marker(source, output_dir, timeout)
        md_path = _select_markdown(output_dir, source.stem, result.stdout)
        return md_path.read_text(encoding="utf-8")

    if cleanup:
        with tempfile.TemporaryDirectory(prefix="marker_single_") as tmpdir:
            return convert(Path(tmpdir))

    output_dir = source.parent / f"{source.stem}_marker"
    output_dir.mkdir(exist_ok=True)
    return convert(output_dir)


def page_count(pdf_path: str) -> int:
    """Return the number of pages using whichever PDF library is installed."""
    backend = _available_text_backend()
    if backend == "pypdfium2":
        import pypdfium2 as pdfium  # type: ignore

        pdf = pdfium.PdfDocument(pdf_path)
        try:
            return len(pdf)
        finally:
            pdf.close()
    if backend == "pdfplumber":
        import pdfplumber  # type: ignore

        with pdfplumber.open(pdf_path) as pdf:
            return len(pdf.pages)
    raise RuntimeError("Need pypdfium2 or pdfplumber to count pages; install pypdfium2.")


def main() -> None:
    """
    Examples:
      python3 scripts/marker_to_markdown.py paper.pdf > paper.md
      python3 scripts/marker_to_markdown.py paper.pdf --backend pypdfium2 --page-breaks
      python3 scripts/marker_to_markdown.py paper.pdf --keep-temp --timeout 600
    """
    parser = argparse.ArgumentParser(description="Convert a PDF to Markdown using marker_single or a text fallback.")
    parser.add_argument("pdf", help="Path to the PDF file.")
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Marker timeout in seconds (default: 600). Ignored by text backends.",
    )
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help="Keep the marker output directory instead of deleting it.",
    )
    parser.add_argument(
        "--backend",
        choices=("auto",) + BACKENDS,
        default="auto",
        help="Extraction backend. auto = marker when usable, else the best text extractor.",
    )
    parser.add_argument(
        "--page-breaks",
        action="store_true",
        help="Insert '<!-- page N -->' comments between pages (text backends).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Write the result to this file instead of stdout.",
    )
    args = parser.parse_args()

    markdown = pdf_to_markdown(
        args.pdf,
        timeout=args.timeout,
        cleanup=not args.keep_temp,
        backend=args.backend,
        page_breaks=args.page_breaks,
    )
    if args.out:
        Path(args.out).write_text(markdown, encoding="utf-8")
    else:
        print(markdown)


if __name__ == "__main__":
    main()
