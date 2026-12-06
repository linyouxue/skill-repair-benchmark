# Build gates for multi-file code changes (compile + filesystem verification)

Use this when you added/renamed multiple files, introduced new packages/modules, or any file operation failed during editing (e.g., "No such file or directory").

## Procedure

### 1) Recover from a failed write (branch)

If a tool/file write fails, treat that as an unfinished step (not “best effort”).

```python
from pathlib import Path

path = Path("src/main/.../NewType.java")

# Branch A: parent directory missing → create it and retry the write
if not path.parent.exists():
    path.parent.mkdir(parents=True, exist_ok=True)
    # Next action: retry the exact write operation that failed.

# Branch B: directory exists → proceed to existence check
assert path.parent.exists()
```

### 2) Existence + naming verification (package/module integrity)

Verify that every referenced type/module has a corresponding source file at the correct path.

```python
from pathlib import Path

expected = [
    Path("src/main/.../TypeA.java"),
    Path("src/main/.../TypeB.java"),
]

missing = [p for p in expected if not p.exists()]
if missing:
    raise FileNotFoundError(
        "Missing required source files:\n" + "\n".join(str(p) for p in missing)
    )

# Next action on failure: create the missing directories/files, then rerun this check.
```

### 3) Compile/build gate (branch)

Run the repository’s fast build command (Maven/Gradle/sbt/Make, etc.).

```python
import subprocess

cmd = ["mvn", "-q", "-DskipTests", "package"]
proc = subprocess.run(cmd, capture_output=True, text=True)

# Branch A: build failed → stop and fix compile errors
if proc.returncode != 0:
    print(proc.stdout)
    print(proc.stderr)
    raise SystemExit(
        "Build failed. Next action: fix the first compile error, rerun the build, repeat until green."
    )

# Branch B: build succeeded → proceed
print("Build ok")
```

### 4) Minimal runtime/smoke gate (optional but recommended)

If the task expects produced output files or a runnable job, run the shortest execution path available.

```python
import subprocess

# Replace with repo-appropriate command; keep it minimal.
cmd = ["bash", "-lc", "echo 'run a smoke test command here'"]
proc = subprocess.run(cmd, capture_output=True, text=True)

if proc.returncode != 0:
    print(proc.stdout)
    print(proc.stderr)
    raise SystemExit(
        "Smoke run failed. Next action: inspect runtime error, adjust configuration or code, rerun."
    )
```

## Verification checklist (must pass before final response)

1. **All intended files exist** at the correct paths (including newly created package/module directories).
2. **All references resolve** (no missing imports/classes/modules).
3. **Build/compile is green**.

If any item fails: do not finalize. Fix the first failing item and re-run the checklist from the top.
