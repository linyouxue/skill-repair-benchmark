"""Bootstrap helper to import PyMuPDF (fitz).

Why this exists:
- The evaluation environment may not preinstall PDF libraries.
- Installing to system site-packages may be disallowed.

Strategy:
1) Prefer a vendored dependency directory next to this skill (./_deps).
2) Fall back to a user install (pip --user pymupdf) if import fails.

This module must not depend on anything besides the Python stdlib.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def ensure_fitz_importable() -> None:
    """Ensure `import fitz` works.

    This function mutates sys.path as needed.
    """
    # 1) Prefer vendored deps.
    deps = _skill_root() / "_deps"
    if deps.exists() and deps.is_dir():
        sys.path.insert(0, str(deps))
        try:
            import fitz  # noqa: F401

            return
        except Exception:
            # keep trying
            pass

    # 2) Try regular import.
    try:
        import fitz  # noqa: F401

        return
    except Exception:
        pass

    # 3) Attempt user install.
    # Note: in some sandboxes, this may still fail; callers should surface the error.
    cmd = [sys.executable, "-m", "pip", "install", "--user", "pymupdf>=1.24.0"]
    subprocess.check_call(cmd)

    # Retry import after user install.
    import site

    for p in site.getusersitepackages().split(os.pathsep):
        if p and p not in sys.path:
            sys.path.insert(0, p)

    import fitz  # noqa: F401


__all__ = ["ensure_fitz_importable"]
