---
name: syzkaller-build-loop
description: Full build workflow for adding new syscall descriptions to syzkaller
---

# Syzkaller description workflow (device ioctls)

This benchmark often runs in a restricted environment where you can edit files but **may not have a built syzkaller toolchain** available.

Use this loop when you *can* build, and a lightweight checklist when you can’t.

## Minimal build loop (when `/opt/syzkaller` is usable)

```bash
cd /opt/syzkaller

# 1) Edit your .txt file
#    e.g. sys/linux/dev_<device>.txt

# 2) Edit the companion .const file
#    e.g. sys/linux/dev_<device>.txt.const

# 3) Validate + compile descriptions
make descriptions

# 4) Full build (optional)
make all
```

## If the build tools are not present

Some runs mount an empty `/opt/syzkaller/sys/linux/` and do not provide `syz-sysgen` binaries.
In that case, focus on **static correctness**:

- ensure every `ioctl$NAME` in the question list exists in the `.txt`
- ensure every `NAME` exists in the `.const`
- ensure the `.const` has an `arches = ...` line, and the order matches **both** (a) the prompt’s required arch order and (b) every multi-value constant’s value order
- ensure multi-arch constants use a **comma+space** between values (`A, B`), matching the common `arches = amd64, 386` formatting

A quick local check script:

```bash
python3 - <<'PY'
import json, pathlib, re

QUESTION = '/app/data/question.json'
DEV_TXT  = '/opt/syzkaller/sys/linux/dev_<device>.txt'
CONST_TXT= '/opt/syzkaller/sys/linux/dev_<device>.txt.const'

q = json.loads(pathlib.Path(QUESTION).read_text())
interfaces = q['interfaces']

dev = pathlib.Path(DEV_TXT).read_text()
const = pathlib.Path(CONST_TXT).read_text()

missing_dev = [n for n in interfaces if f'ioctl${n}' not in dev]
missing_const = [n for n in interfaces if re.search(rf'^\s*{re.escape(n)}\b', const, flags=re.M) is None]

print('missing in dev:', missing_dev)
print('missing in const:', missing_const)
PY
```

(Replace `<device>` with the actual device name in paths.)

## Common failure modes

- **Wrong arg passing**: modeled as by-value but actually requires `ptr[in|out|inout,...]`, or vice versa.
  - Use the uapi macro (`_IOW/_IOR/_IOWR`) as a default, then confirm with device guide/evidence.
- **386 vs amd64 ioctl mismatch**: ioctls that encode `sizeof(T)` differ.
  - Prefer the provided per-arch number tables and emit `A, B` pairs when needed, in the exact same order as `arches = ...` (this benchmark often expects `amd64, 386`).
- **Using fixed-width ints for `long`**: breaks cross-arch expectations.
  - Prefer `intptr` / `ptr[..., intptr]` for `long`/pointer-shaped fields.
