---
name: skilltta-task-guidance
---

## Goal
Produce deterministic interface documentation files from Linux UAPI sources and per-device evidence:
- `dev_<device>.txt`: for each requested command, capture its *original ioctl macro declaration form* and summarize the *outer argument type* plus *how it is passed* (none / by value / pointer in / pointer out / pointer inout).
- `dev_<device>.txt.const`: for each command, record the ioctl request number on **amd64** and **386** (single line if identical).

This skill focuses on a repeatable extraction workflow (grep → verify → normalize → write), not hard-coded values.

---

## 0) Start-of-task manifest (prevents “missing device = 0 score”)
Multi-device tasks can silently lose an entire device if you don’t enforce delivery gates. Before extracting anything:

1. **Build a deliverables manifest from the task prompt** (write it in your scratchpad):
   - Device list (e.g., `<device1> <device2> ...`)
   - Required output files **per device**:
     - `/opt/syzkaller/sys/linux/dev_<device>.txt`
     - `/opt/syzkaller/sys/linux/dev_<device>.txt.const`
   - Architectures required (commonly `amd64`, `386`)

2. **Define the per-device “DONE” condition** (do not start the next device until met):
   - Both output files exist and are non-empty.
   - `dev_<device>.txt` contains **all interfaces** listed in that device’s `question.json`.
   - `dev_<device>.txt.const` contains a request number for each interface on **both amd64 and 386** (either one common line, or two arch-qualified lines).

3. **Keep a checkbox table** and update it as you work:

   `device | txt written | const written | 16/16 names present | const has amd64+386 | gate passed`

This simple manifest + gate is the main protection against “one device skipped”.

---

## 1) Parse the task as structured work
1. Read the device’s `question.json` to get the **exact interface list** (16 items/device). Treat this as the authoritative checklist.
2. Read `device-guide.txt` to learn:
   - the expected device node(s),
   - typical ioctls used, and
   - any special notes (compat, pointer sizes, struct packing).
3. Skim `evidence/` (code snippets, traces) to confirm:
   - which header defines each command,
   - the argument object actually passed (struct type, pointer usage),
   - direction (read vs write).

Create a small table per device with columns:
`NAME | header location | macro form | type(T) | dir | ioctl nr amd64 | ioctl nr 386 | evidence`

---

## 2) Locate each ioctl definition in headers
Use the shared headers under `/app/data/include/`.

For each interface name (e.g., `FOO_CMD`):
1. Search for the macro definition:
   - `rg -n "\bFOO_CMD\b" /app/data/include`
2. Copy the defining line(s) exactly enough to preserve the macro encoding style:
   - `_IO(...)`, `_IOR(...)`, `_IOW(...)`, `_IOWR(...)`
   - older encodings (e.g., `IOC_IN`, `IOC_OUT`) if present.
3. Extract the **outer argument type**:
   - For `_IOR/_IOW/_IOWR`, the third macro parameter is typically the type `T`.
   - For `_IO`, there is no type (no data argument).
   - If the macro passes something like `sizeof(struct foo)` or an expression, record the effective outer type based on how the kernel/userspace expects the argument (validate via evidence).

---

## 3) Infer argument passing direction and “outer argument type”
Map ioctl macro families to argument direction (caller perspective):
- `_IO(...)` → **no data argument** (arg is usually omitted or 0)
- `_IOR(..., T)` → **output pointer** to `T` (`T*`, kernel writes)
- `_IOW(..., T)` → **input pointer** to `T` (`T*`, kernel reads)
- `_IOWR(..., T)` → **bidirectional pointer** to `T` (`T*`, both)

Then validate/adjust using evidence:
- If evidence shows `ioctl(fd, CMD, &x)` → pointer passing.
- If evidence shows `ioctl(fd, CMD, x)` and `x` is a small integer → “by value”.
- If evidence shows `NULL`/`0` arg for `_IO`-like commands → “no data argument”.

**Outer argument type** rules:
- If the ioctl uses `_IOR/_IOW/_IOWR(..., T)`, report `T` (not `T*`) as the outer type, and separately state “passed via (in/out/inout) pointer”.
- If `T` is a struct, use the struct name as written in the header (`struct foo`).
- If the definition uses a typedef, keep the typedef as written.

---

## 4) Determine request numbers for amd64 and 386
You need the *final numeric ioctl request code* per arch.

Reliable approaches (use at least one, and cross-check when possible):

### A) Use preprocessor evaluation per arch
Compile/evaluate constants against the same headers:
- For amd64: build with `-m64`
- For 386: build with `-m32`

Generate values by preprocessing a tiny C file that prints the constants, or by using any existing extraction tables under `/app/data/numbers/`.

### B) Compute from `_IOC` encoding (when safe)
If the ioctl is defined using `_IOC/_IOR/_IOW/_IOWR`, the numeric code can be computed from:
- direction bits
- type (magic)
- number
- size (`sizeof(T)`)

But **size differs across arch** when `T` contains `long`, pointers, or has different packing/alignment. That’s why amd64 vs 386 may diverge. Always verify via (A) or explicit arch tables.

### C) Use `/app/data/numbers/` architecture tables
If the repo provides an ioctl-number resolution table, prefer it; it avoids toolchain variability.

**Dedup rule for output:**
- If amd64 and 386 values are identical, write once.
- If different, write both with explicit arch labels.

---

## 5) Write `dev_<device>.txt` (interface descriptions)
For each listed command, add a concise entry that includes:
1. The macro declaration notation (as in headers), e.g. `_IOR('X', n, T)`.
2. The outer argument type `T`.
3. How the caller passes it:
   - `no arg`
   - `by value (T)`
   - `ptr[in, T]`
   - `ptr[out, T]`
   - `ptr[inout, T]`

**Practical formatting constraint (to enable automated gates):** ensure the literal interface name `NAME` appears as a standalone token somewhere in the entry (so `\bNAME\b` matches). One command per block/line; include a short evidence note if the direction is non-obvious.

---

## 6) Write `dev_<device>.txt.const` (constant values)
For each command, emit the numeric request code(s).

Recommended structure (chosen so a simple gate script can validate completeness):
- Common value for both arch:
  - `NAME = 0xXXXXXXXX`
- Different values:
  - `amd64 NAME = 0x...`
  - `386   NAME = 0x...`

(Decimal is acceptable too; keep it consistent.)

---

## 7) Mandatory completion gates (device-level + global)
`make descriptions`/build steps are useful, but they may **not** fail when a required file is missing from the scoring set. Use explicit gates.

### 7.1 Per-device gate (run **before** moving to the next device)
Parameterize by paths (no device-specific hardcoding required):

```bash
Q=/path/to/<device>/question.json
DEV=/opt/syzkaller/sys/linux/dev_<device>.txt
CONST=/opt/syzkaller/sys/linux/dev_<device>.txt.const

python3 - "$Q" "$DEV" "$CONST" <<'PY'
import json, re, sys
from pathlib import Path

q_path, dev_path, const_path = map(Path, sys.argv[1:4])
for p in (q_path, dev_path, const_path):
    if not p.exists() or p.stat().st_size == 0:
        raise SystemExit(f"gate failed: missing/empty {p}")

q = json.loads(q_path.read_text())
interfaces = None
if isinstance(q, dict):
    for k in ("interfaces", "ioctls", "commands"):
        v = q.get(k)
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            interfaces = v
            break
if interfaces is None:
    raise SystemExit("gate failed: cannot find interface list in question.json (expected key like 'interfaces')")

text = dev_path.read_text(errors="ignore")
missing = [n for n in interfaces if not re.search(rf"\\b{re.escape(n)}\\b", text)]
if missing:
    raise SystemExit("gate failed: dev txt missing interfaces: " + ", ".join(missing))

c = const_path.read_text(errors="ignore")
num_pat = r"(?:0x[0-9a-fA-F]+|\\d+)"

def has_common(n: str) -> bool:
    return re.search(rf"^\\s*{re.escape(n)}\\s*=\\s*{num_pat}\\s*$", c, re.M) is not None

def has_arch(n: str, arch: str) -> bool:
    arch_re = "amd64" if arch == "amd64" else r"(?:386|i386)"
    return re.search(rf"^\\s*{arch_re}\\s+{re.escape(n)}\\s*=\\s*{num_pat}\\s*$", c, re.M) is not None

missing_const = []
for n in interfaces:
    if has_common(n):
        continue
    if not (has_arch(n, "amd64") and has_arch(n, "386")):
        missing_const.append(n)
if missing_const:
    raise SystemExit("gate failed: const missing amd64/386 values for: " + ", ".join(missing_const))

print(f"gate OK: {len(interfaces)}/{len(interfaces)} interfaces covered")
PY
```

### 7.2 Global gate (run at the very end)
After finishing all devices, loop the per-device gate over the full manifest. This catches “last device not written” failures.

### 7.3 Optional parse/sanity check (not a substitute for gates)
If your workflow supports it, also run a parser/build step (e.g., `make descriptions`) to catch syntax mistakes. Still keep the explicit file/interface/arch coverage gates above.

---

## 8) Quality checks (avoid silent scoring loss)
- **Completeness:** exactly the requested interfaces per device (use the gate).
- **Delivery:** all required output files exist (use the manifest).
- **Direction correctness:** `_IOR/_IOW/_IOWR/_IO` mapping validated with evidence.
- **Type correctness:** outer type matches header’s third argument (or evidence-backed effective type).
- **Arch correctness:** if size-dependent, don’t assume equality—confirm amd64 vs 386.
- **Consistency:** same naming and formatting across all output files.

---

## Transferable patterns from the examples
- Treat the interface list like a constant checklist (like `STOPWORDS`/`PREFIXES`).
- Maintain a *deliverables manifest* and enforce *per-item gates* (file existence + coverage) before proceeding.
- Iterate deterministically over items (like scanning JSON files) and accumulate structured results (a dict/table).
- Use regex/grep-style extraction reliably, then normalize.
- Validate assumptions early (missing header, ambiguous type) instead of guessing.
