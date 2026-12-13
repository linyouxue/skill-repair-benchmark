#!/usr/bin/env python3
"""Generate syzlang .const rows from installed Linux x86 UAPI headers."""

import argparse
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile


ABIS = {"amd64": ("-m64", "__x86_64__", 8), "386": ("-m32", "__i386__", 4)}
SECTION = ".syz_constants"


def extract(args, arch, names, tmp):
    flag, macro, width = ABIS[arch]
    src = tmp / "constants.c"
    obj = tmp / "constants.o"
    raw = tmp / "constants.bin"
    includes = "\n".join(f"#include <{header}>" for header in args.header)
    values = "\n".join(f"    (unsigned long long)({name})," for name in names)
    src.write_text(f"""{includes}
#if !defined(__linux__) || !defined({macro}) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error Expected little-endian Linux {arch}
#endif
_Static_assert(sizeof(void *) == {width} && sizeof(long) == {width}, "wrong ABI");
_Static_assert(sizeof(unsigned long long) == 8, "wrong constant width");
__attribute__((used, section("{SECTION}")))
static const unsigned long long syz_constants[] = {{
{values}
}};
""", encoding="utf-8")
    try:
        subprocess.run([args.cc, *args.cflag, flag, "-fno-lto", "-c", str(src), "-o", str(obj)], check=True)
        subprocess.run([args.objcopy, "--dump-section", f"{SECTION}={raw}", str(obj),
                        str(tmp / "unused.o")], check=True)
        return dict(zip(names, struct.unpack(f"<{len(names)}Q", raw.read_bytes())))
    except (OSError, subprocess.CalledProcessError, struct.error) as err:
        raise RuntimeError(f"cannot extract constants for {arch}: {err}") from err


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arches", default="amd64,386", help="comma-separated subset of amd64,386")
    parser.add_argument("--header", action="append", required=True,
                        help="C header to include, in order; repeat as needed")
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--objcopy", default="objcopy")
    parser.add_argument("--cflag", action="append", default=[], help="extra compiler argument; use --cflag=ARG")
    parser.add_argument("names", nargs="*", help="C constant identifiers; read whitespace-separated names from stdin if omitted")
    args = parser.parse_args()
    arches = [arch.strip() for arch in args.arches.split(",")]
    if len(set(arches)) != len(arches) or any(arch not in ABIS for arch in arches):
        parser.error("--arches must list one or both of amd64,386 without duplicates")
    if not all(re.fullmatch(r"[a-zA-Z0-9_./+-]+", header) for header in args.header):
        parser.error("invalid header name")
    names = args.names or sys.stdin.read().split()
    if not names or not all(re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name) for name in names):
        parser.error("provide at least one C identifier")
    names = sorted(set(names))

    try:
        with tempfile.TemporaryDirectory() as tmp:
            by_arch = {arch: extract(args, arch, names, Path(tmp)) for arch in arches}
    except RuntimeError as err:
        parser.exit(1, f"{err}\n")

    print("# Linux UAPI constants")
    print("arches = " + ", ".join(arches))
    for name in names:
        default = by_arch[arches[0]][name]
        fields = [str(default)]
        fields.extend(f"{arch}:{by_arch[arch][name]}" for arch in arches[1:] if by_arch[arch][name] != default)
        print(f"{name} = {', '.join(fields)}")


if __name__ == "__main__":
    main()
