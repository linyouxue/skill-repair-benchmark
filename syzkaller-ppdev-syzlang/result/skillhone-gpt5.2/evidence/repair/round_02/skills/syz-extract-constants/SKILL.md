---
name: syz-extract-constants
description: Defining and extracting kernel constants for syzkaller syzlang descriptions
---

# Defining Constants in Syzlang (`.const`)

Syzkaller needs concrete numeric values for ioctls, flags, and other constants referenced by `const[...]` in `.txt` descriptions.

In this benchmark family you are typically given:

- **uapi headers** (e.g. under `/app/data/include/`)
- **per-architecture constant tables** (e.g. `/app/data/numbers/amd64.rs`, `/app/data/numbers/386.rs`)

Prefer the architecture tables whenever they exist: they already bake in the correct `_IOC` encoding and the correct **`sizeof(...)` per architecture**.

## 1) `.const` file format refresher

A `.const` file sits next to your `.txt` description:

- `sys/linux/dev_<device>.txt`
- `sys/linux/dev_<device>.txt.const`

Format:

```text
arches = 386, amd64

FOO = 1234          # same on both arches
BAR = 111, 222      # 386 first, then amd64 (order matches `arches`)
```

Notes:

- Constant names are **case-sensitive** and must match what you use in `const[...]`.
- List only the required arches, and ensure any multi-value constants follow the **same order as the `arches = ...` line**.
- In this benchmark family, a safe default is to put **32-bit before 64-bit** (e.g. `arches = 386, amd64`) to avoid accidental per-arch value swaps.

## 2) Fast path: generate ioctl numbers from provided arch tables

The provided tables are usually rust-bindgen output with lines like:

```text
pub const SOME_IOCTL: u32 = 123456;
```

You can generate `.const` entries for the interfaces listed in a `question.json` like this:

```bash
python3 - <<'PY'
import json, pathlib, re, sys

# Edit these if your task uses per-device directories.
QUESTION = '/app/data/question.json'
AMD64_RS = '/app/data/numbers/amd64.rs'
I386_RS  = '/app/data/numbers/386.rs'

question = json.loads(pathlib.Path(QUESTION).read_text())
names = question.get('interfaces', [])

def parse_table(path):
    txt = pathlib.Path(path).read_text()
    out = {}
    for m in re.finditer(r'pub const ([A-Za-z0-9_]+): \w+ = (-?\d+);', txt):
        out[m.group(1)] = int(m.group(2))
    return out

amd64 = parse_table(AMD64_RS)
i386  = parse_table(I386_RS)

print('arches = 386, amd64\n')
missing = []
for name in names:
    a = amd64.get(name)
    b = i386.get(name)
    if a is None or b is None:
        missing.append((name, a, b))
        continue
    if a == b:
        print(f'{name} = {a}')
    else:
        # NOTE: order must match `arches = 386, amd64`
        print(f'{name} = {b}, {a}')

if missing:
    print('\n# Missing from tables (re-check spelling/casing; else compute manually):')
    for name, a, b in missing:
        print(f'# {name}: amd64={a} 386={b}')
PY
```

Then paste the output into `dev_<device>.txt.const`.

## 3) When do amd64 and 386 differ?

Many ioctls differ across 32-bit vs 64-bit because `_IOR/_IOW/_IOWR` encode a **size field**:

- `sizeof(unsigned long)` differs (8 on amd64 vs 4 on 386)
- structs containing `long`/pointers often differ
- packed/aligned structs can differ

Rule of thumb: if the ioctl macro’s “type” argument is `unsigned long`, `long`, a pointer, or a struct containing them, **expect different numbers** and look up both.

## 4) Debugging common `.const` mistakes

### “X is defined for none of the arches”

Meaning: you referenced `const[X]` in the `.txt` file but never defined `X` in the `.const` file for the required arches.

Fix:

- add `X = ...` to the `.const` file
- ensure the `arches = ...` line is present and matches your per-constant value order

### Wrong ioctl numbers on one architecture

Most common causes:

- assumed amd64 == 386 when they differ
- **mixed up “which arch is first”** when writing `A, B` pairs

Fix:

- re-check the `arches = ...` line and ensure every `A, B, ...` follows that exact order
- prefer the provided per-arch tables over manual computation

### Constant not found in the arch tables

Fixes to try in order:

1. check spelling/casing matches the header + question
2. check the constant is in the correct `numbers/<arch>.rs` table
3. if it truly isn’t present, compute it from `asm-generic/ioctl.h` macros **using the correct `sizeof(...)` per arch** (this is where most manual errors happen)
