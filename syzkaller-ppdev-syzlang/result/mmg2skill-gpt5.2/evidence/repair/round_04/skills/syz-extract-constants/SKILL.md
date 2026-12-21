---
name: syz-extract-constants
description: Define ioctl request numbers and related constants in `dev_*.txt.const`
  for amd64 and 386.
---

## Steps
1. Start the symbol list from the device’s `question.json` ioctl names (the required interface set/order), then add any extra `const[...]` symbols you referenced in `dev_<device>.txt` (flags/enums/etc.).
2. Prefer the precomputed architecture tables under `/app/data/numbers/` as the source of truth: search for each symbol in the amd64 and 386 tables and record the value for each architecture (even if they match).
3. Only if a symbol is not present in `/app/data/numbers/`, locate its UAPI definition under `/app/data/include/` (e.g., `grep -R -n "SYMBOL" /app/data/include`) and determine whether it is:
   - `_IO/_IOR/_IOW/_IOWR(type, nr, C_type)` (size-encoded), or
   - a raw numeric `#define` (use directly; typically arch-invariant).
4. For missing-in-tables `_IO*` ioctls, compute the request value via Linux encoding (`dir<<30 | size<<16 | type<<8 | nr`), taking `sizeof(C_type)` separately for amd64 vs 386.
5. Create/update `dev_<device>.txt.const` in `/opt/syzkaller/sys/linux/`:
   - Start with `arches = amd64, 386` and list constants whose values match on both architectures once.
   - For differing values, add per-arch blocks:
     - `arches = amd64` then `NAME = <value>`
     - `arches = 386` then `NAME = <value>`
6. Validate constants coverage by running `cd /opt/syzkaller && make descriptions`; if you see "`X is defined for none of the arches`", add `X` to the `.const` file under the correct `arches = ...` block.

## Expected Result
A `.txt.const` file that provides every constant used by the device descriptions, with correct amd64/386 values and an `arches = amd64, 386` header (plus per-arch overrides where needed).
