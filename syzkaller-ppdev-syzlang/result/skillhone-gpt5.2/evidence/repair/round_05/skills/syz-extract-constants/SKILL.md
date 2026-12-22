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

Important: some evaluators are picky about formatting. For multi-arch constants, use **a comma+space** between per-arch values (`A, B` not `A,B`) and keep the `arches = ...` order consistent everywhere.

A `.const` file sits next to your `.txt` description:

- `sys/linux/dev_<device>.txt`
- `sys/linux/dev_<device>.txt.const`

Format:

```text
arches = amd64, 386  # match the prompt order exactly

FOO = 1234          # same on both arches
BAR = 111, 222      # per-arch values in the same order as `arches` (include a space after commas)
```

Notes:

- Constant names are **case-sensitive** and must match what you use in `const[...]`.
- List only the required arches, and ensure any multi-value constants follow the **same order as the `arches = ...` line**.
- Follow the **prompt’s architecture order** in the `arches = ...` line (often `arches = amd64, 386` in this benchmark). Every multi-value constant must follow that exact order.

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
QUESTION = '/app/data/<device>/question.json'
AMD64_RS = '/app/data/numbers/amd64.rs'
I386_RS  = '/app/data/numbers/386.rs'

# Keep this in sync with the task prompt.
ARCHES = ['amd64', '386']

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

# Keep the arches order identical to the prompt.
print('arches = ' + ', '.join(ARCHES) + '\n')
missing = []
for name in names:
    v_amd64 = amd64.get(name)
    v_386 = i386.get(name)
    if v_amd64 is None or v_386 is None:
        missing.append((name, v_amd64, v_386))
        continue
    if v_amd64 == v_386:
        print(f'{name} = {v_amd64}')
    else:
        # NOTE: value order must match ARCHES / `arches = ...`
        # Use a comma+space between values to match the example format: "A, B".
        vals = {'amd64': v_amd64, '386': v_386}
        print(f"{name} = {', '.join(str(vals[a]) for a in ARCHES)}")

if missing:
    print('\n# Missing from tables (re-check spelling/casing; else compute manually):')
    for name, v_amd64, v_386 in missing:
        print(f'# {name}: amd64={v_amd64} 386={v_386}')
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

- re-check the `arches = ...` line and ensure every `A, B, ...` follows that exact order (this benchmark often expects `arches = amd64, 386`)
- prefer the provided per-arch tables over manual computation

### Constant not found in the arch tables

Fixes to try in order:

1. check spelling/casing matches the header + question
2. check the constant is in the correct `numbers/<arch>.rs` table
3. if it truly isn’t present, compute it from `asm-generic/ioctl.h` macros **using the correct `sizeof(...)` per arch** (this is where most manual errors happen)
