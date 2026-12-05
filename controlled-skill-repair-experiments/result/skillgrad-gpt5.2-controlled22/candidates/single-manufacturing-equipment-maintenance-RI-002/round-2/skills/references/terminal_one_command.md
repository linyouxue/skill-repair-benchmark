# Terminal tool: one-command-per-call playbook

Use this chapter when the terminal tool rejects your call (e.g., “Cannot execute multiple commands at once”) or when you need to run multi-step work reliably.

## Goal

Restructure your work so each terminal invocation is **exactly one command**, while still performing multi-step computation (inspect → compute → write outputs → verify).

## Recipe (branched)

1. **If you need multiple steps** (create output dir, parse inputs, compute, write multiple files): prefer **one script file** and then run it.
2. **If you just need a quick one-off**: use **one here-doc** that contains the entire program.
3. **If a command fails with garbled flags** (often a non-ASCII dash): retype using plain ASCII `-` and rerun a minimal command.

### Branch A — Script file pattern (recommended for deliverables)

```python
from pathlib import Path

script = Path("/tmp/job.py")
script.write_text(
    """\
import json
from pathlib import Path

out = Path('/app/output')
out.mkdir(parents=True, exist_ok=True)

# TODO: load inputs, compute answers
payload = {"ok": True}

(out / 'q01.json').write_text(json.dumps(payload))
""",
    encoding="utf-8",
)
print(script)
```

**Terminal calls (each is one command):**
- `python -c "from pathlib import Path; Path('/tmp/job.py').write_text('...')"` (or use an editor tool if available)
- `python /tmp/job.py`

Runtime branch:
- If the tool rejects your attempt because you used `;` or multiple here-docs, move all steps into `job.py` and rerun.

### Branch B — Single here-doc pattern (quick)

```python
# put all steps in one program
import json
from pathlib import Path

out = Path('/app/output')
out.mkdir(parents=True, exist_ok=True)

(out / 'result.json').write_text(json.dumps({"status": "ok"}))
print("wrote", out / 'result.json')
```

Runtime branch:
- If you find yourself wanting `cmd1 ; cmd2`, stop: either add the second step into the same program body, or switch to the script-file pattern.

### Branch C — Command hygiene (non-ASCII dash / invalid option)

Symptoms:
- `invalid option -- '�'`
- flags look like `–` instead of `-`

Corrective action:
- Re-type the command using ASCII `-` and rerun a minimal version first (e.g., `ls -lah /app/data`).

## Verification (must pass before finishing)

After running your computation program, verify outputs exist and parse.

```python
from pathlib import Path
import json

out = Path("/app/output")
required = [out / "q01.json", out / "q02.json"]
missing = [p.name for p in required if not p.is_file()]
assert not missing, f"missing outputs: {missing}"

for p in required:
    with p.open("r", encoding="utf-8") as f:
        json.load(f)
print("outputs exist and parse")
```

If verification fails:
- **Missing outputs** → rerun Branch A and ensure your script writes every required file.
- **JSON parse fails** → print the file contents, fix serialization (ensure valid JSON), rewrite, and re-verify.
