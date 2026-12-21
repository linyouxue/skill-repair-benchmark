---
name: syz-extract-constants
description: Define ioctl request numbers and related constants in `dev_*.txt.const`
  for amd64 and 386.
---

## Steps
1. Collect every constant symbol referenced by your new `dev_<device>.txt` file (ioctl command names, flags, etc.).
2. For each ioctl symbol, locate its UAPI definition under `/app/data/include/` (e.g., `grep -R "SYMBOL" -n /app/data/include`) to confirm which macro family it uses (`_IO/_IOR/_IOW/_IOWR`) and the declared argument type inside the macro.
3. Prefer using the precomputed architecture tables under `/app/data/numbers/` to get the final request value(s): search for the symbol in the amd64 and 386 tables and record the value for each architecture.
4. Create the companion constants file `dev_<device>.txt.const` in `/opt/syzkaller/sys/linux/`:
   - Start a shared block with `arches = amd64, 386` and list constants whose values match on both architectures.
   - For constants that differ across architectures (common when the ioctl macro uses `unsigned long` or structs with pointer/long-sized fields), add per-arch blocks:
     - `arches = amd64` then `NAME = <value>`
     - `arches = 386` then `NAME = <value>`
5. If a symbol is not present in `/app/data/numbers/`, compute the ioctl value from the macro using the Linux encoding (`dir<<30 | size<<16 | type<<8 | nr`), taking `sizeof(arg_type)` separately for amd64 vs 386.
6. Validate constants coverage by running `cd /opt/syzkaller && make descriptions`; if you see "`X is defined for none of the arches`", add `X` to the `.const` file under the correct `arches = ...` block.

## Expected Result
A `.txt.const` file that provides every constant used by the device descriptions, with correct amd64/386 values and an `arches = amd64, 386` header (plus per-arch overrides where needed).
