# Build/compile gates for code changes (multi-file edits)

Use this when you add/rename files, packages/namespaces, schemas/types, or when any edit tool reports a failed write.

## Checklist (do these in order)

1. **Reconcile failures immediately**
   - If any file write failed due to a missing directory, create the directory and **retry the same write**.
   - Do not continue with refactors until the file exists where the build expects it.

2. **Verify filesystem reality**
   - Re-read the paths you just created/edited.
   - Confirm package/namespace declarations match the directory layout.

3. **Run the repo’s fast build**
   - Java: `mvn -q -DskipTests package` or `./gradlew testClasses`
   - Python: `python -m compileall .` and/or run unit tests
   - Mixed: run the narrowest command that compiles the changed module(s).

4. **Fix compilation errors before proceeding**
   - Treat compilation failure as a hard stop.

## Runnable Python sketch (models “write failure → retry → verify”)

```python
from pathlib import Path

def safe_write(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except FileNotFoundError:
        # Branch: missing directory
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def verify_exists(path: Path) -> None:
    if not path.exists():
        raise AssertionError(f"Expected file missing: {path}")


def main(tmp_dir: Path) -> None:
    target = tmp_dir / "pkg" / "module.py"
    safe_write(target, "x = 1\n")
    verify_exists(target)

if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        main(Path(d))
        print("ok")
```

## Verification step (with corrective action)

- Verification: run the build/compile command and confirm it succeeds.
- If it fails: **do not** change algorithms or add features; instead, fix missing files/paths/imports/packages until the build is green, then re-run the build.
