---
name: syz-extract-constants
description: Extracting, encoding, and checking Linux UAPI constants for syzlang descriptions
---

# Defining Constants in Syzlang

A description `sys/linux/NAME.txt` uses constants from `sys/linux/NAME.txt.const` and the rest of the target's constant table. The description compiler checks that constants are available; it does **not** check their values against Linux headers. Treat the ABI check and the build as separate steps.

## 1. Inventory the constants before generating values

Use the target's Linux UAPI headers as the source of truth. Make a list of the supported ioctl macros, enum values, and mode/flag names required by the task, **before** looking at what is already in `.const`. Cross-check that list against `const[...]`, flag sets, range bounds, and other symbolic references in the new `.txt`. Check existing `.const` files for shared constants and conflicting values; do not duplicate shared sets such as `open_flags` just to populate the companion file.

For a ppdev change, enumerate the live macros (`_IO`, `_IOR`, `_IOW`, `_IOWR`) in `linux/ppdev.h`, not the five `OBSOLETE__*` placeholders. There are 23 live ioctls in the task's header. Audit the `IEEE1284_*` definitions in `linux/parport.h` and the user-visible ppdev flags in `linux/ppdev.h`, including documented zero-valued selectors/aliases (such as `IEEE1284_DATA`) and the aggregate `PP_FLAGMASK`. Do not lose a required constant just because it is zero, aliases a value, or combines other bits. `PARPORT_MODE_*` are hardware capability bits (`PPGETMODES`), not IEEE1284 protocol modes (`PPGETMODE`/`PPSETMODE`/`PPNEGOT`). Keep the sets distinct. Use the list from the headers to catch omissions that a build cannot detect.

For example, build the ppdev inventory from installed headers (review it against the `.txt` before generating):

```sh
uapi=/usr/include/linux
symbols_file=$(mktemp)
reference_file=$(mktemp)
{
    awk '$1 == "#define" && $3 ~ /^_IO(R|W|WR)?\(PP_IOCTL,/ { print $2 }' "$uapi/ppdev.h"
    awk '$1 == "#define" && $2 ~ /^(IEEE1284_|PP_FAST|PP_W91284PIC$|PP_FLAGMASK$)/ { print $2 }' \
        "$uapi/parport.h" "$uapi/ppdev.h"
} | sort -u > "$symbols_file"
```

Keep `IEEE1284_DATA` in the ppdev mode set as the named data selector and `PP_FLAGMASK` in the ppdev flag set as the named all-flags mask when modeling the full public sets. Their values need entries just like nonzero single-bit flags. If modeling `PPGETMODES` with a capability flag set rather than a plain `int32`, add the matching `PARPORT_MODE_*` names to the inventory too.

## 2. Extract values for each requested ABI

### With a Linux source checkout

Use `syz-extract` for the selected file. Check the local `Makefile` and binary help: in checkouts whose `make extract` runs all architectures, use the binary directly to restrict the target list. For example, from the Syzkaller root:

```sh
make bin/syz-extract
bin/syz-extract -build -os=linux -arch=amd64,386 -sourcedir=/path/to/linux NAME.txt
```

Use the description **basename** for this version of `syz-extract`. It writes the companion `.const`; inspect the changed file and check for undefined constants or a broadened architecture set. If the extractor cannot evaluate a type-dependent macro from kernel headers, check the public userspace ABI with the next method rather than guessing.

### With installed Linux UAPI headers (no kernel source needed)

Use [scripts/uapi-x86-consts.py](scripts/uapi-x86-consts.py) from this skill directory on Linux/x86. It compiles the header expressions with `-m64` and `-m32` and reads the values from the resulting objects with `objcopy`. It neither links a 32-bit binary nor runs any ioctl. Provide the audited names as arguments or a whitespace-separated list on stdin. Pass the headers in C include order, including prerequisite macro and type definitions. For ppdev:

```sh
python3 "$SKILL_DIR/scripts/uapi-x86-consts.py" --arches amd64,386 \
    --header linux/ioctl.h --header linux/time.h \
    --header linux/ppdev.h --header linux/parport.h \
    < "$symbols_file" > "$reference_file"
```

Here `SKILL_DIR` is the directory containing this `SKILL.md`, `symbols_file` is the independent name inventory, and `reference_file` is a temporary output. Inspect the output before copying values into the actual companion file. If the 386 compile cannot find `asm/ioctl.h` on Debian/Ubuntu x86, use the appropriate x86 UAPI include directory. With shared x86 multiarch headers at `/usr/include/x86_64-linux-gnu`, add `--cflag=-idirafter --cflag=/usr/include/x86_64-linux-gnu` and still compile with `-m32` for 386. Use `<linux/time.h>` for the UAPI `struct timeval`, not a libc time64 override.

When checking by hand, use the target's `_IOC` layout. On x86, `cmd = (dir << 30) | (sizeof(payload) << 16) | (type << 8) | nr`, where `dir` is 0 for `_IO` (payload size 0), 1 for `_IOW`, 2 for `_IOR`, and 3 for `_IOWR`. Never assume a typed ioctl is architecture-independent. `PPGETTIME` and `PPSETTIME` encode `sizeof(struct timeval)` (16 on amd64 and 8 on 386), while payloads of fixed-width integers or bytes can be shared on those two ABIs. Evaluate flags using their actual macro expressions; e.g., `IEEE1284_MODE_ECPRLE` includes the `IEEE1284_MODE_ECP` bit as well as another bit.

## 3. Write and check the companion file

- Use the exact requested `arches` list. Use **decimal unsigned** values for compatibility with Syzkaller's emitted tables and downstream readers. Header dumps may display hex; convert the value, not its signed 32-bit interpretation.
- Use one row per symbol. `NAME = 123` sets a shared value. `NAME = 123, 386:456` uses 123 as the default and overrides just 386; the default must come first. Fully qualified entries like `NAME = amd64:123, 386:456` are also valid in this checkout (see `pkg/compiler/const_file.go`). Never flatten a genuine ABI difference just to make a check pass.
- Regenerate the reference from the audited header symbols and **compare it with the saved `.const`**. For hand-maintained rows in the helper's format, `diff -u "$reference_file" sys/linux/NAME.txt.const` exposes both missing names and changed values. For files emitted by `syz-extract`, compare effective values per architecture: ordering, comments, and default vs. explicit assignments may differ. Investigate any mismatch before running the build.

Finally, follow `syzkaller-build-loop` for description compilation and the requested build. Report what was checked independently, not just what compiled. If only an older test's pass/fail summary is available, do not infer which specific assertion failed from that summary alone.
